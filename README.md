# Groundwork — PS-3: prospect → signal → outreach draft

An answer to the Zamp AI Solutions Associate case study, **PS-3 (GTM / personalised outreach)**.

> 🌐 **Live Demo:** <https://grounwork.netlify.app/>

A rep names a prospect. The process researches public signals, picks **one** hook that is specific and defensible, drafts a short email grounded in that hook, and stops for human review. It never sends automatically.

![Dashboard](docs/dashboard.png)

## Tech stack

| Layer | Technology |
|---|---|
| **Backend** | Python, FastAPI, Uvicorn, Pydantic v2, HTTPX |
| **Orchestration** | LangGraph (`StateGraph` with conditional routing) |
| **Database** | PostgreSQL (`psycopg` v3 + `psycopg-pool`) |
| **AI** | Google Gemini API with Google Search grounding |
| **Frontend** | React 19, TypeScript, Vite |
| **Deployment** | Netlify (frontend + `/api/*` proxy) and Render (FastAPI backend) |

## Case-study requirements → how they are met

| Requirement | Implementation |
|---|---|
| Working process, real inputs → real output | Live 5-stage LangGraph pipeline; prospects are created via the UI form or REST API |
| Live run view showing each stage | Stage list updates as the run executes (600 ms polling) |
| Dashboard: history, status, outputs | Queue table, stat cards, recent runs, and per-prospect detail view |
| Deliberate edge cases | 4 seeded scenarios with distinct handling (see below) |
| Human in the loop | Draft editing + Approve / Reject / Reopen review; nothing sends automatically |
| Grounded in something real | Gemini + Google Search grounding; every claim maps to a source URL |
| Runs live locally & deployed | `npm run dev` locally, Render + Netlify configs for deployment |

## Quick start

### Prerequisites

- **Python 3.11+**
- **Node.js 22+** (for Vite frontend & dev scripts)
- **PostgreSQL** database (`DATABASE_URL`)

### Setup

```bash
cd groundwork
pip install -r requirements.txt
npm install
```

Create or update `.env` with your database URL (and optional Gemini key):

```dotenv
DATABASE_URL=postgresql://user:password@host:5432/dbname
GEMINI_API_KEY=
GEMINI_MODEL=gemini-3.5-flash-lite
SEED_AUTORUN=true
CORS_ALLOWED_ORIGINS=http://localhost:5174,http://127.0.0.1:5174
```

Apply the PostgreSQL schema in `backend/migrations/0001_init.sql`, then run:

```bash
npm run dev          # FastAPI API :8788, Vite UI :5174
```

Open <http://127.0.0.1:5174>. Seeded prospects from `data/prospects.csv` are loaded on startup (and automatically run when `SEED_AUTORUN=true`).

### Useful scripts

```bash
npm run dev:api      # Uvicorn FastAPI server on :8788
npm run dev:web      # Vite dev server on :5174
npm run build        # Type-check + build frontend into dist-web/
npm start            # Serve FastAPI (and dist-web/ if built) on $PORT (default 8788)
npm run typecheck    # TypeScript check without emit
npm run seed         # Seed prospects from CSV (idempotent)
npm run check:gemini # Verify Gemini API key & model connectivity
```

## Gemini & simulated mode

Real environment variables take precedence over `.env`. The backend accepts `GEMINI_API_KEY`, `GOOGLE_API_KEY`, or `GOOGLE_GENAI_API_KEY`.

- **Without a key:** runs in clearly labelled **simulated mode** using `data/simulated_fixtures.json`. Pipeline flow, edge cases, review controls, and provenance checks behave identically; simulated URLs use `*.invalid`.
- **With a key:** each full run makes two Gemini calls:
  1. **Research** — Google Search grounding; returns candidate signals, conflicts, and sources. Each finding URL is checked against grounding metadata.
  2. **Draft** — schema-constrained JSON (`subject`, `body`, `claims[]`), no tools, using only the selected hook and retrieved findings.

Decisions to halt (`needs_info`), suppress sensitive signals, or flag unsupported claims are **deterministic Python rules** in `backend/services/rules.py`, not model-decided.

## 5-stage LangGraph pipeline

Defined in `backend/services/graph.py`:

| # | Node | Type | What it does |
|---|---|---|---|
| 1 | `normalize` | Pure Python | Validates required fields, repairs LinkedIn URLs, builds deterministic queries |
| 2 | `research` | LLM / Simulated | Retrieves public signals, conflicts, sensitivity flags, and source URLs |
| 3 | `select` | Pure Python | Scores candidates with recency weighting, suppresses sensitive signals, halts early if no hook |
| 4 | `draft` | LLM / Simulated | Generates short outreach copy and claim-to-source mappings |
| 5 | `verify` | Pure Python | Audits claims against retrieved URLs, calculates confidence, gates on human approval |

Conditional edges short-circuit to `END` on validation/research failure, or after `select` when no usable hook exists (`outcome: needs_info`, skipping the draft LLM call).

