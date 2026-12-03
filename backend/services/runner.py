import asyncio
import json
from typing import Any

from backend.config import gemini_model, is_live, simulated_fixtures_path
from backend.models import database as db
from backend.services.gemini import gemini_draft, gemini_research
from backend.services.rules import (
    confidence_score,
    first_name,
    hook_score,
    normalize_prospect,
    select_hook,
    verify_claims,
)


def _load_simulated_template() -> dict[str, Any]:
    path = simulated_fixtures_path()
    if not path.exists():
        return {"summary": "Simulated mode.", "queries": [], "conflicts": [], "findings": [], "draft": None}
    return json.loads(path.read_text(encoding="utf-8"))


async def _simulated_research(prospect: dict[str, Any]) -> dict[str, Any]:
    await asyncio.sleep(0.35)
    tpl = _load_simulated_template()
    company = prospect["company"]
    domain = prospect.get("domain") or "example.com"
    name = prospect["name"]
    findings = []
    sources = []
    for f in tpl.get("findings") or []:
        url = f"https://simulated.invalid/{f.get('slug', 'signal')}"
        s_title = str(f.get("source_title", "")).format(company=company, domain=domain, name=name)
        findings.append({
            "title": str(f.get("title", "")).format(company=company, domain=domain, name=name),
            "detail": str(f.get("detail", "")).format(company=company, domain=domain, name=name),
            "sourceUrl": url,
            "sourceTitle": s_title,
            "publishedAt": f.get("published_at"),
            "strength": float(f.get("strength", 0.7)),
            "sensitivity": f.get("sensitivity", "none"),
            "claim": str(f.get("claim", "")).format(company=company, domain=domain, name=name),
            "verified": True,
        })
        sources.append({"url": url, "title": s_title})

    return {
        "summary": str(tpl.get("summary", "Simulated mode.")).format(company=company, domain=domain, name=name),
        "queries": [str(q).format(company=company, domain=domain, name=name) for q in (tpl.get("queries") or [])],
        "findings": findings,
        "sources": sources,
        "conflicts": tpl.get("conflicts") or [],
        "provider": "simulated",
        "model": "fixture/demo",
    }


async def _simulated_draft(prospect: dict[str, Any], hook: dict[str, Any]) -> dict[str, Any]:
    await asyncio.sleep(0.35)
    tpl = _load_simulated_template()
    d = tpl.get("draft") or {}
    company = prospect["company"]
    fname = first_name(prospect["name"])
    subject = str(d.get("subject", f"{company} — quick question")).format(company=company, first_name=fname)
    body = str(d.get("body", f"Hi {fname},\n\nWanted to reach out about {company}.\n\nBest,\nAman")).format(company=company, first_name=fname)
    return {
        "subject": subject,
        "body": body,
        "hook": hook["title"],
        "claims": [{"sentence": body.splitlines()[2] if len(body.splitlines()) > 2 else body, "sourceUrl": hook["sourceUrl"]}],
        "provider": "simulated",
        "model": "fixture/demo",
    }


def _fail_run(run_id: str, stage: str, message: str, code: str) -> None:
    db.finish_stage(run_id, stage, "fail", message, {"checks": [{"id": "error", "label": "Stage failed", "status": "fail", "detail": message}]})
    for remaining in ("research", "select", "draft", "verify"):
        if remaining != stage:
            db.skip_stage(run_id, remaining, "Skipped after an earlier failure")
    db.update_run(run_id, {"status": "failed", "outcome": "failed", "finished": True, "error": {"code": code, "message": message}})


def _research_checks(result: dict[str, Any]) -> list[dict[str, Any]]:
    findings = result["findings"]
    unverified = sum(1 for f in findings if not f.get("verified"))
    sensitive = sum(1 for f in findings if f.get("sensitivity") == "sensitive")
    checks = [
        {"id": "sources", "label": "Sources retrieved", "status": "ok" if findings else "warn", "detail": f"{len(result['sources'])} source(s), {len(findings)} finding(s)"},
        {"id": "conflicts", "label": "Source conflicts", "status": "warn" if result["conflicts"] else "ok", "detail": " ".join(result["conflicts"]) if result["conflicts"] else "No conflicts detected"},
        {"id": "sensitive", "label": "Sensitive signals", "status": "warn" if sensitive else "ok", "detail": f"{sensitive} sensitive finding(s) will be excluded from hook selection" if sensitive else "None detected"},
    ]
    if result["provider"] == "gemini":
        checks.append({"id": "grounding", "label": "Grounding metadata", "status": "ok" if unverified == 0 else "warn", "detail": "Every cited URL appeared in search grounding" if unverified == 0 else f"{unverified} cited URL(s) not corroborated by grounding metadata"})
    else:
        checks.append({"id": "simulated", "label": "Retrieval mode", "status": "warn", "detail": "Simulated mode — sources are demo fixtures, not live retrieval"})
    return checks


