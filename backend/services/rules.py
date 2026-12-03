import re
from datetime import datetime, timezone
from typing import Any, Optional


def normalize_linkedin_url(raw: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    trimmed = (raw or "").strip()
    if not trimmed:
        return None, None
    normalized = trimmed
    if re.match(r"^inkedin\.com/", normalized, re.I):
        normalized = f"https://www.l{normalized}"
    elif re.match(r"^(?:www\.)?linkedin\.com/", normalized, re.I):
        normalized = f"https://{normalized}"
    m = re.search(r"linkedin\.com/in/([^/?#]+)", normalized, re.I)
    return normalized, (m.group(1) if m else None)


def normalize_prospect(prospect: dict[str, Any]) -> dict[str, Any]:
    name = prospect["name"].strip()
    company = prospect["company"].strip()
    domain = (prospect.get("domain") or "").strip() or None
    role = (prospect.get("role") or "").strip() or None
    linkedin_url, linkedin_handle = normalize_linkedin_url(prospect.get("linkedinUrl"))

    checks = [
        {"id": "name", "label": "Prospect name", "status": "ok" if len(name) > 2 else "fail", "detail": name if len(name) > 2 else "Missing or too short"},
        {"id": "company", "label": "Company", "status": "ok" if len(company) > 1 else "fail", "detail": company if len(company) > 1 else "Missing"},
        {"id": "domain", "label": "Company domain", "status": "ok" if domain else "warn", "detail": domain or "Not provided — research will rely on name + company"},
        {"id": "role", "label": "Role", "status": "ok" if role else "warn", "detail": role or "Not provided — the draft will avoid role-specific claims"},
        {"id": "identity", "label": "Disambiguating identifier", "status": "ok" if (domain or linkedin_url) else "warn", "detail": "Domain or profile URL available" if (domain or linkedin_url) else "Common names may retrieve the wrong person"},
    ]

    queries = [f'"{name}" "{company}"', f"{company} (funding OR hiring OR launch OR announcement) 2026"]
    if role:
        queries.append(f'"{name}" {role} {company}')
    if domain:
        queries.append(f"site:{domain} (news OR blog OR announcement OR launch)")
    if linkedin_handle:
        queries.append(f"site:linkedin.com/in/{linkedin_handle}")

    return {"name": name, "company": company, "domain": domain, "role": role, "linkedinUrl": linkedin_url, "linkedinHandle": linkedin_handle, "queries": queries, "checks": checks}


def recency_factor(published_at: Optional[str]) -> float:
    if not published_at:
        return 0.7
    try:
        dt = datetime.fromisoformat(published_at.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        days = (datetime.now(timezone.utc) - dt).total_seconds() / 86400.0
    except Exception:
        return 0.7
    if days <= 90:
        return 1.0
    if days <= 180:
        return 0.9
    if days <= 365:
        return 0.75
    return 0.6


def hook_score(finding: dict[str, Any]) -> float:
    return float(finding["strength"]) * recency_factor(finding.get("publishedAt"))


def select_hook(findings: list[dict[str, Any]]) -> dict[str, Any]:
    usable = [f for f in findings if f.get("sensitivity") == "none"]
    suppressed = [f for f in findings if f.get("sensitivity") == "sensitive"]
    if not usable:
        reason = (
            "Only sensitive signals were found. The process will not build a pitch on them."
            if suppressed
            else "No usable public signal was found."
        )
        return {"hook": None, "score": 0.0, "suppressed": suppressed, "reason": reason}

    ranked = sorted(usable, key=hook_score, reverse=True)
    top = ranked[0]
    score = hook_score(top)
    if score < 0.35:
        return {"hook": None, "score": score, "suppressed": suppressed, "reason": f"Best available signal scored {score:.2f}, below the 0.35 threshold."}
    return {"hook": top, "score": score, "suppressed": suppressed, "reason": None}


def verify_claims(claims: list[dict[str, str]], findings: list[dict[str, Any]]) -> dict[str, Any]:
    sources = {f["sourceUrl"] for f in findings}
    unsupported = [c["sentence"] for c in claims if c["sourceUrl"] not in sources]
    total = len(claims) or 1
    verified_count = len(claims) - len(unsupported)
    return {"unsupported": unsupported, "verifiedClaims": verified_count, "coverage": verified_count / total}


def confidence_score(top_score: float, finding_count: int, conflict_count: int, suppressed_count: int, unsupported_count: int) -> float:
    raw = (
        0.2
        + 0.45 * min(1.0, top_score)
        + 0.05 * min(3, finding_count)
        - 0.08 * min(2, conflict_count)
        - 0.03 * min(1, suppressed_count)
        - (0.15 if unsupported_count > 0 else 0.0)
    )
    return max(0.2, min(0.95, raw))


def first_name(name: str) -> str:
    parts = name.strip().split()
    return parts[0] if parts else name
