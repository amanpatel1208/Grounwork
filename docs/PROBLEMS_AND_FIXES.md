# Problems Encountered & How They Were Fixed

This document logs every issue hit while building and testing **Groundwork** (Zamp ASA · PS-3) and the exact fix applied.

---

## 1. Deprecated Default Gemini Model (`404`)
- **Symptom:** `gemini-2.5-flash` and `gemini-2.5-flash-lite` returned `404` (*"This model is no longer available to new users"*).
- **Fix:** Switched `GEMINI_MODEL` in `.env` and `backend/config.py` to `gemini-3.5-flash-lite` (active on the account and lowest token cost).

---

## 2. `429` Quota Exceeded on Google Search Grounding
- **Symptom:** Standard `generateContent` pings succeeded, but `gemini_research` failed with `429: You exceeded your current quota, please check your plan and billing details`.
- **Root Cause:**
  1. **Consumer vs. API billing:** A consumer Google AI Pro subscription (e.g., Jio bundle) does not include Gemini Developer API billing; API keys sit on the Google AI Studio free tier.
  2. **Grounding quota:** On the free tier, `tools: [{ google_search: {} }]` has zero/exhausted quota even when basic text generation works.
- **Fix:**
  - Linked a Google Cloud billing account to the Google AI Studio project (which includes 5,000 free search queries/month on Gemini 3+ models).
  - Kept `gemini-3.5-flash-lite` to minimize token costs.
  - Added a 1-time 2-second retry in `backend/services/gemini.py` for transient `429` / `503` responses.

---

## 3. Prospects Returning `needs_info` Even With a LinkedIn URL
- **Symptom:** Real prospects with a LinkedIn URL (and demo prospects) ended with `0` findings and `needs_info`.
- **Root Causes:**
  1. **Gated LinkedIn profiles:** LinkedIn blocks crawlers/login walls, so Google Search grounding only sees sparse public snippets, not full profile pages.
  2. **Unnormalized URLs & unused handles:** Typos/missing schemes (e.g., `inkedin.com/in/akshat6003`) weren't normalized, and the `/in/<handle>` slug wasn't added to search queries.
  3. **Overly strict person-only prompt:** For non-executives without press articles, Gemini found company signals but returned `findings: []` because no news article named the individual.
  4. **Fictional demo companies:** Demo companies like `Northwind Analytics` or `Lumen Robotics` do not exist on the open web, so live Google Search returned nothing.
  5. **Grounding redirect URLs:** `groundingChunks` return `vertexaisearch.cloud.google.com/grounding-api-redirect/...` URLs rather than the raw `source_url` cited in JSON.
- **Fix:**
  - Added `normalize_linkedin_url()` in `backend/services/rules.py` and added `site:linkedin.com/in/<handle>` + `site:<domain>` queries.
  - Updated `gemini_research` in `backend/services/gemini.py` to fall back to verifiable **company-level signals** when person-specific open-web press isn't available, while noting if the person's role wasn't independently corroborated.
  - Updated `_matches_grounded()` to also match hostnames against `groundingChunks` titles.
  - Replaced fictional prospects with real-world prospects in `data/prospects.csv` (verified end-to-end with Guillermo Rauch / Vercel).

---

## 4. Hardcoded Company Metadata in Backend
- **Symptom:** Fictional company fixtures and seed prospects were hardcoded inside backend source files.
- **Fix:** Moved all prospect seed data to `data/prospects.csv` and simulated fallback templates to `data/simulated_fixtures.json`. The `backend/` directory holds zero company-specific data.

---

## 5. `uvicorn --reload` Restarting Mid-Run
- **Symptom:** `uvicorn --reload` watched the entire project root (`/Users/amanpatel/projects/groundwork`), including `data/groundwork.db-wal`. Whenever SQLite wrote stage progress during a run, Uvicorn reloaded and marked the run `"interrupted"`.
- **Fix:** Added `--reload-dir backend` in `scripts/dev.mjs` and `package.json` so Uvicorn only watches `backend/`.

---

## 6. Node Version Mismatch (`node:sqlite`)
- **Symptom:** The original TypeScript backend used `node:sqlite`, which required Node >= 24 while the default shell `PATH` resolved to Node 22.19.
- **Fix:** Migrated the backend to **Python 3.13 + FastAPI** (using Python's built-in `sqlite3`), keeping Node/Vite strictly for the frontend.