async def execute_run(run_id: str) -> None:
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

    normalized = normalize_prospect(prospect)

    # 1. normalize
    db.start_stage(run_id, "normalize")
    if not live:
        await asyncio.sleep(0.2)
    warnings = sum(1 for c in normalized["checks"] if c["status"] != "ok")
    db.finish_stage(run_id, "normalize", "warn" if warnings else "ok", f"{normalized['name']} · {normalized['company']} · {warnings} warning(s)", {"checks": normalized["checks"], "queries": normalized["queries"]})

    # 2. research
    db.start_stage(run_id, "research")
    try:
        research = await gemini_research(prospect, normalized) if live else await _simulated_research(prospect)
    except Exception as exc:
        _fail_run(run_id, "research", str(exc), "research_failed")
        return

    findings = research["findings"][:6]
    db.clear_findings(run_id)
    for idx, f in enumerate(findings):
        db.add_finding(run_id, idx, f)
    db.update_run(run_id, {"sources": research["sources"], "conflicts": research["conflicts"]})

    r_checks = _research_checks({**research, "findings": findings})
    r_status = "warn" if (not findings or research["conflicts"] or any(c["status"] == "warn" for c in r_checks)) else "ok"
    r_summary = research["summary"] if not findings else f"{len(findings)} signal(s) from {len(research['sources'])} source(s)"
    db.finish_stage(run_id, "research", r_status, r_summary, {"checks": r_checks, "queries": research["queries"]})

    # 3. select hook
    db.start_stage(run_id, "select")
    if not live:
        await asyncio.sleep(0.25)
    selection = select_hook(findings)
    usable_count = sum(1 for f in findings if f["sensitivity"] == "none")
    select_checks = [
        {"id": "candidates", "label": "Non-sensitive candidates", "status": "ok" if usable_count else "warn", "detail": f"{usable_count} usable signal(s)"},
        {"id": "suppressed", "label": "Suppressed sensitive signals", "status": "warn" if selection["suppressed"] else "ok", "detail": "; ".join(f["title"] for f in selection["suppressed"]) if selection["suppressed"] else "None"},
        {"id": "hook", "label": "Hook selected", "status": "ok" if selection["hook"] else "warn", "detail": f"{selection['hook']['title']} (score {selection['score']:.2f})" if selection["hook"] else (selection["reason"] or "No hook")},
    ]

    if not selection["hook"]:
        db.finish_stage(run_id, "select", "warn", selection["reason"] or "No hook selected", {"checks": select_checks})
        db.skip_stage(run_id, "draft", "No hook — the process stopped instead of inventing one")
        db.skip_stage(run_id, "verify", "No draft to verify")
        db.update_run(run_id, {"status": "completed", "outcome": "needs_info", "confidence": 0.25, "finished": True})
        return

    hook = selection["hook"]
    selected_idx = next((i for i, f in enumerate(findings) if f["sourceUrl"] == hook["sourceUrl"] and f["title"] == hook["title"]), 0)
    db.select_finding(run_id, selected_idx)
    db.finish_stage(run_id, "select", "warn" if selection["suppressed"] else "ok", f"Selected: {hook['title']} (score {hook_score(hook):.2f})", {"checks": select_checks})

    # 4. draft
    db.start_stage(run_id, "draft")
    try:
        draft_res = await gemini_draft(normalized, hook, findings) if live else await _simulated_draft(prospect, hook)
    except Exception as exc:
        _fail_run(run_id, "draft", str(exc), "draft_failed")
        return

    word_count = len(draft_res["body"].split())
    draft_checks = [
        {"id": "length", "label": "Word count", "status": "ok" if 70 <= word_count <= 170 else "warn", "detail": f"{word_count} words"},
        {"id": "claims", "label": "Claim mapping", "status": "ok" if draft_res["claims"] else "warn", "detail": f"{len(draft_res['claims'])} claim(s) mapped to sources"},
    ]
    db.finish_stage(run_id, "draft", "ok" if draft_res["claims"] else "warn", f"Subject: {draft_res['subject']} · {word_count} words", {"checks": draft_checks})

    # 5. verify
    db.start_stage(run_id, "verify")
    if not live:
        await asyncio.sleep(0.2)
    verification = verify_claims(draft_res["claims"], findings)
    unsupported = verification["unsupported"]
    verify_checks = [
        {"id": "grounding", "label": "Claim grounding", "status": "warn" if unsupported else "ok", "detail": f"{len(unsupported)} claim(s) not backed by retrieved sources" if unsupported else "All mapped claims match retrieved sources"},
        {"id": "review", "label": "Human gate", "status": "ok", "detail": "Waiting for human approval — never auto-sends"},
    ]
    db.finish_stage(run_id, "verify", "warn" if unsupported else "ok", f"{len(unsupported)} unsupported claim(s) flagged" if unsupported else "Grounded · ready for human review", {"checks": verify_checks})

    db.create_draft(run_id, draft_res["subject"], draft_res["body"], hook["title"], unsupported)
    conf = confidence_score(selection["score"], len(findings), len(research["conflicts"]), len(selection["suppressed"]), len(unsupported))
    db.update_run(run_id, {"status": "completed", "outcome": "ready_for_review", "confidence": conf, "finished": True})


def run_in_background(run_id: str) -> None:
    from backend.services.graph import execute_run_graph
    asyncio.create_task(execute_run_graph(run_id))
