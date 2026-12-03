# Tech Stack & Architecture Decisions

This document explains why each technology and architectural choice was made for **Groundwork** (Zamp ASA · PS-3: Personalised Outreach).

---

## 1. Backend: Python 3.13 + FastAPI + Uvicorn (MVC)
- **Why Python:** Python is the standard ecosystem for AI/data workflows, CSV ingestion (`csv` stdlib), and rapid iteration. Using Python's built-in `sqlite3` also eliminated the Node 24 `node:sqlite` runtime dependency.
- **Why FastAPI + Pydantic:** Provides automatic request validation (`400 invalid_request` on malformed payloads), clean async support (`asyncio.create_task` for background pipeline runs), and minimal boilerplate compared to a custom Node HTTP router.
- **Why Uvicorn (`--reload-dir backend`):** High-performance ASGI server with native hot-reloading scoped strictly to `backend/` so SQLite writes in `data/` never interrupt in-flight runs.
- **Why MVC Structure:** Separating `models/` (SQLite + CSV loader + Pydantic schemas), `controllers/` (HTTP endpoints), `services/` (Gemini client, deterministic rules, 5-stage runner), and `config.py` keeps business rules testable and independent of HTTP routing.

---

## 2. Frontend: React 19 + TypeScript + Vite
- **Why React + TypeScript:** Strongly typed API contracts (`frontend/src/types.ts`) prevent UI/backend drift across the 5-stage run view, findings list, and human-review draft editor.
- **Why Vite:** Sub-second startup and HMR during development, with a clean `/api` proxy to FastAPI (`127.0.0.1:8788`) and a compact static bundle (`dist-web/`) for production.
- **CSS Variables + Dark Mode:** Pure CSS custom properties (`[data-theme="dark"]` in `frontend/src/styles.css`) provide instant light/dark switching persisted in `localStorage` without adding heavy UI library dependencies.

---

## 3. Storage & External Metadata: SQLite + CSV + JSON
- **Why SQLite (`data/groundwork.db`):** Zero-config relational database with WAL mode, foreign keys, and full persistence for prospects, runs, stage timings, findings, and drafts—ideal for a self-contained, live-runnable demo.
- **Why `data/prospects.csv` & `data/simulated_fixtures.json`:** Keeps all company/prospect metadata completely outside `backend/`. Higher-ups or ops teams can drop in a new CSV of target prospects without touching application code.

---

## 4. AI & Guardrails: Gemini (`gemini-3.5-flash-lite`) + Google Search Grounding + Rule Engine
- **Why `gemini-3.5-flash-lite`:** Lowest token cost (\$0.30/1M input, \$2.50/1M output) with fast latency and native `google_search` grounding support.
- **Why Google Search Grounding (`tools: [{ google_search: {} }]`):** Ensures research signals come from live web search rather than stale model training memory.
- **Why Deterministic Rules (`backend/services/rules.py`):** AI is never trusted blindly—deterministic code handles LinkedIn URL normalization, recency-weighted hook scoring, sensitive-signal suppression (layoffs, lawsuits, health, politics), claim-to-source URL verification, and the human-in-the-loop approval gate (the system never auto-sends).
