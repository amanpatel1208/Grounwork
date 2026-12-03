import type { Finding, Run } from "../types.ts";
import { formatDate, hostOf } from "../lib/format.ts";
import { Chip, Meter } from "./ui.tsx";

export function Findings({ findings, run }: { findings: Finding[]; run: Run }) {
  if (findings.length === 0) {
    return (
      <section className="panel findings-panel">
        <header className="panel-head">
          <div>
            <h2>Intelligence & Signals</h2>
            <p className="muted small">No verified public signals available.</p>
          </div>
        </header>
        <div className="panel-empty empty-state-box">
          <p>
            The LangGraph pipeline safely stopped before drafting to prevent hallucinating ungrounded claims. Provide a company domain or profile URL and re-run.
          </p>
        </div>
      </section>
    );
  }

  const selectedHook = findings.find((f) => f.selected);
  const secondaryFindings = findings.filter((f) => !f.selected);

  return (
    <section className="panel findings-panel">
      <header className="panel-head">
        <div>
          <div className="section-title-wrap">
            <h2>Public Signals & Grounding Evidence</h2>
            <span className="findings-counter tabular-nums">
              {findings.length} signal{findings.length === 1 ? "" : "s"} · {run.sources.length} source{run.sources.length === 1 ? "" : "s"}
            </span>
          </div>
          <p className="muted small">
            Signals mined via Google Search Grounding. The winning hook anchors the personalized outreach.
          </p>
        </div>
        {run.provider === "simulated" ? <Chip tone="warn">Simulated Sources</Chip> : null}
      </header>

      <div className="findings-container">
        {/* Featured Hero: Winning Selected Hook */}
        {selectedHook ? (
          <div className="hook-hero-card">
            <div className="hook-hero-header">
              <span className="hook-badge">
                <span className="star-icon">★</span> Selected Outreach Hook
              </span>
              <span className="date-caption tabular-nums">
                {formatDate(selectedHook.publishedAt)}
              </span>
            </div>

            <h3 className="hook-hero-title">{selectedHook.title}</h3>
            <blockquote className="hook-hero-claim">
              "{selectedHook.claim}"
            </blockquote>
            <p className="hook-hero-detail">{selectedHook.detail}</p>

            <div className="hook-hero-footer">
              <div className="strength-box">
                <Meter
                  value={selectedHook.strength}
                  label={`Signal Strength ${Math.round(selectedHook.strength * 100)}%`}
                />
              </div>
              <div className="source-citation">
                <span className="citation-label">Source</span>
                {selectedHook.sourceUrl.includes("simulated.invalid") ? (
                  <span className="source-link-muted" title={selectedHook.sourceUrl}>
                    {selectedHook.sourceTitle} (Demo Fixture)
                  </span>
                ) : (
                  <a
                    className="source-arrow-btn"
                    href={selectedHook.sourceUrl}
                    target="_blank"
                    rel="noreferrer"
                    title={selectedHook.sourceTitle || selectedHook.sourceUrl}
                    aria-label={`Open source: ${selectedHook.sourceTitle || hostOf(selectedHook.sourceUrl)}`}
                  >
                    ↗
                  </a>
                )}
              </div>
            </div>
          </div>
        ) : null}

        {/* Secondary Supporting Signals */}
        {secondaryFindings.length > 0 ? (
          <div className="secondary-signals-wrap">
            <h4 className="secondary-signals-title">Supporting Context Signals</h4>
            <div className="secondary-signals-grid">
              {secondaryFindings.map((finding) => {
                const isSensitive = finding.sensitivity === "sensitive";
                const isSimulated = finding.sourceUrl.includes("simulated.invalid");

                return (
                  <article
                    key={finding.id}
                    className={`signal-card ${isSensitive ? "is-sensitive" : ""}`}
                  >
                    <div className="signal-card-top">
                      <div className="signal-badges">
                        {isSensitive ? (
                          <Chip tone="bad">Sensitive · Excluded from Pitch</Chip>
                        ) : !finding.verified ? (
                          <Chip tone="neutral">{isSimulated ? "Simulated" : "Unverified"}</Chip>
                        ) : (
                          <Chip tone="good">Grounded</Chip>
                        )}
                        {finding.targetedRunId ? <Chip tone="accent">Targeted</Chip> : null}
                      </div>
                      <span className="date-caption tabular-nums">
                        {formatDate(finding.publishedAt)}
                      </span>
                    </div>

                    <h5 className="signal-card-title">{finding.title}</h5>
                    <p className="signal-card-detail">{finding.detail}</p>

                    <div className="signal-card-foot">
                      <Meter
                        value={finding.strength}
                        label={`${Math.round(finding.strength * 100)}%`}
                      />
                      {isSimulated ? (
                        <span className="source-link-muted" title={finding.sourceUrl}>
                          {finding.sourceTitle}
                        </span>
                      ) : (
                        <a
                          className="source-arrow-btn"
                          href={finding.sourceUrl}
                          target="_blank"
                          rel="noreferrer"
                          title={finding.sourceTitle || finding.sourceUrl}
                          aria-label={`Open source: ${finding.sourceTitle || hostOf(finding.sourceUrl)}`}
                        >
                          ↗
                        </a>
                      )}
                    </div>
                  </article>
                );
              })}
            </div>
          </div>
        ) : null}
      </div>
    </section>
  );
}
