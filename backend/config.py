import os
from pathlib import Path


def load_env(path: str = ".env") -> None:
    """Minimal .env loader; real environment variables take precedence."""
    env_file = Path(path)
    if not env_file.exists():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if (value.startswith('"') and value.endswith('"')) or (value.startswith("'") and value.endswith("'")):
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value


load_env()


def gemini_key() -> str:
    return (
        os.environ.get("GEMINI_API_KEY")
        or os.environ.get("GOOGLE_API_KEY")
        or os.environ.get("GOOGLE_GENAI_API_KEY")
        or ""
    ).strip()


def gemini_model() -> str:
    return os.environ.get("GEMINI_MODEL", "").strip() or "gemini-3.5-flash-lite"


def is_live() -> bool:
    return len(gemini_key()) > 0


def db_path() -> Path:
    return Path(os.environ.get("DATABASE_PATH", "data/groundwork.db")).resolve()


def prospects_csv_path() -> Path:
    return Path(os.environ.get("PROSPECTS_CSV_PATH", "data/prospects.csv")).resolve()


def simulated_fixtures_path() -> Path:
    return Path(os.environ.get("SIMULATED_FIXTURES_PATH", "data/simulated_fixtures.json")).resolve()


def port() -> int:
    return int(os.environ.get("PORT", "8788"))


def seed_autorun() -> bool:
    return os.environ.get("SEED_AUTORUN", "true").lower() != "false"


def cors_allowed_origins() -> list[str]:
    raw = os.environ.get("CORS_ALLOWED_ORIGINS", "").strip()
    if not raw:
        return ["http://localhost:5174", "http://127.0.0.1:5174"]
    return [origin.strip() for origin in raw.split(",") if origin.strip()]
