"""LangGraph workflow definition for Groundwork (Zamp ASA · PS-3).

Architecture:
- Pure Python Nodes (0 LLM Tokens):
    * normalize_node: Validates names, domains, repairs LinkedIn URLs, builds deterministic queries.
    * select_node: Ranks signals with recency weighting, suppresses sensitive signals (layoffs, lawsuits, health).
    * verify_node: Audits every sentence claim in the draft against cited URLs; enforces human approval gate.
- LLM Nodes:
    * research_node: Calls Gemini with Google Search grounding (or fixture if simulated).
    * draft_node: Calls Gemini with Zamp's value proposition and exact evidence sentences.
- Conditional Edges:
    * After normalize: if invalid -> END (status: failed)
    * After research: if failed -> END (status: failed)
    * After select: if no valid hook -> END (outcome: needs_info, skips draft & saves tokens!)
"""

from typing import Any, Optional, TypedDict
from langgraph.graph import END, StateGraph

from backend.config import gemini_model, is_live
from backend.models import database as db
from backend.services.gemini import gemini_draft, gemini_research
from backend.services.rules import (
    confidence_score,
    hook_score,
    normalize_prospect,
    select_hook,
    verify_claims,
)
from backend.services.runner import _research_checks, _simulated_draft, _simulated_research


class OutreachState(TypedDict):
    run_id: str
    prospect_id: str
    prospect: dict[str, Any]
    live: bool

    # Stage outputs
    normalized: Optional[dict[str, Any]]
    research: Optional[dict[str, Any]]
    findings: list[dict[str, Any]]
    selection: Optional[dict[str, Any]]
    hook: Optional[dict[str, Any]]
    draft_result: Optional[dict[str, Any]]
    verification: Optional[dict[str, Any]]

    # Flow control & errors
    has_error: bool
    error_message: Optional[str]
    error_stage: Optional[str]
    has_hook: bool


async def normalize_node(state: OutreachState) -> dict[str, Any]:
    run_id = state["run_id"]
    db.start_stage(run_id, "normalize")

    normalized = normalize_prospect(state["prospect"])
    warnings = sum(1 for c in normalized["checks"] if c["status"] != "ok")
    has_fail = any(c["status"] == "fail" for c in normalized["checks"])

    db.finish_stage(
        run_id,
        "normalize",
        "fail" if has_fail else ("warn" if warnings else "ok"),
        f"{normalized['name']} · {normalized['company']} · {warnings} warning(s)",
        {"checks": normalized["checks"], "queries": normalized["queries"]},
    )

    if has_fail:
        msg = "Prospect failed validation (name or company missing/invalid)."
        db.update_run(
            run_id,
            {
                "status": "failed",
                "outcome": "failed",
                "finished": True,
                "error": {"code": "validation_failed", "message": msg},
            },
        )
        for stage in ("research", "select", "draft", "verify"):
            db.skip_stage(run_id, stage, "Skipped after normalization failure")
        return {"normalized": normalized, "has_error": True, "error_message": msg, "error_stage": "normalize"}

    return {"normalized": normalized, "has_error": False}


async def research_node(state: OutreachState) -> dict[str, Any]:
    run_id = state["run_id"]
    db.start_stage(run_id, "research")

    prospect = state["prospect"]
    normalized = state["normalized"] or normalize_prospect(prospect)

    try:
        if state["live"]:
            research = await gemini_research(prospect, normalized)
        else:
            research = await _simulated_research(prospect)
    except Exception as exc:
        msg = str(exc)
        db.finish_stage(
            run_id,
            "research",
            "fail",
            msg,
            {"checks": [{"id": "error", "label": "Stage failed", "status": "fail", "detail": msg}]},
        )
        for remaining in ("select", "draft", "verify"):
            db.skip_stage(run_id, remaining, "Skipped after research failure")
        db.update_run(
            run_id,
            {"status": "failed", "outcome": "failed", "finished": True, "error": {"code": "research_failed", "message": msg}},
        )
        return {"has_error": True, "error_message": msg, "error_stage": "research"}

    findings = research["findings"][:6]
    db.clear_findings(run_id)
    for idx, f in enumerate(findings):
        db.add_finding(run_id, idx, f)
    db.update_run(run_id, {"sources": research["sources"], "conflicts": research["conflicts"]})

    r_checks = _research_checks({**research, "findings": findings})
    r_status = "warn" if (not findings or research["conflicts"] or any(c["status"] == "warn" for c in r_checks)) else "ok"
    r_summary = research["summary"] if not findings else f"{len(findings)} signal(s) from {len(research['sources'])} source(s)"

    db.finish_stage(run_id, "research", r_status, r_summary, {"checks": r_checks, "queries": research["queries"]})

    return {"research": research, "findings": findings, "has_error": False}