![Detail](docs/detail-sarah.png)

## Edge cases

| # | Scenario | Seed | Expected behaviour |
|---|---|---|---|
| 1 | **No usable signal** | Alex Moreau, Halden Family Office | Stops at `needs_info`; skips draft; suggests missing inputs |
| 2 | **Contradictory sources** | Priya Raman, Cobalt Health | Detects the CTO conflict, avoids leadership claims, anchors on the governance hire |
| 3 | **Recent job change** | Daniel Okafor, Lumen Robotics | Uses the new role + milestone; avoids referencing the previous employer |
| 4 | **Sensitive topic** | Tom Becker, Fathom Labs | Suppresses sensitive signals (e.g., layoffs/down round), uses a safe angle, lowers confidence |

Happy path: **Sarah Chen, Northwind Analytics** — Series B + enterprise hiring → draft ready for review.

![Needs info](docs/detail-needs-info.png)

## Human review

![Approved](docs/detail-approved.png)

- Edit subject/body and **Save**.
- **Approve** or **Reject** (locks in review status).
- **Reopen review** returns an approved draft to pending.
- Claim mappings, source list, and unsupported claim flags remain visible.
- Confidence is computed deterministically from hook strength, recency, source count, conflicts, suppression, and unsupported claims.

## API

All routes are prefixed with `/api`:

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/health` | Runtime info, mode (`gemini` / `simulated`), and active model |
| `GET` | `/api/stats` | Workspace aggregate statistics |
| `GET` | `/api/prospects` | Prospect queue and stats |
| `POST` | `/api/prospects` | Create prospect and start a full research run |
| `GET` | `/api/prospects/{prospect_id}` | Prospect detail with latest run, stages, findings, and draft |
| `POST` | `/api/prospects/{prospect_id}/run` | Trigger a full re-run (limit: 3 full runs per prospect) |
| `POST` | `/api/prospects/{prospect_id}/targeted-research` | Run targeted follow-up research after full runs are exhausted (limit: 3 per prospect) |
| `GET` | `/api/runs` | Recent runs (`?limit=1..200`) |
| `GET` | `/api/runs/{run_id}` | Full run detail |
| `POST` | `/api/runs/{run_id}/review` | Approve or reject a run/draft |
| `PATCH` | `/api/drafts/{draft_id}` | Edit draft copy or update review status |

## Data model

PostgreSQL schema (`backend/migrations/0001_init.sql`):

- `prospects`
- `runs` (links to `prospects`)
- `stages` (links to `runs`)
- `findings` (links to `runs`, optional `targeted_run_id`)
- `drafts` (unique 1:1 with `runs`)
- `targeted_runs` (links to `prospects`)

## Project structure

```text
backend/
  main.py                  FastAPI app, lifespan seeding, CORS, SPA static serving
  config.py                .env loader & runtime configuration
  seed_cli.py              CLI entrypoint for idempotent CSV seeding
  controllers/
    api_controller.py      REST API routes (/api/*)
  models/
    database.py            PostgreSQL queries, run limits, advisory locks
    db_pool.py             psycopg ConnectionPool management
    schemas.py             Pydantic request/response schemas
  migrations/
    0001_init.sql          PostgreSQL schema definition
  services/
    graph.py               5-stage LangGraph StateGraph pipeline
    runner.py              Background runner & simulated fallback fixtures
    rules.py               Normalization, hook scoring, verification, confidence
    gemini.py              Gemini Search-grounded research & structured drafting
    targeted_research.py   Follow-up targeted research workflow
    rate_limit.py          Per-IP and global run rate limiting
  tests/                   Unit tests (rate limit, run limit, targeted research)
frontend/
  src/
    App.tsx                App shell, 600 ms polling, hash routing
    components/            Dashboard, Detail, DraftPanel, Findings, NewProspect, Stages, ErrorBoundary, ui
data/
  prospects.csv            Seeded demo prospects
  simulated_fixtures.json  Deterministic fallback research data
scripts/
  dev.mjs                  Runs FastAPI API and Vite UI together
  check_gemini.py          Connectivity check for Gemini API
render.yaml                Render web service config (Python backend)
netlify.toml               Netlify build + /api/* proxy redirect to RENDER_URL
```

## Deployment

- **Backend (Render):** Configured via `render.yaml` (`pip install -r requirements.txt`, `npm run start`). Set `DATABASE_URL`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `SEED_AUTORUN`, `RUN_RATE_LIMIT_PER_IP_PER_HOUR`, `RUN_RATE_LIMIT_GLOBAL_PER_DAY`, and `CORS_ALLOWED_ORIGINS`.
- **Frontend (Netlify):** Configured via `netlify.toml`. Builds to `dist-web/` and generates `dist-web/_redirects` proxying `/api/*` to `${RENDER_URL}/api/:splat`.
- **Per-prospect limits:** 3 full research runs and 3 targeted follow-up research runs per prospect.
