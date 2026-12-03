import { useEffect, useState } from "react";
import { api, ApiError } from "../api.ts";
import type { ProspectDetail } from "../types.ts";
import {
  confidenceTone,
  derivedStatus,
  duration,
  initials,
  timeAgo
} from "../lib/format.ts";
import { Chip, Modal, Spinner, StatusDot } from "./ui.tsx";
import { Stages } from "./Stages.tsx";
import { Findings } from "./Findings.tsx";
import { DraftPanel } from "./DraftPanel.tsx";

function NeedsInfo({
  detail,
  onRun,
  busy
}: {
  detail: ProspectDetail;
  onRun: () => void;
  busy: boolean;
}) {
  const selectStage = detail.stages.find((stage) => stage.stage === "select");
  const researchStage = detail.stages.find((stage) => stage.stage === "research");

  return (
    <section className="panel draft-panel editor-card">
      <header className="panel-head">
        <div>
          <h2>Outreach Draft</h2>
          <p className="muted small">Execution stopped before drafting</p>
        </div>
        <Chip tone="warn">Needs Info</Chip>
      </header>

      <div className="banner banner-warn">
        <strong>Deliberate Guardrail Halt</strong>
        <p>{selectStage?.summary ?? researchStage?.summary ?? "No usable public signals were confirmed. LangGraph safely stopped rather than fabricating claims."}</p>
      </div>

      <div className="field">
        <span className="field-label">How to resolve</span>
        <ul className="action-list">
          <li>Verify or add the prospect's company domain.</li>
          <li>Ensure their public LinkedIn profile URL is provided.</li>
          <li>Add a rep context note with recent news or initiatives.</li>
        </ul>
      </div>

      <button className="btn btn-primary" onClick={onRun} disabled={busy}>
        {busy ? <Spinner size={12} /> : null} Re-run research pipeline
      </button>
    </section>
  );
}

