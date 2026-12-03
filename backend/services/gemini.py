import asyncio
import json
import re
from datetime import datetime, timezone
from typing import Any, Optional
from urllib.parse import urlparse

import httpx

from backend.config import gemini_key, gemini_model

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models"


def _parse_json_loose(text: str) -> dict[str, Any]:
    cleaned = re.sub(r"^\s*```(?:json)?", "", text, flags=re.I)
    cleaned = re.sub(r"```\s*$", "", cleaned).strip()
    try:
        return json.loads(cleaned)
    except Exception:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start == -1 or end <= start:
            raise ValueError("Gemini did not return JSON")
        return json.loads(cleaned[start : end + 1])


def _extract_text(data: dict[str, Any]) -> str:
    parts = (data.get("candidates") or [{}])[0].get("content", {}).get("parts") or []
    return "".join(p.get("text", "") for p in parts if isinstance(p, dict) and isinstance(p.get("text"), str))


def _grounding_sources(data: dict[str, Any]) -> list[dict[str, str]]:
    chunks = (data.get("candidates") or [{}])[0].get("groundingMetadata", {}).get("groundingChunks") or []
    seen: set[str] = set()
    sources: list[dict[str, str]] = []
    for chunk in chunks:
        web = (chunk or {}).get("web") or {}
        uri = web.get("uri")
        if not isinstance(uri, str) or not re.match(r"^https?://", uri, re.I):
            continue
        key = uri.rstrip("/")
        if key in seen:
            continue
        seen.add(key)
        sources.append({"url": uri, "title": web.get("title") or uri})
    return sources


def _same_url(a: str, b: str) -> bool:
    return a.rstrip("/") == b.rstrip("/")


def _matches_grounded(source_url: str, grounded: list[dict[str, str]]) -> bool:
    try:
        host = urlparse(source_url).hostname or ""
        host = re.sub(r"^www\.", "", host).lower()
    except Exception:
        host = ""
    for g in grounded:
        if _same_url(g["url"], source_url):
            return True
        if host and host in (g.get("title") or "").lower():
            return True
    return False


def _as_date(value: Any) -> Optional[str]:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.isoformat().replace("+00:00", "Z")
    except Exception:
        return None


async def _call_gemini(body: dict[str, Any], timeout_s: float = 60.0) -> dict[str, Any]:
    key = gemini_key()
    if not key:
        raise RuntimeError("GEMINI_API_KEY is not set")
    model = gemini_model()
    url = f"{ENDPOINT}/{model}:generateContent"

    async with httpx.AsyncClient(timeout=timeout_s) as client:
        for attempt in range(2):
            resp = await client.post(url, params={"key": key}, json=body)
            if resp.status_code in (429, 503) and attempt == 0:
                await asyncio.sleep(2.0)
                continue
            if not resp.is_success:
                raise RuntimeError(f"Gemini returned {resp.status_code}: {resp.text[:300]}")
            return resp.json()
    raise RuntimeError("Gemini request failed")


def _parse_research_response(data: dict[str, Any], default_queries: list[str]) -> dict[str, Any]:
    text = _extract_text(data)
    if not text:
        raise RuntimeError("Gemini returned no text")
    parsed = _parse_json_loose(text)

    grounded = _grounding_sources(data)
    findings: list[dict[str, Any]] = []

    for item in parsed.get("findings") or []:
        if not isinstance(item, dict):
            continue
        source_url = str(item.get("source_url") or "").strip()
        if not re.match(r"^https?://", source_url, re.I):
            continue
        title = str(item.get("title") or "").strip()
        claim = str(item.get("claim") or "").strip()
        if not title or not claim:
            continue
        try:
            strength = max(0.0, min(1.0, float(item.get("strength", 0.5))))
        except Exception:
            strength = 0.5
        findings.append({
            "title": title,
            "detail": str(item.get("detail") or claim).strip(),
            "sourceUrl": source_url,
            "sourceTitle": str(item.get("source_title") or source_url).strip(),
            "publishedAt": _as_date(item.get("published_at")),
            "strength": strength,
            "sensitivity": "sensitive" if str(item.get("sensitivity")) == "sensitive" else "none",
            "claim": claim,
            "verified": _matches_grounded(source_url, grounded),
        })

    sources = list(grounded)
    for f in findings:
        if not any(_same_url(s["url"], f["sourceUrl"]) for s in sources):
            sources.append({"url": f["sourceUrl"], "title": f["sourceTitle"]})

    queries = [str(q).strip() for q in (parsed.get("queries") or []) if str(q).strip()] or default_queries
    conflicts = [str(c).strip() for c in (parsed.get("conflicts") or []) if str(c).strip()]
    unverified = sum(1 for f in findings if not f["verified"])

    return {
        "summary": str(parsed.get("summary") or "Research completed.").strip(),
        "queries": queries,
        "findings": findings,
        "sources": sources,
        "conflicts": conflicts,
        "provider": "gemini",
        "model": gemini_model(),
        "warning": f"{unverified} finding(s) cite a URL that did not appear in search grounding metadata; marked unverified." if unverified else None,
    }


