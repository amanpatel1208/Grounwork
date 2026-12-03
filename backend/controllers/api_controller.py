import sys
from typing import Optional

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from backend.config import gemini_model, is_live
from backend.models import database as db
from backend.models.schemas import DraftPatch, ProspectCreate, ReviewBody
from backend.services.rate_limit import check_run_rate_limit
from backend.services.runner import run_in_background
from backend.services.targeted_research import run_targeted_in_background

router = APIRouter(prefix="/api")


class TargetedResearchBody(BaseModel):
    instruction: str


def _blank_to_null(value: Optional[str]) -> Optional[str]:
    trimmed = (value or "").strip()
    return trimmed or None


def _not_found(message: str) -> JSONResponse:
    return JSONResponse(status_code=404, content={"error": {"code": "not_found", "message": message}})


@router.get("/health")
def get_health():
    return {
        "ok": True,
        "service": "groundwork",
        "version": "0.1.0",
        "runtime": f"python {sys.version.split()[0]}",
        "mode": "gemini" if is_live() else "simulated",
        "gemini": is_live(),
        "model": gemini_model(),
    }


@router.get("/stats")
def get_stats():
    return db.stats()


@router.get("/prospects")
def list_prospects():
    return {"prospects": db.list_prospect_summaries(), "stats": db.stats()}


@router.get("/prospects/{prospect_id}")
def show_prospect(prospect_id: str):
    detail = db.get_prospect_detail(prospect_id)
    if not detail:
        return _not_found("Prospect not found")
    return detail


@router.post("/prospects", status_code=201)
async def store_prospect(request: Request, body: ProspectCreate):
    if limited := check_run_rate_limit(request):
        return limited
    prospect_id = db.create_prospect({
        "name": body.name.strip(),
        "company": body.company.strip(),
        "domain": _blank_to_null(body.domain),
        "role": _blank_to_null(body.role),
        "linkedinUrl": _blank_to_null(body.linkedinUrl),
        "notes": _blank_to_null(body.notes),
    })
    try:
        run_id = db.reserve_full_run(prospect_id)
    except db.FullRunLimitReached as exc:
        return JSONResponse(
            status_code=403,
            content={"error": {"code": "full_run_limit_reached", "message": str(exc)}},
        )
    run_in_background(run_id)
    return {"prospectId": prospect_id, "runId": run_id}


@router.post("/prospects/{prospect_id}/run", status_code=202)
async def trigger_prospect_run(request: Request, prospect_id: str):
    if limited := check_run_rate_limit(request):
        return limited
    prospect = db.get_prospect(prospect_id)
    if not prospect:
        return _not_found("Prospect not found")
    try:
        run_id = db.reserve_full_run(prospect["id"])
    except db.FullRunLimitReached as exc:
        return JSONResponse(
            status_code=403,
            content={"error": {"code": "full_run_limit_reached", "message": str(exc)}},
        )
    run_in_background(run_id)
    return {"runId": run_id}


@router.post("/prospects/{prospect_id}/targeted-research", status_code=202)
async def trigger_targeted_research(request: Request, prospect_id: str, body: TargetedResearchBody):
    if limited := check_run_rate_limit(request):
        return limited
    instruction = body.instruction.strip()
    if not instruction or len(instruction) > 500:
        return JSONResponse(
            status_code=400,
            content={
                "error": {
                    "code": "invalid_request",
                    "message": "Instruction must be 1 to 500 characters.",
                }
            },
        )
    prospect = db.get_prospect(prospect_id)
    if not prospect:
        return _not_found("Prospect not found")
    try:
        targeted_run_id = db.reserve_targeted_run(prospect["id"], instruction)
    except db.FullRunsNotExhausted as exc:
        return JSONResponse(
            status_code=400,
            content={"error": {"code": "full_runs_not_exhausted", "message": str(exc)}},
        )
    except db.TargetedRunLimitReached as exc:
        return JSONResponse(
            status_code=403,
            content={"error": {"code": "targeted_limit_reached", "message": str(exc)}},
        )
    run_targeted_in_background(targeted_run_id)
    return {"targetedRunId": targeted_run_id}


@router.get("/runs")
def list_runs(limit: int = Query(default=20, ge=1, le=200)):
    return {"runs": db.list_recent_runs(limit)}


@router.get("/runs/{run_id}")
def show_run(run_id: str):
    detail = db.get_run_detail(run_id)
    if not detail:
        return _not_found("Run not found")
    return detail


@router.post("/runs/{run_id}/review")
def review_run(run_id: str, body: ReviewBody):
    run = db.get_run(run_id)
    if not run:
        return _not_found("Run not found")
    draft = db.get_draft(run["id"])
    if draft:
        db.update_draft(draft["id"], {"status": body.status})
    db.update_run(run["id"], {"reviewStatus": body.status})
    return {"run": db.get_run(run["id"]), "draft": db.get_draft(run["id"])}


@router.patch("/drafts/{draft_id}")
def patch_draft(draft_id: str, body: DraftPatch):
    draft = db.get_draft_by_id(draft_id)
    if not draft:
        return _not_found("Draft not found")
    patch = body.model_dump(exclude_unset=True)
    updated = db.update_draft(draft["id"], patch)
    if body.status is not None:
        db.update_run(draft["runId"], {"reviewStatus": body.status})
    return {"draft": updated, "run": db.get_run(draft["runId"])}