async def select_node(state: OutreachState) -> dict[str, Any]:
    run_id = state["run_id"]
    db.start_stage(run_id, "select")

    findings = state["findings"]
    selection = select_hook(findings)
    usable_count = sum(1 for f in findings if f.get("sensitivity") == "none")

    select_checks = [
        {"id": "candidates", "label": "Non-sensitive candidates", "status": "ok" if usable_count else "warn", "detail": f"{usable_count} usable signal(s)"},
        {"id": "suppressed", "label": "Suppressed sensitive signals", "status": "warn" if selection["suppressed"] else "ok", "detail": "; ".join(f["title"] for f in selection["suppressed"]) if selection["suppressed"] else "None"},
        {"id": "hook", "label": "Hook selected", "status": "ok" if selection["hook"] else "warn", "detail": f"{selection['hook']['title']} (score {selection['score']:.2f})" if selection["hook"] else (selection["reason"] or "No hook")},
    ]

    hook = selection["hook"]
    if not hook:
        db.finish_stage(run_id, "select", "warn", selection["reason"] or "No hook selected", {"checks": select_checks})
        db.skip_stage(run_id, "draft", "No hook — LangGraph conditionally halted to save LLM tokens and avoid hallucinating")
        db.skip_stage(run_id, "verify", "No draft to verify")
        db.update_run(run_id, {"status": "completed", "outcome": "needs_info", "confidence": 0.25, "finished": True})
        return {"selection": selection, "hook": None, "has_hook": False}

    selected_idx = next((i for i, f in enumerate(findings) if f["sourceUrl"] == hook["sourceUrl"] and f["title"] == hook["title"]), 0)
    db.select_finding(run_id, selected_idx)
    db.finish_stage(run_id, "select", "warn" if selection["suppressed"] else "ok", f"Selected: {hook['title']} (score {hook_score(hook):.2f})", {"checks": select_checks})

    return {"selection": selection, "hook": hook, "has_hook": True}


async def draft_node(state: OutreachState) -> dict[str, Any]:
    run_id = state["run_id"]
    db.start_stage(run_id, "draft")

    prospect = state["prospect"]
    normalized = state["normalized"] or normalize_prospect(prospect)
    hook = state["hook"]
    findings = state["findings"]

    try:
        if state["live"]:
            draft_res = await gemini_draft(normalized, hook, findings)
        else:
            draft_res = await _simulated_draft(prospect, hook)
    except Exception as exc:
        msg = str(exc)
        db.finish_stage(
            run_id,
            "draft",
            "fail",
            msg,
            {"checks": [{"id": "error", "label": "Stage failed", "status": "fail", "detail": msg}]},
        )
        db.skip_stage(run_id, "verify", "Skipped after draft failure")
        db.update_run(
            run_id,
            {"status": "failed", "outcome": "failed", "finished": True, "error": {"code": "draft_failed", "message": msg}},
        )
        return {"has_error": True, "error_message": msg, "error_stage": "draft"}

    word_count = len(draft_res["body"].split())
    draft_checks = [
        {"id": "length", "label": "Word count", "status": "ok" if 70 <= word_count <= 170 else "warn", "detail": f"{word_count} words"},
        {"id": "claims", "label": "Claim mapping", "status": "ok" if draft_res["claims"] else "warn", "detail": f"{len(draft_res['claims'])} claim(s) mapped to sources"},
    ]
    db.finish_stage(run_id, "draft", "ok" if draft_res["claims"] else "warn", f"Subject: {draft_res['subject']} · {word_count} words", {"checks": draft_checks})

    return {"draft_result": draft_res, "has_error": False}


