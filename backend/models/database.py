import csv
import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from backend.config import prospects_csv_path
from backend.models.db_pool import get_pool

STAGE_DEFS = [
    (1, "normalize", "Normalize prospect"),
    (2, "research", "Research public signals"),
    (3, "select", "Select the hook"),
    (4, "draft", "Draft the message"),
    (5, "verify", "Verify grounding"),
]

FULL_RUN_LIMIT = 3
TARGETED_RUN_LIMIT = 3


class FullRunLimitReached(Exception):
    """Raised when a prospect has reached the maximum number of full research runs."""

    def __init__(self, prospect_id: str, limit: int = FULL_RUN_LIMIT) -> None:
        self.prospect_id = prospect_id
        self.limit = limit
        super().__init__(f"Prospect {prospect_id} has reached the limit of {limit} full research runs.")


class FullRunsNotExhausted(Exception):
    """Raised when targeted research is requested before all full research runs are used."""

    def __init__(self, prospect_id: str, used: int, limit: int = FULL_RUN_LIMIT) -> None:
        self.prospect_id = prospect_id
        self.used = used
        self.limit = limit
        super().__init__(
            f"Prospect {prospect_id} has only used {used} of {limit} full research runs; exhaust full runs before targeted research."
        )


class TargetedRunLimitReached(Exception):
    """Raised when a prospect has reached the maximum number of targeted research runs."""

    def __init__(self, prospect_id: str, limit: int = TARGETED_RUN_LIMIT) -> None:
        self.prospect_id = prospect_id
        self.limit = limit
        super().__init__(f"Prospect {prospect_id} has reached the limit of {limit} targeted research runs.")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def new_id(prefix: str = "") -> str:
    return f"{prefix}{uuid.uuid4()}"


def parse_json(value: Any, fallback: Any) -> Any:
    if value is None or value == "":
        return fallback
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except Exception:
        return fallback


