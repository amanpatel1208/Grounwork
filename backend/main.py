import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.config import cors_allowed_origins, gemini_model, is_live, seed_autorun
from backend.controllers.api_controller import router as api_router
from backend.models import database as db


async def _autorun_seeded(prospect_ids: list[str]) -> None:
    from backend.services.graph import execute_run_graph
    await asyncio.sleep(0.3)
    for pid in prospect_ids:
        if db.get_latest_run(pid):
            continue
        rid = db.reserve_full_run(pid)
        try:
            await execute_run_graph(rid)
        except Exception as exc:
            print(f"[seed] run failed {pid}: {exc}")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.recover_interrupted_runs()
    seeded = db.seed_from_csv()
    print(f"Groundwork API (Python)  http://127.0.0.1:8788")
    print(f"Gemini: live ({gemini_model()})" if is_live() else "Gemini: simulated mode (set GEMINI_API_KEY in .env)")
    if seeded:
        print(f"Seeded {len(seeded)} prospects from data/prospects.csv")
        if seed_autorun():
            asyncio.create_task(_autorun_seeded(seeded))
    yield


app = FastAPI(title="Groundwork API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_allowed_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_req: Request, exc: RequestValidationError):
    msg = "; ".join(err.get("msg", "Invalid value") for err in exc.errors())
    return JSONResponse(status_code=400, content={"error": {"code": "invalid_request", "message": msg}})


@app.exception_handler(Exception)
async def unhandled_exception_handler(_req: Request, exc: Exception):
    print(f"[api] unhandled: {exc}")
    return JSONResponse(status_code=500, content={"error": {"code": "internal_error", "message": "Unexpected server error"}})


app.include_router(api_router)

dist_dir = Path("dist-web")
if dist_dir.exists():
    assets_dir = dist_dir / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        target = dist_dir / full_path
        if full_path and target.is_file():
            return FileResponse(str(target))
        return FileResponse(str(dist_dir / "index.html"))