async def verify_node(state: OutreachState) -> dict[str, Any]:
    run_id = state["run_id"]
    db.start_stage(run_id, "verify")

    draft_res = state["draft_result"]
    findings = state["findings"]
    selection = state["selection"]

    verification = verify_claims(draft_res["claims"], findings)
    unsupported = verification["unsupported"]

    verify_checks = [
        {"id": "grounding", "label": "Claim grounding", "status": "warn" if unsupported else "ok", "detail": f"{len(unsupported)} claim(s) not backed by retrieved sources" if unsupported else "All mapped claims match retrieved sources"},
        {"id": "review", "label": "Human gate", "status": "ok", "detail": "Waiting for human approval — never auto-sends"},
    ]
    db.finish_stage(
        run_id,
        "verify",
        "warn" if unsupported else "ok",
        f"{len(unsupported)} unsupported claim(s) flagged" if unsupported else "Grounded · ready for human review",
        {"checks": verify_checks},
    )

    db.create_draft(run_id, draft_res["subject"], draft_res["body"], state["hook"]["title"], unsupported)
    research_conflicts = (state["research"] or {}).get("conflicts", [])
    suppressed = (selection or {}).get("suppressed", [])
    top_score = (selection or {}).get("score", 0.5)

    conf = confidence_score(top_score, len(findings), len(research_conflicts), len(suppressed), len(unsupported))
    db.update_run(run_id, {"status": "completed", "outcome": "ready_for_review", "confidence": conf, "finished": True})

    return {"verification": verification}


# Routing conditions
def route_after_normalize(state: OutreachState) -> str:
    return END if state.get("has_error") else "research"


def route_after_research(state: OutreachState) -> str:
    return END if state.get("has_error") else "select"


def route_after_select(state: OutreachState) -> str:
    # If no hook found, LangGraph branches directly to END (saving draft LLM tokens!)
    return "draft" if state.get("has_hook") else END


def route_after_draft(state: OutreachState) -> str:
    return END if state.get("has_error") else "verify"


def build_outreach_graph() -> StateGraph:
    workflow = StateGraph(OutreachState)

    workflow.add_node("normalize", normalize_node)
    workflow.add_node("research", research_node)
    workflow.add_node("select", select_node)
    workflow.add_node("draft", draft_node)
    workflow.add_node("verify", verify_node)

    workflow.set_entry_point("normalize")

    workflow.add_conditional_edges("normalize", route_after_normalize, {"research": "research", END: END})
    workflow.add_conditional_edges("research", route_after_research, {"select": "select", END: END})
    workflow.add_conditional_edges("select", route_after_select, {"draft": "draft", END: END})
    workflow.add_conditional_edges("draft", route_after_draft, {"verify": "verify", END: END})
    workflow.add_edge("verify", END)

    return workflow.compile()


outreach_graph = build_outreach_graph()


async def execute_run_graph(run_id: str) -> None:
    run = db.get_run(run_id)
    if not run:
        return
    prospect = db.get_prospect(run["prospectId"])
    if not prospect:
        db.update_run(run_id, {"status": "failed", "error": {"code": "missing_prospect", "message": "Prospect not found"}})
        return

    live = is_live()
    mode = "gemini" if live else "simulated"
    db.update_run(run_id, {"status": "running", "provider": mode, "model": gemini_model() if live else "fixture/demo"})

    initial_state: OutreachState = {
        "run_id": run_id,
        "prospect_id": prospect["id"],
        "prospect": prospect,
        "live": live,
        "normalized": None,
        "research": None,
        "findings": [],
        "selection": None,
        "hook": None,
        "draft_result": None,
        "verification": None,
        "has_error": False,
        "error_message": None,
        "error_stage": None,
        "has_hook": False,
    }

    await outreach_graph.ainvoke(initial_state)
