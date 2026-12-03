import asyncio
from typing import Any

from backend.config import is_live
from backend.models import database as db
from backend.services.gemini import gemini_targeted_research
from backend.services.rules import normalize_prospect


async def _simulated_targeted_research(
    prospect: dict[str, Any],
    instruction: str,
) -> dict[str, Any]:
    await asyncio.sleep(0.25)
    company = prospect["company"]
    return {
        "summary": f"Simulated targeted research for {company}.",
        "queries": [f"{company} {instruction[:60]}"],
        "conflicts": [],
        "findings": [
            {
                "title": f"Simulated targeted signal for {company}",
                "detail": f"Demo fixture signal matching instruction: {instruction}",
                "sourceUrl": "https://simulated.invalid/targeted-signal",
                "sourceTitle": f"{company} Targeted Signal (Simulated)",
                "publishedAt": None,
                "strength": 0.78,
                "sensitivity": "none",
                "claim": f"{company} has a simulated public signal relevant to: {instruction}",
                "verified": True,
            }
        ],
        "sources": [
            {
                "url": "https://simulated.invalid/targeted-signal",
                "title": f"{company} Targeted Signal (Simulated)",
            }
        ],
        "provider": "simulated",
        "model": "simulated",
        "warning": None,
    }


async def execute_targeted_research(targeted_run_id: str) -> None:
    """Run targeted Gemini research (or simulated fallback) and append new findings without re-drafting."""
    targeted_run = db.get_targeted_run(targeted_run_id)
    if not targeted_run:
        return

    db.update_targeted_run(targeted_run_id, "running")
    try:
        prospect = db.get_prospect(targeted_run["prospectId"])
        if not prospect:
            raise RuntimeError("Prospect not found")
        latest_run = db.get_latest_run(targeted_run["prospectId"])
        if not latest_run:
            raise RuntimeError("No base run found for prospect")

        normalized = normalize_prospect(prospect)
        existing_findings = db.get_findings(latest_run["id"])
        if is_live():
            result = await gemini_targeted_research(
                prospect,
                normalized,
                targeted_run["instruction"],
                existing_findings,
            )
        else:
            result = await _simulated_targeted_research(
                prospect,
                targeted_run["instruction"],
            )

        next_seq = max((f["seq"] for f in existing_findings), default=0) + 1
        for offset, finding in enumerate(result.get("findings") or []):
            db.add_finding(
                latest_run["id"],
                next_seq + offset,
                finding,
                targeted_run_id=targeted_run_id,
            )

        db.update_targeted_run(targeted_run_id, "completed", completed=True)
    except Exception as exc:
        db.update_targeted_run(
            targeted_run_id,
            "failed",
            completed=True,
            error={"code": "targeted_research_failed", "message": str(exc)},
        )


def run_targeted_in_background(targeted_run_id: str) -> None:
    asyncio.create_task(execute_targeted_research(targeted_run_id))