def _iso(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    return str(value)


def _advisory_lock_key(prospect_id: str) -> int:
    digest = hashlib.blake2b(prospect_id.encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, byteorder="big", signed=True)


def _map_prospect(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "company": row["company"],
        "domain": row["domain"],
        "role": row["role"],
        "linkedinUrl": row["linkedin_url"],
        "notes": row["notes"],
        "createdAt": _iso(row["created_at"]),
    }


def _map_run(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "prospectId": row["prospect_id"],
        "status": row["status"],
        "outcome": row["outcome"],
        "confidence": float(row["confidence"] or 0),
        "provider": row["provider"],
        "model": row["model"],
        "sources": parse_json(row["sources_json"], []),
        "conflicts": parse_json(row["conflicts_json"], []),
        "startedAt": _iso(row["started_at"]),
        "finishedAt": _iso(row["finished_at"]),
        "reviewStatus": row["review_status"],
        "error": parse_json(row["error_json"], None),
    }


def _map_stage(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "runId": row["run_id"],
        "seq": int(row["seq"]),
        "stage": row["stage"],
        "label": row["label"],
        "status": row["status"],
        "summary": row["summary"],
        "details": parse_json(row["details_json"], {}),
        "startedAt": _iso(row["started_at"]),
        "finishedAt": _iso(row["finished_at"]),
        "durationMs": int(row["duration_ms"]) if row["duration_ms"] is not None else None,
    }


def _map_finding(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "runId": row["run_id"],
        "seq": int(row["seq"]),
        "title": row["title"],
        "detail": row["detail"],
        "sourceUrl": row["source_url"],
        "sourceTitle": row["source_title"],
        "publishedAt": _iso(row["published_at"]),
        "strength": float(row["strength"]),
        "sensitivity": row["sensitivity"],
        "selected": bool(row["selected"]),
        "claim": row["claim"],
        "verified": bool(row["verified"]),
        "targetedRunId": row.get("targeted_run_id"),
    }


def _map_targeted_run(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "instruction": row["instruction"],
        "status": row["status"],
        "createdAt": _iso(row["created_at"]),
        "completedAt": _iso(row["completed_at"]),
    }


def _map_draft(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "runId": row["run_id"],
        "subject": row["subject"],
        "body": row["body"],
        "hook": row["hook"],
        "status": row["status"],
        "unsupported": parse_json(row["unsupported_json"], []),
        "createdAt": _iso(row["created_at"]),
        "updatedAt": _iso(row["updated_at"]),
    }


def create_prospect(data: dict[str, Any]) -> str:
    pid = new_id("prs_")
    with get_pool().connection() as conn:
        conn.execute(
            """INSERT INTO prospects (id, name, company, domain, role, linkedin_url, notes, created_at)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
            (
                pid,
                data["name"],
                data["company"],
                data.get("domain"),
                data.get("role"),
                data.get("linkedinUrl"),
                data.get("notes"),
                now_iso(),
            ),
        )
        conn.commit()
    return pid


def get_prospect(prospect_id: str) -> Optional[dict[str, Any]]:
    with get_pool().connection() as conn:
        with conn.transaction():
            row = conn.execute("SELECT * FROM prospects WHERE id = %s", (prospect_id,)).fetchone()
    return _map_prospect(row) if row else None


def create_run(prospect_id: str) -> str:
    rid = new_id("run_")
    with get_pool().connection() as conn:
        conn.execute(
            "INSERT INTO runs (id, prospect_id, status, started_at) VALUES (%s, %s, 'queued', %s)",
            (rid, prospect_id, now_iso()),
        )
        for seq, stage, label in STAGE_DEFS:
            conn.execute(
                "INSERT INTO stages (id, run_id, seq, stage, label, status) VALUES (%s, %s, %s, %s, %s, 'pending')",
                (new_id("stg_"), rid, seq, stage, label),
            )
        conn.commit()
    return rid


def reserve_full_run(prospect_id: str) -> str:
    """Atomically check the per-prospect run cap under a transaction advisory lock and insert a queued run."""
    lock_key = _advisory_lock_key(prospect_id)
    with get_pool().connection() as conn:
        with conn.transaction():
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (lock_key,))
            row = conn.execute(
                "SELECT COUNT(*) AS c FROM runs WHERE prospect_id = %s",
                (prospect_id,),
            ).fetchone()
            count = int(row["c"]) if row else 0
            if count >= FULL_RUN_LIMIT:
                raise FullRunLimitReached(prospect_id, FULL_RUN_LIMIT)

            rid = new_id("run_")
            conn.execute(
                "INSERT INTO runs (id, prospect_id, status, started_at) VALUES (%s, %s, 'queued', %s)",
                (rid, prospect_id, now_iso()),
            )
            for seq, stage, label in STAGE_DEFS:
                conn.execute(
                    "INSERT INTO stages (id, run_id, seq, stage, label, status) VALUES (%s, %s, %s, %s, %s, 'pending')",
                    (new_id("stg_"), rid, seq, stage, label),
                )
            return rid


def reserve_targeted_run(prospect_id: str, instruction: str) -> str:
    """Atomically verify full runs are exhausted, enforce targeted run cap under advisory lock, and insert a queued targeted run."""
    lock_key = _advisory_lock_key(prospect_id)
    with get_pool().connection() as conn:
        with conn.transaction():
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (lock_key,))
            full_row = conn.execute(
                "SELECT COUNT(*) AS c FROM runs WHERE prospect_id = %s",
                (prospect_id,),
            ).fetchone()
            full_count = int(full_row["c"]) if full_row else 0
            if full_count < FULL_RUN_LIMIT:
                raise FullRunsNotExhausted(prospect_id, full_count, FULL_RUN_LIMIT)

            targeted_row = conn.execute(
                "SELECT COUNT(*) AS c FROM targeted_runs WHERE prospect_id = %s",
                (prospect_id,),
            ).fetchone()
            targeted_count = int(targeted_row["c"]) if targeted_row else 0
            if targeted_count >= TARGETED_RUN_LIMIT:
                raise TargetedRunLimitReached(prospect_id, TARGETED_RUN_LIMIT)

            trid = new_id("trun_")
            conn.execute(
                "INSERT INTO targeted_runs (id, prospect_id, instruction, status, created_at) VALUES (%s, %s, %s, 'queued', %s)",
                (trid, prospect_id, instruction, now_iso()),
            )
            return trid


def get_targeted_run(targeted_run_id: str) -> Optional[dict[str, Any]]:
    with get_pool().connection() as conn:
        with conn.transaction():
            row = conn.execute("SELECT * FROM targeted_runs WHERE id = %s", (targeted_run_id,)).fetchone()
    if not row:
        return None
    return {**_map_targeted_run(row), "prospectId": row["prospect_id"]}


def update_targeted_run(
    targeted_run_id: str,
    status: str,
    *,
    completed: bool = False,
    error: Optional[dict[str, Any]] = None,
) -> None:
    sets = ["status = %s"]
    values: list[Any] = [status]
    if completed:
        sets.append("completed_at = %s")
        values.append(now_iso())
    if error is not None:
        sets.append("error_json = %s::jsonb")
        values.append(json.dumps(error))
    values.append(targeted_run_id)
    with get_pool().connection() as conn:
        conn.execute(f"UPDATE targeted_runs SET {', '.join(sets)} WHERE id = %s", values)
        conn.commit()


def list_targeted_runs(prospect_id: str) -> list[dict[str, Any]]:
    with get_pool().connection() as conn:
        with conn.transaction():
            rows = conn.execute(
                "SELECT * FROM targeted_runs WHERE prospect_id = %s ORDER BY created_at ASC",
                (prospect_id,),
            ).fetchall()
    return [_map_targeted_run(r) for r in rows]


def get_run(run_id: str) -> Optional[dict[str, Any]]:
    with get_pool().connection() as conn:
        with conn.transaction():
            row = conn.execute("SELECT * FROM runs WHERE id = %s", (run_id,)).fetchone()
    return _map_run(row) if row else None


def get_latest_run(prospect_id: str) -> Optional[dict[str, Any]]:
    with get_pool().connection() as conn:
        with conn.transaction():
            row = conn.execute(
                "SELECT * FROM runs WHERE prospect_id = %s ORDER BY started_at DESC LIMIT 1",
                (prospect_id,),
            ).fetchone()
    return _map_run(row) if row else None


def update_run(run_id: str, patch: dict[str, Any]) -> None:
    sets: list[str] = []
    values: list[Any] = []
    mapping = {
        "status": ("status", "%s", lambda v: v),
        "outcome": ("outcome", "%s", lambda v: v),
        "confidence": ("confidence", "%s", lambda v: v),
        "provider": ("provider", "%s", lambda v: v),
        "model": ("model", "%s", lambda v: v),
        "sources": ("sources_json", "%s::jsonb", json.dumps),
        "conflicts": ("conflicts_json", "%s::jsonb", json.dumps),
        "reviewStatus": ("review_status", "%s", lambda v: v),
        "error": ("error_json", "%s::jsonb", lambda v: json.dumps(v) if v is not None else None),
    }
    for key, (col, placeholder, transform) in mapping.items():
        if key in patch:
            sets.append(f"{col} = {placeholder}")
            values.append(transform(patch[key]))
    if patch.get("finished"):
        sets.append("finished_at = %s")
        values.append(now_iso())
    if not sets:
        return
    values.append(run_id)
    with get_pool().connection() as conn:
        conn.execute(f"UPDATE runs SET {', '.join(sets)} WHERE id = %s", values)
        conn.commit()


def start_stage(run_id: str, stage: str) -> None:
    with get_pool().connection() as conn:
        conn.execute(
            "UPDATE stages SET status = 'running', started_at = %s WHERE run_id = %s AND stage = %s",
            (now_iso(), run_id, stage),
        )
        conn.commit()


def finish_stage(run_id: str, stage: str, status: str, summary: str, details: Optional[dict[str, Any]] = None) -> None:
    with get_pool().connection() as conn:
        row = conn.execute(
            "SELECT started_at FROM stages WHERE run_id = %s AND stage = %s",
            (run_id, stage),
        ).fetchone()
        finished = now_iso()
        duration_ms = None
        if row and row["started_at"]:
            try:
                started_val = row["started_at"]
                t0 = (
                    started_val
                    if isinstance(started_val, datetime)
                    else datetime.fromisoformat(str(started_val).replace("Z", "+00:00"))
                )
                if t0.tzinfo is None:
                    t0 = t0.replace(tzinfo=timezone.utc)
                t1 = datetime.fromisoformat(finished.replace("Z", "+00:00"))
                duration_ms = max(0, int((t1 - t0).total_seconds() * 1000))
            except Exception:
                duration_ms = None
        conn.execute(
            "UPDATE stages SET status = %s, summary = %s, details_json = %s::jsonb, finished_at = %s, duration_ms = %s WHERE run_id = %s AND stage = %s",
            (status, summary, json.dumps(details or {}), finished, duration_ms, run_id, stage),
        )
        conn.commit()


def skip_stage(run_id: str, stage: str, summary: str) -> None:
    with get_pool().connection() as conn:
        conn.execute(
            "UPDATE stages SET status = 'skipped', summary = %s WHERE run_id = %s AND stage = %s",
            (summary, run_id, stage),
        )
        conn.commit()


def clear_findings(run_id: str) -> None:
    with get_pool().connection() as conn:
        conn.execute("DELETE FROM findings WHERE run_id = %s", (run_id,))
        conn.commit()


def add_finding(run_id: str, seq: int, f: dict[str, Any], targeted_run_id: Optional[str] = None) -> str:
    fid = new_id("fnd_")
    with get_pool().connection() as conn:
        conn.execute(
            """INSERT INTO findings (id, run_id, seq, title, detail, source_url, source_title, published_at, strength, sensitivity, claim, verified, targeted_run_id)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (
                fid,
                run_id,
                seq,
                f["title"],
                f["detail"],
                f["sourceUrl"],
                f["sourceTitle"],
                f.get("publishedAt"),
                f["strength"],
                f["sensitivity"],
                f["claim"],
                1 if f.get("verified") else 0,
                targeted_run_id,
            ),
        )
        conn.commit()
    return fid


def select_finding(run_id: str, seq: int) -> None:
    with get_pool().connection() as conn:
        conn.execute(
            "UPDATE findings SET selected = CASE WHEN seq = %s THEN 1 ELSE 0 END WHERE run_id = %s",
            (seq, run_id),
        )
        conn.commit()


def get_findings(run_id: str) -> list[dict[str, Any]]:
    with get_pool().connection() as conn:
        with conn.transaction():
            rows = conn.execute("SELECT * FROM findings WHERE run_id = %s ORDER BY seq ASC", (run_id,)).fetchall()
    return [_map_finding(r) for r in rows]


def create_draft(run_id: str, subject: str, body: str, hook: str, unsupported: list[str]) -> str:
    did = new_id("drf_")
    ts = now_iso()
    with get_pool().connection() as conn:
        conn.execute("DELETE FROM drafts WHERE run_id = %s", (run_id,))
        conn.execute(
            "INSERT INTO drafts (id, run_id, subject, body, hook, unsupported_json, created_at, updated_at) VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s, %s)",
            (did, run_id, subject, body, hook, json.dumps(unsupported), ts, ts),
        )
        conn.commit()
    return did


def get_draft(run_id: str) -> Optional[dict[str, Any]]:
    with get_pool().connection() as conn:
        with conn.transaction():
            row = conn.execute("SELECT * FROM drafts WHERE run_id = %s", (run_id,)).fetchone()
    return _map_draft(row) if row else None


def get_draft_by_id(draft_id: str) -> Optional[dict[str, Any]]:
    with get_pool().connection() as conn:
        with conn.transaction():
            row = conn.execute("SELECT * FROM drafts WHERE id = %s", (draft_id,)).fetchone()
    return _map_draft(row) if row else None


def update_draft(draft_id: str, patch: dict[str, Any]) -> Optional[dict[str, Any]]:
    sets: list[str] = []
    values: list[Any] = []
    for key in ("subject", "body", "status"):
        if key in patch and patch[key] is not None:
            sets.append(f"{key} = %s")
            values.append(patch[key])
    if sets:
        sets.append("updated_at = %s")
        values.append(now_iso())
        values.append(draft_id)
        with get_pool().connection() as conn:
            conn.execute(f"UPDATE drafts SET {', '.join(sets)} WHERE id = %s", values)
            conn.commit()
    return get_draft_by_id(draft_id)


def get_run_detail(run_id: str) -> Optional[dict[str, Any]]:
    run = get_run(run_id)
    if not run:
        return None
    with get_pool().connection() as conn:
        with conn.transaction():
            stage_rows = conn.execute("SELECT * FROM stages WHERE run_id = %s ORDER BY seq ASC", (run_id,)).fetchall()
    stages = [_map_stage(r) for r in stage_rows]
    return {"run": run, "stages": stages, "findings": get_findings(run_id), "draft": get_draft(run_id)}


def get_prospect_detail(prospect_id: str) -> Optional[dict[str, Any]]:
    prospect = get_prospect(prospect_id)
    if not prospect:
        return None
    with get_pool().connection() as conn:
        with conn.transaction():
            row = conn.execute("SELECT COUNT(*) AS c FROM runs WHERE prospect_id = %s", (prospect_id,)).fetchone()
    runs_count = int(row["c"]) if row else 0
    latest = get_latest_run(prospect_id)
    detail = get_run_detail(latest["id"]) if latest else {"run": None, "stages": [], "findings": [], "draft": None}
    targeted_runs = list_targeted_runs(prospect_id)
    return {
        "prospect": prospect,
        "runsCount": runs_count,
        "fullRunsUsed": runs_count,
        "targetedRunsUsed": len(targeted_runs),
        "targetedRuns": targeted_runs,
        **(detail or {"run": None, "stages": [], "findings": [], "draft": None}),
    }


def list_prospect_summaries() -> list[dict[str, Any]]:
    with get_pool().connection() as conn:
        with conn.transaction():
            rows = conn.execute("SELECT * FROM prospects ORDER BY created_at DESC").fetchall()
    summaries = []
    for row in rows:
        p = _map_prospect(row)
        run = get_latest_run(p["id"])
        with get_pool().connection() as conn:
            with conn.transaction():
                cnt_row = conn.execute("SELECT COUNT(*) AS c FROM runs WHERE prospect_id = %s", (p["id"],)).fetchone()
                runs_count = int(cnt_row["c"]) if cnt_row else 0
                hook = None
                if run:
                    hrow = conn.execute(
                        "SELECT title FROM findings WHERE run_id = %s AND selected = 1 LIMIT 1",
                        (run["id"],),
                    ).fetchone()
                    hook = hrow["title"] if hrow else None
        summaries.append({
            "prospect": p,
            "run": run,
            "runsCount": runs_count,
            "fullRunsUsed": runs_count,
            "hook": hook,
        })
    return summaries


def list_recent_runs(limit: int = 20) -> list[dict[str, Any]]:
    with get_pool().connection() as conn:
        with conn.transaction():
            rows = conn.execute(
                """SELECT r.*, p.name AS prospect_name, p.company AS prospect_company
                   FROM runs r JOIN prospects p ON p.id = r.prospect_id
                   ORDER BY r.started_at DESC LIMIT %s""",
                (limit,),
            ).fetchall()
    return [
        {
            "run": _map_run(r),
            "prospect": {
                "id": r["prospect_id"],
                "name": r["prospect_name"],
                "company": r["prospect_company"],
            },
        }
        for r in rows
    ]


def stats() -> dict[str, Any]:
    summaries = list_prospect_summaries()
    ready = sum(1 for s in summaries if s["run"] and s["run"]["outcome"] == "ready_for_review" and s["run"]["reviewStatus"] == "pending")
    approved = sum(1 for s in summaries if s["run"] and s["run"]["reviewStatus"] == "approved")
    needs_info = sum(1 for s in summaries if s["run"] and s["run"]["outcome"] == "needs_info")
    rejected = sum(1 for s in summaries if s["run"] and s["run"]["reviewStatus"] == "rejected")
    failed = sum(1 for s in summaries if s["run"] and s["run"]["status"] == "failed")
    running = sum(1 for s in summaries if s["run"] and s["run"]["status"] in ("queued", "running"))
    confs = [s["run"]["confidence"] for s in summaries if s["run"] and s["run"]["confidence"] > 0]
    avg_conf = sum(confs) / len(confs) if confs else 0
    return {"total": len(summaries), "ready": ready, "approved": approved, "needsInfo": needs_info, "rejected": rejected, "failed": failed, "running": running, "avgConfidence": avg_conf}


def recover_interrupted_runs() -> int:
    with get_pool().connection() as conn:
        with conn.transaction():
            rows = conn.execute("SELECT id FROM runs WHERE status IN ('queued', 'running')").fetchall()
    for r in rows:
        update_run(
            r["id"],
            {
                "status": "failed",
                "outcome": "failed",
                "finished": True,
                "error": {"code": "interrupted", "message": "Server restarted while this run was in flight"},
            },
        )
    return len(rows)


def seed_from_csv() -> list[str]:
    """Seed prospects from data/prospects.csv when the prospects table is empty."""
    with get_pool().connection() as conn:
        with conn.transaction():
            row = conn.execute("SELECT COUNT(*) AS c FROM prospects").fetchone()
    count = int(row["c"]) if row else 0
    if count > 0:
        return []
    csv_file = prospects_csv_path()
    if not csv_file.exists():
        return []
    ids: list[str] = []
    with csv_file.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            name = (row.get("name") or "").strip()
            company = (row.get("company") or "").strip()
            if not name or not company:
                continue
            ids.append(
                create_prospect({
                    "name": name,
                    "company": company,
                    "domain": (row.get("domain") or "").strip() or None,
                    "role": (row.get("role") or "").strip() or None,
                    "linkedinUrl": (row.get("linkedin_url") or "").strip() or None,
                    "notes": (row.get("notes") or "").strip() or None,
                })
            )
    return ids
