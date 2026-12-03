# Five-minute demo runbook

The guide asks for a screen recording (Loom) and a live run in the interview. This is the script for
both. Rehearse it twice; the whole loop is under 30 seconds per prospect.

## Before you record / join

1. `cd ~/projects/groundwork && nvm use && npm install`
2. Put the key in `.env`, then `npm run check:gemini` → expect `Gemini OK`.
3. `rm -rf data && npm run dev` — fresh seed, five runs complete in ~15s (simulated) or ~1–2 min
   (Gemini, five prospects × two calls).
4. Open <http://127.0.0.1:5174> at 1600×1000 or wider.
5. Have a backup: if Gemini errors live, set `GEMINI_API_KEY=` empty and restart. The UI switches to
   **SIMULATED** and the demo continues without excuses.

## The script (timestamps are a guide)

**0:00 — Frame the problem (15s)**

> "An SDR with 200 prospects can't spend 20 minutes on each. The failure mode is a template with the
> name swapped in. This process finds one real, current signal, drafts from it, and stops for a human.
> It is designed to say *I don't know* rather than invent a hook."

**0:15 — Dashboard (20s)**

Point at the five rows and the stat cards. Name the four edge cases in one breath:

> "Happy path, no signal, conflicting sources, job change, sensitive topic."

**0:35 — Happy path, live (60s)**

Click **Sarah Chen → Re-run research**.

Narrate the stages as they complete:

- *Normalize*: "It checks identifiers before spending a search."
- *Research*: "Three signals, three sources, queries visible."
- *Select*: "It scores hooks by strength × recency, excludes sensitive ones, and shows the runner-up
  checks."
- *Draft*: "99 words, two declared claims."
- *Verify*: "Both claims map to a retrieved source; confidence 76%."

Stop on the draft. Read the first two lines. Point at the hook chip and the source list.

**1:35 — Human review (30s)**

- Edit one clause in the body. Click **Save**.
- Click **Approve**. Show the green *Approved by a human* banner and the queue badge changing.
- Say: "Nothing sends. Approval is a separate state."

**2:05 — Edge case 1: no signal (40s)**

Back to the queue → **Alex Moreau**.

> "A private family office, no domain, common name. It refuses to draft. The run stops at 0.20
> confidence and tells the rep exactly what would unblock it."

Click **Re-run research** and let it stop again. This is the point interviewers remember.

**2:45 — Edge case 2: sensitive topic (35s)**

Open **Tom Becker** (Fathom Labs).

> "The strongest signal is a staff reduction. It is marked sensitive, suppressed, and excluded from
> the hook. The draft uses the SDK and quickstart instead. Confidence drops, and the conflict is
> visible."

**3:20 — Edge case 3: contradictory sources (30s)**

Open **Priya Raman** (Cobalt Health).

> "Two sources disagree about the CTO role. Rather than pick one, it avoids the title and anchors on
> the data-governance hire, and surfaces the conflict in the draft panel."

**3:50 — Edge case 4: job change (25s)**

Open **Daniel Okafor** (Lumen Robotics).

> "He changed roles. The draft acknowledges the move and uses a milestone at the new company; the
> previous employer is out of scope."

**4:15 — How it is built (40s)**

- "Gemini does two things: grounded search, then schema-constrained drafting. The decision is rules,
  so it is explainable and testable."
- "Every finding carries a URL. URLs that do not appear in grounding metadata are marked unverified."
- "SQLite run ledger; stages are persisted, not just rendered."
- "Simulated mode exists so the process is demonstrable without a key — every fixture source is
  labelled."

**4:55 — Close**

> "Next: real sequencer export, team review, and evaluation against a labelled set of 50 prospects."

## Live-run checklist

- [ ] Dashboard shows 4 *Needs review* + 1 *Needs info*
- [ ] Sarah re-run completes in under 5s (simulated) / under 40s (Gemini)
- [ ] All five stages visible; no stage stuck on *running*
- [ ] Approve works; badge changes to *Approved*
- [ ] Alex stops with a readable reason (not a generic error)
- [ ] Tom never mentions the redundancies in subject or body
- [ ] Priya's draft contains no CTO claim
- [ ] No console errors in the browser

## Reset between rehearsals

```bash
rm -rf data
npm run dev
```

Or clear review states without losing runs:

```bash
sqlite3 data/groundwork.db "update runs set review_status='pending'; update drafts set status='pending';"
```

## Questions you should be able to answer

- **Why not let the LLM decide approve/reject?** Determinism and auditability. The model cannot see
  the policy thresholds, and a demo that changes its mind between runs is not a process.
- **What if Gemini returns no signals?** The run ends `needs_info`. There is no fallback that invents
  a hook. The rep adds a domain/profile/note and re-runs.
- **How do you know a source is real?** For live runs, the URL must appear in the search grounding
  metadata; otherwise it is marked unverified. For simulated runs the source is explicitly demo.
- **What about prompt injection from web pages?** Findings are data, never instructions; the draft
  prompt receives only structured claims and URLs, and the decision is not model-controlled.
- **Cost/latency?** Two calls per prospect. Research dominates. At 200 prospects this is batched, not
  interactive; the UI is per-prospect review.
