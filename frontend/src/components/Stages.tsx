import type { Stage } from "../types.ts";
import { duration } from "../lib/format.ts";
import { Spinner } from "./ui.tsx";

function stageStatusBadge(status: string) {
  switch (status) {
    case "ok":
      return <span className="stage-pill stage-pill-ok">✓ Complete</span>;
    case "warn":
      return <span className="stage-pill stage-pill-warn">! Review</span>;
    case "fail":
      return <span className="stage-pill stage-pill-fail">✕ Error</span>;
    case "running":
      return (
        <span className="stage-pill stage-pill-running">
          <Spinner size={10} /> Active
        </span>
      );
    case "skipped":
      return <span className="stage-pill stage-pill-skipped">– Skipped</span>;
    default:
      return <span className="stage-pill stage-pill-pending">Waiting</span>;
  }
}

export function Stages({ stages, running }: { stages: Stage[]; running: boolean }) {
  const completedCount = stages.filter((s) => s.status === "ok" || s.status === "warn").length;

  return (
    <section className="panel stages-panel">
      <header className="panel-head">
        <div>
          <div className="section-title-wrap">
            <h2>LangGraph Execution Pipeline</h2>
            <span className="step-counter tabular-nums">
              {completedCount} / {stages.length} steps
            </span>
          </div>
          <p className="muted small">
            {running
              ? "Executing StateGraph nodes live — streaming intermediate artifacts."
              : "Deterministic guardrails & LLM nodes with duration telemetry."}
          </p>
        </div>
        {running ? (
          <span className="running-pill">
            <Spinner size={11} /> Streaming Live
          </span>
        ) : null}
      </header>

      <ol className="stages-flow">
        {stages.map((stage) => {
          const isSkipped = stage.status === "skipped";
          const isRunning = stage.status === "running";
          const isFailed = stage.status === "fail";

          return (
            <li
              key={stage.id}
              className={`stage-row stage-state-${stage.status} ${isRunning ? "is-running" : ""}`}
            >
              {/* Stepper Node Marker */}
              <div className="stage-track">
                <div className="stage-bullet" aria-hidden="true">
                  {isRunning ? (
                    <Spinner size={12} />
                  ) : isSkipped ? (
                    <span>–</span>
                  ) : (
                    <span>{stage.seq}</span>
                  )}
                </div>
              </div>

              {/* Stage Body */}
              <div className="stage-content">
                <div className="stage-header-line">
                  <div className="stage-name-wrap">
                    <span className="stage-name">{stage.label}</span>
                    {stageStatusBadge(stage.status)}
                  </div>
                  <span className="stage-duration tabular-nums">
                    {duration(stage.durationMs)}
                  </span>
                </div>

                {stage.summary ? (
                  <p className={`stage-explanation ${isFailed ? "text-danger" : ""}`}>
                    {stage.summary}
                  </p>
                ) : null}

                {/* Sub-checks & Validations */}
                {stage.details.checks?.length ? (
                  <div className="stage-checks-box">
                    {stage.details.checks.map((check) => (
                      <div key={check.id} className={`subcheck subcheck-${check.status}`}>
                        <span className={`subcheck-dot dot-${check.status === "fail" ? "bad" : check.status}`} />
                        <span className="subcheck-title">{check.label}</span>
                        {check.detail ? <span className="subcheck-desc">{check.detail}</span> : null}
                      </div>
                    ))}
                  </div>
                ) : null}

                {/* Search Queries Executed */}
                {stage.stage === "research" && stage.details.queries?.length ? (
                  <div className="search-queries-block">
                    <span className="queries-tag">Google Grounding Queries</span>
                    <div className="query-tags-list">
                      {stage.details.queries.map((query) => (
                        <code key={query} className="query-tag">
                          {query}
                        </code>
                      ))}
                    </div>
                  </div>
                ) : null}
              </div>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