async def gemini_research(prospect: dict[str, Any], normalized: dict[str, Any]) -> dict[str, Any]:
    lines = [
        "You are a B2B research analyst. Use Google Search to research this prospect and their company.",
        "",
        f"Prospect: {normalized['name']}",
        f"Role: {normalized['role'] or 'unknown'}",
        f"Company: {normalized['company']}",
        f"Domain: {normalized['domain'] or 'unknown'}",
        f"LinkedIn: {normalized['linkedinUrl'] or 'unknown'}",
    ]
    if normalized.get("linkedinHandle"):
        lines.append(f"LinkedIn Handle: {normalized['linkedinHandle']}")
    if prospect.get("notes"):
        lines.append(f"Rep note (unverified): {prospect['notes']}")
    lines.extend([
        "",
        "Find 1 to 6 specific, recent, verifiable signals that could justify a personalised outreach email.",
        "Rules:",
        "- Search for both person-specific signals (talks, interviews, posts, role changes, LinkedIn snippet) and company-level signals (product launches, funding, hiring, partnerships, engineering blog posts).",
        "- LinkedIn profiles are often gated; if person-specific open-web press is not found, return verifiable company-level signals for the company and note in summary/conflicts that the individual's role was not independently corroborated on the open web.",
        "- Only include a signal if a real source URL appeared in your search results.",
        "- Prefer the last 12 months. Include the publication date when known.",
        "- Mark layoffs, lawsuits, health issues, personal tragedy and politics as sensitive.",
        "- Never infer private personal data (home address, personal email, family).",
        "- If neither person-specific nor company-level verifiable signals exist, return an empty findings array and explain in summary.",
        "- Never invent a URL or a fact.",
        "",
        "Return ONLY JSON with this shape:",
        '{"summary":string,"queries":string[],"conflicts":string[],"findings":[{"title":string,"detail":string,"claim":string,"source_url":string,"source_title":string,"published_at":string|null,"strength":number,"sensitivity":"none"|"sensitive"}]}',
        "claim must be one factual sentence that the cited source directly supports.",
    ])

    data = await _call_gemini({
        "contents": [{"role": "user", "parts": [{"text": "\n".join(lines)}]}],
        "tools": [{"google_search": {}}],
        "generationConfig": {"temperature": 0.35, "maxOutputTokens": 2048},
    })
    return _parse_research_response(data, normalized["queries"])


async def gemini_targeted_research(
    prospect: dict[str, Any],
    normalized: dict[str, Any],
    instruction: str,
    existing_findings: list[dict[str, Any]],
) -> dict[str, Any]:
    existing_lines = [
        f"- {f.get('title', '').strip()}: {f.get('claim', '').strip()}"
        for f in existing_findings
        if f.get("title") or f.get("claim")
    ]
    lines = [
        "You are a B2B research analyst. Use Google Search to perform targeted follow-up research on this prospect and their company.",
        "",
        f"Prospect: {normalized['name']}",
        f"Role: {normalized['role'] or 'unknown'}",
        f"Company: {normalized['company']}",
        f"Domain: {normalized['domain'] or 'unknown'}",
        f"LinkedIn: {normalized['linkedinUrl'] or 'unknown'}",
    ]
    if normalized.get("linkedinHandle"):
        lines.append(f"LinkedIn Handle: {normalized['linkedinHandle']}")
    if prospect.get("notes"):
        lines.append(f"Rep note (unverified): {prospect['notes']}")
    lines.extend([
        "",
        f"Specific research target: {instruction}",
        "",
        "Existing findings already collected (DO NOT repeat these):",
        *(existing_lines or ["- None"]),
        "",
        "Find 1 to 4 NEW, specific, verifiable signals matching the specific research target above.",
        "Rules:",
        "- Do not repeat or rephrase any of the existing findings listed above.",
        "- Only include a signal if a real source URL appeared in your search results.",
        "- Prefer the last 12 months. Include the publication date when known.",
        "- Mark layoffs, lawsuits, health issues, personal tragedy and politics as sensitive.",
        "- Never infer private personal data (home address, personal email, family).",
        "- If no new verifiable signals match the target, return an empty findings array and explain in summary.",
        "- Never invent a URL or a fact.",
        "",
        "Return ONLY JSON with this shape:",
        '{"summary":string,"queries":string[],"conflicts":string[],"findings":[{"title":string,"detail":string,"claim":string,"source_url":string,"source_title":string,"published_at":string|null,"strength":number,"sensitivity":"none"|"sensitive"}]}',
        "claim must be one factual sentence that the cited source directly supports.",
    ])

    data = await _call_gemini({
        "contents": [{"role": "user", "parts": [{"text": "\n".join(lines)}]}],
        "tools": [{"google_search": {}}],
        "generationConfig": {"temperature": 0.35, "maxOutputTokens": 2048},
    })
    return _parse_research_response(data, normalized["queries"])