export function Detail({
  detail,
  onBack,
  onRun,
  onRefresh,
  notify,
  busy
}: {
  detail: ProspectDetail;
  onBack: () => void;
  onRun: () => void;
  onRefresh: () => Promise<void>;
  notify: (message: string, tone?: "good" | "bad") => void;
  busy: boolean;
}) {
  const { prospect, run, stages, findings, draft } = detail;
  const targetedRunsUsed = detail.targetedRunsUsed ?? 0;
  const targetedRuns = detail.targetedRuns ?? [];
  const targetedRunning = targetedRuns.some((tr) => tr.status === "queued" || tr.status === "running");
  const [instruction, setInstruction] = useState("");
  const [targetedOpen, setTargetedOpen] = useState(false);
  const [targetedBusy, setTargetedBusy] = useState(false);

  useEffect(() => {
    if (!targetedRunning) return;
    const timer = setInterval(() => {
      void onRefresh();
    }, 1500);
    return () => clearInterval(timer);
  }, [targetedRunning, onRefresh]);

  async function handleTargetedSubmit(event: React.FormEvent) {
    event.preventDefault();
    const trimmed = instruction.trim();
    if (!trimmed || targetedBusy || targetedRunsUsed >= 3) return;
    setTargetedBusy(true);
    try {
      await api.postTargetedResearch(prospect.id, trimmed);
      setInstruction("");
      setTargetedOpen(false);
      notify("Targeted research started");
      await onRefresh();
    } catch (error) {
      const msg =
        error instanceof ApiError || error instanceof Error
          ? error.message
          : "Unable to start targeted research.";
      notify(msg, "bad");
    } finally {
      setTargetedBusy(false);
    }
  }

  const derived = derivedStatus(run);
  const running = run?.status === "queued" || run?.status === "running";
  const durationMs =
    run?.finishedAt && run?.startedAt
      ? new Date(run.finishedAt).getTime() - new Date(run.startedAt).getTime()
      : null;

  return (
    <div className="detail-workspace">
      {/* Top Breadcrumb & Navigation */}
      <div className="detail-nav">
        <button className="back-link" onClick={onBack}>
          <span aria-hidden="true">←</span> Back to Prospect Queue
        </button>
        <span className="detail-nav-divider">/</span>
        <span className="detail-nav-current">{prospect.name}</span>
      </div>

      {/* Compact Executive Prospect Header */}
      <header className="prospect-hero panel">
        <div className="prospect-hero-left">
          <span className="avatar avatar-lg">{initials(prospect.name)}</span>
          <div className="prospect-hero-info">
            <div className="prospect-title-row">
              <h1 className="prospect-heading">{prospect.name}</h1>
              <span className={`status status-${derived.tone}`}>
                <StatusDot tone={derived.tone} />
                {derived.label}
              </span>
            </div>
            <div className="prospect-meta-row">
              <span className="prospect-role">{prospect.role ?? "Role unassigned"}</span>
              <span className="dot-sep">·</span>
              <span className="prospect-company">{prospect.company}</span>
              {prospect.domain ? (
                <>
                  <span className="dot-sep">·</span>
                  <a
                    className="prospect-domain-link"
                    href={`https://${prospect.domain.replace(/^https?:\/\//, "")}`}
                    target="_blank"
                    rel="noreferrer"
                  >
                    {prospect.domain} ↗
                  </a>
                </>
              ) : null}
              {prospect.linkedinUrl ? (
                <>
                  <span className="dot-sep">·</span>
                  <a
                    className="prospect-domain-link"
                    href={prospect.linkedinUrl}
                    target="_blank"
                    rel="noreferrer"
                  >
                    LinkedIn ↗
                  </a>
                </>
              ) : null}
            </div>
          </div>
        </div>

        <div className="prospect-hero-actions">
          {run ? (
            <div className="prospect-run-stats">
              <span className={`provider-badge provider-${run.provider ?? "simulated"}`}>
                {run.provider === "gemini" ? "Gemini Live" : "Simulated"}
              </span>
              {run.outcome !== "needs_info" && run.status === "completed" ? (
                <span className={`confidence-pill confidence-${confidenceTone(run.confidence)}`}>
                  Confidence {Math.round(run.confidence * 100)}%
                </span>
              ) : null}
              <span className="time-caption">
                {running ? "Executing live..." : timeAgo(run.finishedAt ?? run.startedAt)}
              </span>
            </div>
          ) : (
            <span className="time-caption">Not researched yet</span>
          )}

          {detail.runsCount >= 3 ? (
            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <span className="muted small tabular-nums">
                Targeted research runs used: {targetedRunsUsed}/3
              </span>
              {targetedRunsUsed >= 3 ? (
                <span className="muted small">
                  All targeted allowances are used — no further action available.
                </span>
              ) : (
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={() => setTargetedOpen(true)}
                  disabled={targetedBusy || targetedRunning}
                >
                  {targetedBusy || targetedRunning ? <Spinner size={12} /> : null}
                  Targeted Research
                </button>
              )}
            </div>
          ) : (
            <button
              className="btn btn-primary"
              onClick={onRun}
              disabled={running || busy}
            >
              {busy || running ? <Spinner size={12} /> : null}
              {run ? "Re-run Pipeline" : "Run Research"}
            </button>
          )}
        </div>
      </header>

      {/* Contextual Rep Note Banner */}
      {prospect.notes ? (
        <div className="note-card">
          <span className="note-tag">Context / Rep Note</span>
          <p className="note-text">{prospect.notes}</p>
        </div>
      ) : null}

      {/* Failure Alert Banner */}
      {run?.status === "failed" ? (
        <div className="banner banner-bad">
          <strong>Pipeline Run Failed</strong>
          <p>{run.error?.message ?? "An unexpected server error occurred during pipeline execution."}</p>
        </div>
      ) : null}

      {/* Two-Column 60/40 Sales Intelligence Workspace */}
      {!run ? (
        <div className="panel panel-empty empty-state-box">
          <h3>No research executed for this prospect</h3>
          <p className="muted">Execute the LangGraph intelligence pipeline to normalize inputs, retrieve public signals, and draft personalized outreach.</p>
          <button className="btn btn-primary" onClick={onRun} disabled={busy}>
            {busy ? <Spinner size={12} /> : null} Start Research Run
          </button>
        </div>
      ) : (
        <div className="workspace-columns">
          {/* Left Column (60%): Research & Signals Workspace */}
          <div className="research-col">
            <Stages stages={stages} running={running} />
            <Findings findings={findings} run={run} />
          </div>

          {/* Right Column (40%): Outreach Composer & Review (Sticky) */}
          <aside className="outreach-col">
            <div className="sticky-outreach-container">
              {running ? (
                <section className="panel draft-panel editor-card">
                  <header className="panel-head">
                    <div>
                      <h2>Outreach Draft</h2>
                      <p className="muted small">Streaming pipeline stages...</p>
                    </div>
                    <span className="running-pill">
                      <Spinner size={11} /> Drafting
                    </span>
                  </header>
                  <div className="draft-skeleton">
                    <div className="skeleton-line" />
                    <div className="skeleton-line short" />
                    <div className="skeleton-line" />
                    <div className="skeleton-line short" />
                  </div>
                </section>
              ) : draft ? (
                <DraftPanel
                  draft={draft}
                  run={run}
                  prospect={prospect}
                  findings={findings}
                  onRefresh={onRefresh}
                  notify={notify}
                />
              ) : (
                <NeedsInfo detail={detail} onRun={onRun} busy={busy} />
              )}

              {/* Collapsible / Clean Run Meta Sidebar Box */}
              <section className="panel run-meta-card">
                <header className="panel-head">
                  <div>
                    <h3>Run Telemetry & Audit</h3>
                  </div>
                </header>
                <dl className="meta-grid">
                  <div>
                    <dt>Architecture</dt>
                    <dd>LangGraph StateGraph</dd>
                  </div>
                  <div>
                    <dt>Model</dt>
                    <dd>{run.model ?? "—"}</dd>
                  </div>
                  <div>
                    <dt>Sources Retrieved</dt>
                    <dd className="tabular-nums">{run.sources.length}</dd>
                  </div>
                  <div>
                    <dt>Confidence</dt>
                    <dd className="tabular-nums">{run.outcome === "needs_info" ? "—" : `${Math.round(run.confidence * 100)}%`}</dd>
                  </div>
                  <div>
                    <dt>Execution Latency</dt>
                    <dd className="tabular-nums">{duration(durationMs)}</dd>
                  </div>
                  <div>
                    <dt>Review Gate</dt>
                    <dd style={{ textTransform: "capitalize" }}>{run.reviewStatus}</dd>
                  </div>
                </dl>
                {run.conflicts.length ? (
                  <div className="banner banner-warn meta-banner">
                    {run.conflicts.map((conflict) => (
                      <p key={conflict}>{conflict}</p>
                    ))}
                  </div>
                ) : null}
              </section>
            </div>
          </aside>
        </div>
      )}
      {targetedOpen ? (
        <Modal
          title="Targeted Research"
          subtitle={`Targeted research runs used: ${targetedRunsUsed}/3`}
          width={560}
          onClose={() => {
            if (!targetedBusy) setTargetedOpen(false);
          }}
          footer={
            <>
              <button
                type="button"
                className="btn"
                onClick={() => setTargetedOpen(false)}
                disabled={targetedBusy}
              >
                Cancel
              </button>
              <button
                type="submit"
                form="targeted-research-form"
                className="btn btn-primary"
                disabled={targetedBusy || targetedRunsUsed >= 3 || instruction.trim().length === 0}
              >
                {targetedBusy ? <Spinner size={12} /> : null}
                Run Targeted Research
              </button>
            </>
          }
        >
          <form id="targeted-research-form" onSubmit={(e) => void handleTargetedSubmit(e)}>
            <div className="field">
              <label className="field-label" htmlFor="targeted-instruction">
                Research Target ({instruction.length}/500)
              </label>
              <textarea
                id="targeted-instruction"
                className="text-area"
                rows={4}
                maxLength={500}
                value={instruction}
                onChange={(e) => setInstruction(e.target.value)}
                disabled={targetedBusy || targetedRunsUsed >= 3}
                autoFocus
                placeholder="Example: Investigate recent funding announcements, new executive appointments, expansion into European markets, or recent product launches..."
              />
            </div>
          </form>
        </Modal>
      ) : null}
    </div>
  );
}
