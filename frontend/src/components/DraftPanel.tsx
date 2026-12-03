import { useEffect, useRef, useState } from "react";
import { api } from "../api.ts";
import type { Draft, Finding, Prospect, Run } from "../types.ts";
import { hostOf, initials, wordCount } from "../lib/format.ts";
import { Chip, Meter, Spinner } from "./ui.tsx";

interface DraftPanelProps {
  draft: Draft;
  run: Run;
  prospect: Prospect;
  findings: Finding[];
  onRefresh: () => Promise<void>;
  notify: (message: string, tone?: "good" | "bad") => void;
}

type TabMode = "compose" | "preview" | "evidence";

export function DraftPanel({
  draft,
  run,
  prospect,
  findings,
  onRefresh,
  notify
}: DraftPanelProps) {
  const [subject, setSubject] = useState(draft.subject);
  const [body, setBody] = useState(draft.body);
  const [activeTab, setActiveTab] = useState<TabMode>("compose");
  const [showRejectConfirm, setShowRejectConfirm] = useState(false);
  const [exportOpen, setExportOpen] = useState(false);
  const [busy, setBusy] = useState<"save" | "approve" | "reject" | null>(null);
  const exportMenuRef = useRef<HTMLDivElement>(null);

  // Sync state if draft prop changes
  useEffect(() => {
    setSubject(draft.subject);
    setBody(draft.body);
    setShowRejectConfirm(false);
  }, [draft.id, draft.subject, draft.body]);

  // Close export menu on outside click or Escape key
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (exportMenuRef.current && !exportMenuRef.current.contains(event.target as Node)) {
        setExportOpen(false);
      }
    }
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") setExportOpen(false);
    }
    if (exportOpen) {
      document.addEventListener("mousedown", handleClickOutside);
      document.addEventListener("keydown", handleKeyDown);
      return () => {
        document.removeEventListener("mousedown", handleClickOutside);
        document.removeEventListener("keydown", handleKeyDown);
      };
    }
  }, [exportOpen]);

  const dirty = subject !== draft.subject || body !== draft.body;
  const words = wordCount(body);
  const chars = body.length;
  const readingTimeSec = Math.max(5, Math.ceil((words / 200) * 60));

  const optimalWords = words >= 85 && words <= 135;
  const wordStatusClass = optimalWords
    ? "text-good"
    : words < 85
      ? "text-muted"
      : "text-warn";
  const wordStatusLabel = optimalWords
    ? "Optimal B2B Length"
    : words < 85
      ? "Short (<85w)"
      : "Long (>135w)";

  const selectedHookFinding = findings.find((f) => f.selected) ?? findings.find((f) => f.title === draft.hook) ?? null;
  const secondaryFindings = findings.filter((f) => f !== selectedHookFinding);

  const estimatedEmail = prospect.domain
    ? `${prospect.name.toLowerCase().replace(/[^a-z0-9]/g, ".")}@${prospect.domain}`
    : `contact@${prospect.company.toLowerCase().replace(/[^a-z0-9]/g, "")}.com`;

  async function patch(
    patchBody: { subject?: string; body?: string; status?: "pending" | "approved" | "rejected" },
    mode: typeof busy
  ) {
    if (busy !== null) return;
    setBusy(mode);
    try {
      await api.patchDraft(draft.id, patchBody);
      await onRefresh();
      setShowRejectConfirm(false);
      if (mode === "approve") notify("Outreach draft approved for sequencer dispatch");
      else if (mode === "reject") notify("Draft marked as rejected");
      else notify("Edits saved successfully");
    } catch (error) {
      notify(error instanceof Error ? error.message : String(error), "bad");
    } finally {
      setBusy(null);
    }
  }

  function handleRevert() {
    setSubject(draft.subject);
    setBody(draft.body);
    notify("Reverted to original generated draft", "good");
  }

  async function copyPlainText() {
    try {
      const text = `Subject: ${subject}\n\n${body}`;
      await navigator.clipboard.writeText(text);
      notify("Subject & body copied as plain text");
      setExportOpen(false);
    } catch {
      notify("Clipboard access blocked", "bad");
    }
  }

  async function copyFormattedEmail() {
    try {
      const htmlBody = body.split("\n\n").map((p) => `<p style="margin: 0 0 14px 0; line-height: 1.6;">${p.replace(/\n/g, "<br/>")}</p>`).join("");
      const signature = `<p style="margin-top: 20px; color: #475467; font-size: 13px;">Best regards,<br/><strong>Aman Patel</strong><br/>Strategic Accounts · Zamp (<a href="https://zamp.com">zamp.com</a>)</p>`;
      const fullHtml = `<div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-size: 14px; color: #1e293b;">${htmlBody}${signature}</div>`;
      const plainText = `${subject}\n\n${body}\n\nBest regards,\nAman Patel\nStrategic Accounts · Zamp (zamp.com)`;

      if (window.ClipboardItem) {
        const item = new ClipboardItem({
          "text/html": new Blob([fullHtml], { type: "text/html" }),
          "text/plain": new Blob([plainText], { type: "text/plain" })
        });
        await navigator.clipboard.write([item]);
      } else {
        await navigator.clipboard.writeText(plainText);
      }
      notify("Formatted email copied (ready to paste into Gmail / Outlook)");
      setExportOpen(false);
    } catch {
      notify("Formatted copy failed, copying plain text instead", "bad");
      void copyPlainText();
    }
  }

  function exportSequencerJson() {
    try {
      const payload = {
        version: "1.0",
        exportedAt: new Date().toISOString(),
        prospect: {
          id: prospect.id,
          name: prospect.name,
          role: prospect.role,
          company: prospect.company,
          domain: prospect.domain,
          linkedinUrl: prospect.linkedinUrl
        },
        outreach: {
          id: draft.id,
          subject,
          body,
          anchoredHook: draft.hook,
          status: draft.status,
          wordCount: words,
          readingTimeSeconds: readingTimeSec
        },
        audit: {
          runId: run.id,
          confidence: run.confidence,
          model: run.model,
          provider: run.provider,
          unsupportedClaims: draft.unsupported,
          sources: run.sources
        }
      };

      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      const safeCompany = prospect.company.toLowerCase().replace(/[^a-z0-9]/g, "-");
      link.href = url;
      link.download = `zamp-${safeCompany}-outreach.json`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(url);
      notify("Sequencer JSON export downloaded");
      setExportOpen(false);
    } catch {
      notify("JSON export generation failed", "bad");
    }
  }

  const reviewTone =
    draft.status === "approved" ? "good" : draft.status === "rejected" ? "bad" : "warn";

  return (
    <section className="panel draft-panel editor-card" aria-label="Outreach Draft Reviewer">
      {/* Action Header & Human Gate Pill */}
      <header className="panel-head editor-head">
        <div>
          <div className="editor-title-row">
            <h2>Outreach Reviewer</h2>
            {dirty ? (
              <span className="unsaved-badge" title="You have unsaved edits in this draft">
                ● Unsaved edits
              </span>
            ) : null}
          </div>
          <p className="muted small">Human approval gate</p>
        </div>

        <div className="editor-head-actions">
          {/* Export Dropdown */}
          <div className="export-dropdown-container" ref={exportMenuRef}>
            <button
              className="btn btn-sm btn-export"
              onClick={() => setExportOpen((prev) => !prev)}
              aria-expanded={exportOpen}
              aria-label="Export options"
              title="Export email draft"
            >
              Export ▾
            </button>
            {exportOpen ? (
              <div className="export-menu-popover" role="menu">
                <button className="export-menu-item" role="menuitem" onClick={copyPlainText}>
                  <span className="export-icon">📄</span>
                  <div>
                    <strong>Copy Plain Text</strong>
                    <span className="export-desc">Subject + body for manual paste</span>
                  </div>
                </button>
                <button className="export-menu-item" role="menuitem" onClick={copyFormattedEmail}>
                  <span className="export-icon">✉️</span>
                  <div>
                    <strong>Copy Formatted Email</strong>
                    <span className="export-desc">Rich HTML with signature for Gmail/Outlook</span>
                  </div>
                </button>
                <button className="export-menu-item" role="menuitem" onClick={exportSequencerJson}>
                  <span className="export-icon">{`{ }`}</span>
                  <div>
                    <strong>Download Sequencer JSON</strong>
                    <span className="export-desc">Apollo / Outreach payload with audit metadata</span>
                  </div>
                </button>
              </div>
            ) : null}
          </div>

          <div className="editor-status-wrap">
            <Chip tone={reviewTone}>
              {draft.status === "approved"
                ? "✓ Approved"
                : draft.status === "rejected"
                  ? "✕ Rejected"
                  : "⚡ Needs Review"}
            </Chip>
          </div>
        </div>
      </header>

      {/* Reviewer Banner Feedback */}
      {draft.status === "approved" ? (
        <div className="banner banner-good reviewer-feedback-banner">
          <div>
            <strong>✓ Approved for Sequencer Dispatch.</strong> Factual claims corroborated against search grounding sources.
          </div>
          <button
            className="link-btn reopen-btn"
            onClick={() => void patch({ status: "pending" }, "reject")}
            disabled={busy !== null}
          >
            Reopen Review
          </button>
        </div>
      ) : null}

      {draft.status === "rejected" ? (
        <div className="banner banner-bad reviewer-feedback-banner">
          <div>
            <strong>✕ Draft Declined by Reviewer.</strong> Edit copy below and re-approve, or re-run pipeline with updated prospect context.
          </div>
          <button
            className="link-btn reopen-btn"
            onClick={() => void patch({ status: "pending" }, "reject")}
            disabled={busy !== null}
          >
            Reopen Review
          </button>
        </div>
      ) : null}

      {/* Workspace Tabs: Compose | Preview | Evidence */}
      <div className="editor-tabs-bar" role="tablist">
        <button
          className={`editor-tab-btn ${activeTab === "compose" ? "is-active" : ""}`}
          onClick={() => setActiveTab("compose")}
          role="tab"
          aria-selected={activeTab === "compose"}
        >
          Compose
        </button>
        <button
          className={`editor-tab-btn ${activeTab === "preview" ? "is-active" : ""}`}
          onClick={() => setActiveTab("preview")}
          role="tab"
          aria-selected={activeTab === "preview"}
        >
          Preview
        </button>
        <button
          className={`editor-tab-btn ${activeTab === "evidence" ? "is-active" : ""}`}
          onClick={() => setActiveTab("evidence")}
          role="tab"
          aria-selected={activeTab === "evidence"}
        >
          Evidence ({findings.length})
        </button>
      </div>

      {/* Recipient Envelope Card */}
      <div className="recipient-envelope-bar">
        <div className="envelope-row">
          <span className="envelope-label">To:</span>
          <div className="envelope-recipient">
            <span className="envelope-avatar">{initials(prospect.name)}</span>
            <span className="envelope-name">{prospect.name}</span>
            <span className="envelope-email">&lt;{estimatedEmail}&gt;</span>
            <span className="envelope-tag">{prospect.role || "Executive"} · {prospect.company}</span>
          </div>
        </div>
        <div className="envelope-row from-row">
          <span className="envelope-label">From:</span>
          <span className="envelope-from">Aman Patel &lt;aman@zamp.com&gt; · Zamp Strategic Accounts</span>
        </div>
      </div>

      {/* TAB 1: COMPOSE & EDIT */}
      {activeTab === "compose" ? (
        <div className="email-composer-box">
          {/* Email Subject Row */}
          <div className="composer-row subject-row">
            <label className="composer-label" htmlFor="draft-subject-input">
              Subject
            </label>
            <input
              id="draft-subject-input"
              className="composer-subject-input"
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              placeholder="Executive email subject..."
            />
          </div>

          {/* Anchored Hook Mini-Bar */}
          <div className="editor-hook-callout">
            <span className="hook-pill-label">Anchored Hook</span>
            <span className="hook-pill-text">{draft.hook}</span>
          </div>

          {/* Verification Warning for Unsupported Claims */}
          {draft.unsupported.length > 0 ? (
            <div className="banner banner-warn composer-unsupported-alert">
              <strong>Grounding Warning:</strong> {draft.unsupported.length} statement(s) could not be verified against retrieved sources.
              <ul className="unsupported-list">
                {draft.unsupported.map((unsupportedText, idx) => (
                  <li key={idx} className="unsupported-item">
                    &ldquo;{unsupportedText}&rdquo;
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          {/* Email Body TextArea */}
          <div className="composer-body-row">
            <textarea
              id="draft-body-textarea"
              className="composer-body-textarea"
              value={body}
              onChange={(e) => setBody(e.target.value)}
              placeholder="Type or edit personalized email copy..."
              rows={12}
            />
          </div>

          {/* Status & Telemetry Bar */}
          <div className="composer-status-bar">
            <div className="status-stats">
              <span className={`word-counter tabular-nums ${wordStatusClass}`}>
                {words} words
              </span>
              <span className="dot-sep">·</span>
              <span className="tabular-nums muted small">{chars} chars</span>
              <span className="dot-sep">·</span>
              <span className="tabular-nums muted small">~{readingTimeSec}s read</span>
              <span className={`length-badge small ${wordStatusClass}`}>
                {wordStatusLabel}
              </span>
            </div>

            <div className="composer-actions-right">
              {dirty ? (
                <>
                  <button
                    className="btn btn-sm btn-quiet"
                    onClick={handleRevert}
                    title="Revert to generated draft"
                    disabled={busy !== null}
                  >
                    Revert
                  </button>
                  <button
                    className="btn btn-sm btn-save"
                    onClick={() => void patch({ subject, body }, "save")}
                    disabled={busy !== null}
                  >
                    {busy === "save" ? <Spinner size={10} /> : null} Save Edits
                  </button>
                </>
              ) : (
                <span className="saved-indicator small">✓ All changes saved</span>
              )}
            </div>
          </div>
        </div>
      ) : null}

      {/* TAB 2: LIVE CLIENT PREVIEW */}
      {activeTab === "preview" ? (
        <div className="client-preview-container">
          <div className="client-preview-window">
            <div className="client-window-topbar">
              <div className="window-dots" aria-hidden="true">
                <span className="dot-red" />
                <span className="dot-yellow" />
                <span className="dot-green" />
              </div>
              <span className="client-window-title">Message Preview — Inbox View</span>
            </div>

            <div className="client-email-content">
              <div className="client-meta-header">
                <div className="client-meta-field">
                  <span className="client-meta-label">Subject:</span>
                  <span className="client-meta-subject">{subject}</span>
                </div>
                <div className="client-meta-field">
                  <span className="client-meta-label">From:</span>
                  <span className="client-meta-val">Aman Patel &lt;aman@zamp.com&gt;</span>
                </div>
                <div className="client-meta-field">
                  <span className="client-meta-label">To:</span>
                  <span className="client-meta-val">{prospect.name} &lt;{estimatedEmail}&gt;</span>
                </div>
              </div>

              <div className="client-email-body">
                {body.split("\n\n").map((para, idx) => (
                  <p key={idx} className="client-paragraph">
                    {para}
                  </p>
                ))}

                <div className="client-signature">
                  <p className="sig-close">Best regards,</p>
                  <p className="sig-name">Aman Patel</p>
                  <p className="sig-title">Strategic Accounts · Zamp</p>
                  <p className="sig-meta">aman@zamp.com · <a href="https://zamp.com" target="_blank" rel="noreferrer">zamp.com</a></p>
                </div>
              </div>
            </div>
          </div>
          <p className="preview-note muted small">
            This realistic preview reflects exactly what the prospect will read in their desktop or mobile mail client.
          </p>
        </div>
      ) : null}

      {/* TAB 3: EVIDENCE & SOURCE INSPECTION */}
      {activeTab === "evidence" ? (
        <div className="evidence-inspector-panel">
          {/* Winning Hook Hero Card */}
          <div className="evidence-card hook-evidence-card">
            <div className="evidence-card-badge">Selected Winning Hook</div>
            <h4 className="evidence-title">{draft.hook}</h4>
            {selectedHookFinding ? (
              <>
                <blockquote className="evidence-claim-quote">
                  &ldquo;{selectedHookFinding.claim}&rdquo;
                </blockquote>
                <div className="evidence-meta-row">
                  <span className="evidence-strength">
                    Signal strength: <Meter value={selectedHookFinding.strength} />
                  </span>
                  <a
                    href={selectedHookFinding.sourceUrl}
                    target="_blank"
                    rel="noreferrer"
                    className="source-arrow-btn"
                    title={selectedHookFinding.sourceTitle || selectedHookFinding.sourceUrl}
                    aria-label={`Open source: ${selectedHookFinding.sourceTitle || hostOf(selectedHookFinding.sourceUrl)}`}
                  >
                    ↗
                  </a>
                </div>
              </>
            ) : (
              <p className="muted small">Anchored to {draft.hook}</p>
            )}
          </div>

          {/* Supporting Findings */}
          <div className="evidence-section">
            <span className="evidence-section-title">Verified Supporting Research Signals</span>
            {secondaryFindings.length === 0 ? (
              <p className="muted small">No secondary public signals recorded for this run.</p>
            ) : (
              <div className="secondary-evidence-list">
                {secondaryFindings.map((finding) => (
                  <div key={finding.id} className="secondary-evidence-card">
                    <div className="sec-evidence-head">
                      <strong>{finding.title}</strong>
                      <a
                        href={finding.sourceUrl}
                        target="_blank"
                        rel="noreferrer"
                        className="source-arrow-btn"
                        title={finding.sourceTitle || finding.sourceUrl}
                        aria-label={`Open source: ${finding.sourceTitle || hostOf(finding.sourceUrl)}`}
                      >
                        ↗
                      </a>
                    </div>
                    <blockquote className="sec-claim-text">&ldquo;{finding.claim}&rdquo;</blockquote>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Retrieved Grounding Sources Links */}
          {run.sources.length > 0 ? (
            <div className="evidence-sources-list-card">
              <span className="evidence-section-title">All Google Grounding Citations ({run.sources.length})</span>
              <ul className="evidence-urls-list">
                {run.sources.map((source) => (
                  <li key={source.url} className="evidence-url-item">
                    <a href={source.url} target="_blank" rel="noreferrer">
                      <span className="source-domain-badge">{hostOf(source.url)}</span>
                      <span className="source-title-text">{source.title || source.url}</span>
                      <span className="external-arrow">↗</span>
                    </a>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </div>
      ) : null}

      {/* Human-in-the-Loop Review Actions */}
      <div className="review-action-dock">
        {showRejectConfirm ? (
          <div className="reject-confirm-bar">
            <span className="reject-confirm-text">Reject this draft?</span>
            <div className="reject-confirm-actions">
              <button
                className="btn btn-sm btn-danger"
                onClick={() => void patch({ status: "rejected" }, "reject")}
                disabled={busy !== null}
              >
                {busy === "reject" ? <Spinner size={10} /> : null} Confirm Rejection
              </button>
              <button
                className="btn btn-sm btn-quiet"
                onClick={() => setShowRejectConfirm(false)}
                disabled={busy !== null}
              >
                Cancel
              </button>
            </div>
          </div>
        ) : (
          <button
            className="btn btn-danger reject-btn"
            onClick={() => setShowRejectConfirm(true)}
            disabled={busy !== null || draft.status === "rejected"}
            title="Reject outreach draft"
          >
            {busy === "reject" ? <Spinner size={12} /> : null} ✕ Reject Draft
          </button>
        )}

        <button
          className="btn btn-primary approve-btn"
          onClick={() =>
            void patch(
              {
                subject: dirty ? subject : undefined,
                body: dirty ? body : undefined,
                status: "approved"
              },
              "approve"
            )
          }
          disabled={busy !== null || (draft.status === "approved" && !dirty)}
        >
          {busy === "approve" ? <Spinner size={12} /> : null}
          {dirty ? "💾 Save & Approve Draft" : "✓ Approve for Sequencer"}
        </button>
      </div>
    </section>
  );
}