async def gemini_draft(normalized: dict[str, Any], hook: dict[str, Any], findings: list[dict[str, Any]]) -> dict[str, Any]:
    evidence = "\n".join(
        f"{i + 1}. {f['title']} — {f['claim']} (source: {f['sourceUrl']})"
        for i, f in enumerate(findings)
        if f.get("sensitivity") == "none"
    )
    prompt = "\n".join([
        "You are an expert executive outreach strategist at Zamp (zamp.com).",
        "Zamp provides AI-native operational infrastructure that automates complex back-office workflows:",
        "1. Accounts Payable (AP) & Invoice Processing: Extracting, line-item matching against POs/contracts, and exception handling without human fatigue.",
        "2. Vendor Onboarding & Compliance: Verifying tax IDs, banking details, and cross-checking documentation to eliminate payment fraud and manual back-and-forth.",
        "3. Financial Data Reconciliation: Bridging operational transactions to ERPs and ledgers in real-time.",
        "",
        "Write one bespoke cold outreach email from Aman at Zamp to this specific executive.",
        "",
        f"Prospect: {normalized['name']} ({normalized['role'] or 'role unknown'})",
        f"Company: {normalized['company']}",
        f"Selected hook: {hook['title']} — {hook['claim']}",
        f"Hook source: {hook['sourceUrl']}",
        "",
        "Available evidence (ground all factual statements in this):",
        evidence,
        "",
        "CRITICAL WRITING RULES:",
        "- 75 to 125 words. Crisp, natural peer-to-peer tone. Plain text only. No generic sales fluff or sycophancy.",
        "- TAILORED VALUE BRIDGE (DO NOT USE A COOKIE-CUTTER PITCH):",
        "  * Connect the selected hook directly to their specific operational friction.",
        "  * If they are scaling engineering/product: address how rapid product expansion increases vendor/infrastructure invoices that burden ops teams.",
        "  * If they are in finance/ops: address invoice reconciliation speed, multi-entity vendor onboarding, or payment accuracy.",
        "  * Explain concretely WHAT Zamp does for their exact situation, not a repeated generic company blurb.",
        "- DYNAMIC & CONTEXTUAL CALL TO ACTION (NEVER REPEAT '15 minutes next week'):",
        "  * Vary the closing based on the context. Examples:",
        "    - 'Open to a quick 10-minute workflow teardown on Thursday?'",
        "    - 'Worth a brief sync to see how peers in your space are handling this?'",
        "    - 'Would you be open to exchanging notes on how you currently automate this?'",
        "    - 'If you have 10 minutes next Tuesday, happy to share our benchmark data.'",
        "    - 'Open to a brief conversation if this is a priority for Q1?'",
        "- FACTUAL INTEGRITY: Every factual sentence regarding the prospect/company must be directly backed by a provided source URL.",
        "- Sign as 'Aman'.",
        "",
        'Return JSON: {"subject":string,"body":string,"claims":[{"sentence":string,"source_url":string}]}',
        "Each claim must be a sentence that appears in the body and must use one of the provided source URLs.",
    ])

    data = await _call_gemini({
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.65,
            "maxOutputTokens": 1024,
            "responseMimeType": "application/json",
            "responseSchema": {
                "type": "OBJECT",
                "properties": {
                    "subject": {"type": "STRING"},
                    "body": {"type": "STRING"},
                    "claims": {
                        "type": "ARRAY",
                        "items": {
                            "type": "OBJECT",
                            "properties": {"sentence": {"type": "STRING"}, "source_url": {"type": "STRING"}},
                            "required": ["sentence", "source_url"],
                        },
                    },
                },
                "required": ["subject", "body", "claims"],
            },
        },
    })

    text = _extract_text(data)
    if not text:
        raise RuntimeError("Gemini returned no draft text")
    parsed = _parse_json_loose(text)
    subject = str(parsed.get("subject") or "").strip()
    body = str(parsed.get("body") or "").strip()
    if not subject or not body:
        raise RuntimeError("Gemini draft was missing subject or body")

    claims = [
        {"sentence": str(c.get("sentence") or "").strip(), "sourceUrl": str(c.get("source_url") or "").strip()}
        for c in (parsed.get("claims") or [])
        if isinstance(c, dict) and str(c.get("sentence") or "").strip() and re.match(r"^https?://", str(c.get("source_url") or ""), re.I)
    ]

    return {
        "subject": subject,
        "body": body,
        "hook": hook["title"],
        "claims": claims,
        "provider": "gemini",
        "model": gemini_model(),
        "warning": "Draft returned no claim mappings; grounding could not be verified." if not claims else None,
    }


async def gemini_ping() -> dict[str, str]:
    data = await _call_gemini(
        {"contents": [{"role": "user", "parts": [{"text": "Reply with exactly: OK"}]}], "generationConfig": {"temperature": 0, "maxOutputTokens": 8}},
        timeout_s=20.0,
    )
    return {"model": gemini_model(), "text": _extract_text(data).strip()}
