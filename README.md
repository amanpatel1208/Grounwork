# Groundwork — PS-3: prospect → signal → outreach draft

An answer to the Zamp AI Solutions Associate case study, **PS-3 (GTM / personalised outreach)**.

A rep names a prospect. The process researches public signals, picks **one** hook that is specific and
defensible, drafts a short email grounded in that hook, and stops for human review. It never sends.

![Dashboard](docs/dashboard.png)

## The case-study requirements → how they are met

| Requirement (candidate guide) | Implementation |
|---|---|
| Working process, real inputs → real output | Live 5-stage pipeline; prospects are created through a form or API |
| Live run view showing each stage | Stage list updates as the run executes (polling, 600 ms) |
| Dashboard: history, status, outputs | Queue table + stat cards + recent runs + per-prospect detail |
| 2–4 deliberate edge cases | 4, each with different behaviour — see below |
| Human in the loop | Draft editing + Approve / Reject; nothing sends automatically |
| Grounded in something real | Gemini + Google Search grounding; every claim maps to a source URL |
| No slides, process must run live | `npm run dev`, seeded workspace, `DEMO.md` runbook |

## Quick start

Requires **Node 24+** (built-in `node:sqlite`).

```bash
cd ~/projects/groundwork
nvm use
npm install
npm run dev          # API :8788, UI :5174
```

Open <http://127.0.0.1:5174>. The five demo prospects are seeded and researched on first boot.

```bash
npm run build && npm start   # single process on :8788
npm run typecheck
npm run seed                 # idempotent
```

## Gemini

`.env` already exists (git-ignored):

```dotenv
GEMINI_API_KEY=
GEMINI_MODEL=gemini-2.5-flash
```

Paste your key, then:

```bash
npm run check:gemini
# Gemini OK · model=gemini-2.5-flash · reply="OK"
```

The server also accepts `GOOGLE_API_KEY` / `GOOGLE_GENAI_API_KEY`. Real environment variables win
over `.env`.

**Without a key** the app runs in clearly-labelled **simulated mode** using bundled fixtures. The
process, UI, edge cases, review flow, and provenance logic are identical — only retrieval is
replaced. Every simulated source is `*.invalid` and labelled *simulated* in the UI.

**With a key**, a run makes two Gemini calls:

1. **Research** — `google_search` grounding; returns candidate signals, conflicts, and sources.
   Each finding's URL is checked against the grounding metadata and marked `grounded` or `unverified`.
2. **Draft** — schema-constrained JSON (`subject`, `body`, `claims[]`), no tools, using only the
   selected hook and retrieved findings.

The final **decision to approve/pending/reject is rule-based**, not model-based. The model supplies
research and prose; policy supplies the outcome. That is deliberate: an interviewer can ask "why did
this stop?" and get a deterministic answer.

## Pipeline

| # | Stage | What it proves |
|---|---|---|
| 1 | Normalize prospect | Required fields, missing identifiers, query plan |
| 2 | Research public signals | Sources, conflicts, sensitive flags, grounding integrity |
| 3 | Select the hook | Ranked candidates, sensitive suppression, explicit *no hook* stop |
| 4 | Draft the message | Word count, claim-to-source declarations |
| 5 | Verify grounding | Claim coverage, unsupported sentences, confidence |

A run ends in **`ready_for_review`** or **`needs_info`**. A human then **approves** or **rejects**.

![Detail](docs/detail-sarah.png)

## The four edge cases

| # | Scenario | Seed | Expected behaviour |
|---|---|---|---|
| 1 | **No usable signal** | Alex Moreau, Halden Family Office | Stops at `needs_info`; explains why; no draft invented; suggests domain/profile/note |
| 2 | **Contradictory sources** | Priya Raman, Cobalt Health | Detects the CTO conflict, avoids leadership claims, anchors on the governance hire, surfaces the conflict |
| 3 | **Recent job change** | Daniel Okafor, Lumen Robotics | Uses the new role + new-company milestone; does not reference the previous employer |
| 4 | **Sensitive topic** | Tom Becker, Fathom Labs | Suppresses the redundancies signal, never congratulates a down round, uses the SDK/activation angle, lowers confidence |

Happy path: **Sarah Chen, Northwind Analytics** — Series B + enterprise hiring → approved-able draft.

![Needs info](docs/detail-needs-info.png)

## Human review

![Approved](docs/detail-approved.png)

- Edit subject/body and **Save**.
- **Approve** (locks in the current edits) or **Reject**.
- `Reopen review` returns an approved draft to pending.
- Claim mappings and source list are always visible; unsupported claims are flagged.
- Confidence is a heuristic over hook strength, recency, source count, conflicts, suppression and
  unsupported claims — described in `server/rules.ts`, not hidden in a prompt.

## API

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/health` | mode (`gemini`/`simulated`), model |
| `GET` | `/api/prospects` | queue + stats |
| `POST` | `/api/prospects` | create + start a run |
| `GET` | `/api/prospects/:id` | prospect + latest run, stages, findings, draft |
| `POST` | `/api/prospects/:id/run` | re-run |
| `GET` | `/api/runs` | recent runs |
| `GET` | `/api/runs/:id` | run detail |
| `PATCH` | `/api/drafts/:id` | edit or set review status |
| `POST` | `/api/runs/:id/review` | approve/reject |

## Data model

```
prospects → runs → stages
                 → findings (source_url, strength, sensitivity, selected, verified)
                 → drafts   (subject, body, hook, status, unsupported[])
```

SQLite at `data/groundwork.db`. Delete `data/` to reset.

## Layout

```
server/
  index.ts      routes + seed autorun
  run.ts        stage engine
  rules.ts      normalization, hook scoring, verification, confidence
  gemini.ts     grounded research + schema-constrained draft
  fixtures.ts   simulated research + 5 demo prospects
  store.ts      schema + queries
web/src/
  App.tsx       shell, polling, hash deep links
  components/   Dashboard, Detail, Stages, Findings, DraftPanel, NewProspect
```

## Deliberate limits

- No auth / multi-tenancy; local-only server.
- One human reviewer, no teams or audit export.
- The model cannot open arbitrary pages itself; it relies on Google Search grounding.
- No sequencer integration — approved drafts are copied, not sent.
- Demo data is fictional; `*.invalid` and `simulated.invalid` are never real claims.

See `DEMO.md` for the five-minute walkthrough and the pre-demo checklist.
