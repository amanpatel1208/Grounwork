import { useMemo, useState } from "react";
import type { ProspectSummary, RecentRun, Stats } from "../types.ts";
import {
  clamp,
  derivedStatus,
  hostOf,
  initials,
  timeAgo
} from "../lib/format.ts";
import { Meter, StatusDot } from "./ui.tsx";

export type QueueFilter = "all" | "ready" | "needs_info" | "approved" | "rejected";

function matchesFilter(summary: ProspectSummary, filter: QueueFilter): boolean {
  if (filter === "all") return true;
  const derived = derivedStatus(summary.run);
  if (filter === "ready") return derived.key === "ready" || derived.key === "running";
  return derived.key === filter;
}

function matchesSearch(summary: ProspectSummary, query: string): boolean {
  if (!query) return true;
  const q = query.toLowerCase();
  const { prospect, hook } = summary;
  return (
    prospect.name.toLowerCase().includes(q) ||
    prospect.company.toLowerCase().includes(q) ||
    (prospect.role?.toLowerCase().includes(q) ?? false) ||
    (prospect.domain?.toLowerCase().includes(q) ?? false) ||
    (hook?.toLowerCase().includes(q) ?? false)
  );
}

export function Dashboard({
  summaries,
  stats,
  recent,
  filter,
  onFilter,
  onSelect,
  onNew,
  loading
}: {
  summaries: ProspectSummary[];
  stats: Stats | null;
  recent: RecentRun[];
  filter: QueueFilter;
  onFilter: (filter: QueueFilter) => void;
  onSelect: (id: string) => void;
  onNew: () => void;
  loading: boolean;
}) {
  const [search, setSearch] = useState("");
  const trimmedSearch = search.trim();

  const visible = useMemo(
    () =>
      summaries.filter(
        (summary) => matchesFilter(summary, filter) && matchesSearch(summary, trimmedSearch)
      ),
    [summaries, filter, trimmedSearch]
  );

  const cards: Array<{ key: QueueFilter; label: string; value: number; tone: string }> = [
    { key: "all", label: "Prospects", value: stats?.total ?? 0, tone: "neutral" },
    { key: "ready", label: "Needs review", value: stats?.ready ?? 0, tone: "warn" },
    { key: "needs_info", label: "Needs info", value: stats?.needsInfo ?? 0, tone: "neutral" },
    { key: "approved", label: "Approved", value: stats?.approved ?? 0, tone: "good" },
    { key: "rejected", label: "Rejected", value: stats?.rejected ?? 0, tone: "bad" }
  ];

  const hasActiveFilters = filter !== "all" || trimmedSearch.length > 0;

  return (
    <div className="dashboard">
      <div className="stat-row">
        {cards.map((card) => (
          <button
            key={card.key}
            className={`stat stat-${card.tone} ${filter === card.key ? "is-active" : ""}`}
            onClick={() => onFilter(card.key)}
            aria-pressed={filter === card.key}
          >
            <span className="stat-value tabular-nums">{card.value}</span>
            <span className="stat-label">{card.label}</span>
          </button>
        ))}
        <div className="stat stat-quiet">
          <span className="stat-value tabular-nums">
            {stats ? `${Math.round(stats.avgConfidence * 100)}%` : "—"}
          </span>
          <span className="stat-label">Avg confidence</span>
        </div>
      </div>

      <section className="panel">
        <header className="panel-head queue-panel-head">
          <div>
            <h2>Prospect queue</h2>
            <p className="muted small">
              One row per prospect, latest run. Select a row to inspect pipeline stages and draft.
            </p>
          </div>
          <div className="queue-controls">
            <div className="queue-search-wrap">
              <span className="queue-search-icon" aria-hidden="true">⌕</span>
              <input
                id="queue-search"
                name="queue-search"
                type="search"
                className="queue-search-input"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search name, company, hook…"
                aria-label="Search prospects"
              />
              {search ? (
                <button
                  type="button"
                  className="queue-search-clear"
                  onClick={() => setSearch("")}
                  aria-label="Clear search"
                >
                  ✕
                </button>
              ) : null}
            </div>
            {hasActiveFilters ? (
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => {
                  setSearch("");
                  onFilter("all");
                }}
              >
                Reset
              </button>
            ) : null}
          </div>
        </header>

        {loading && summaries.length === 0 ? (
          <div className="skeleton-stack" aria-busy="true" aria-label="Loading prospects">
            {[0, 1, 2, 3].map((row) => (
              <div key={row} className="skeleton-row">
                <div className="skeleton-bar" />
                <div className="skeleton-bar short" />
                <div className="skeleton-bar" />
                <div className="skeleton-bar short" />
                <div className="skeleton-bar short" />
              </div>
            ))}
          </div>
        ) : visible.length === 0 ? (
          <div className="panel-empty">
            <p>
              {summaries.length === 0
                ? "No prospects in this workspace yet."
                : "No prospects match your current search or filter."}
            </p>
            {summaries.length === 0 ? (
              <button className="btn btn-primary" onClick={onNew}>
                + New prospect
              </button>
            ) : (
              <button
                className="btn"
                onClick={() => {
                  setSearch("");
                  onFilter("all");
                }}
              >
                Clear search & filters
              </button>
            )}
          </div>
        ) : (
          <>
            <div className="table-wrap desktop-table-only">
              <table className="queue">
                <thead>
                  <tr>
                    <th>Prospect</th>
                    <th>Company</th>
                    <th>Hook</th>
                    <th>Status</th>
                    <th className="num">Sources</th>
                    <th>Confidence</th>
                    <th className="right">Updated</th>
                  </tr>
                </thead>
                <tbody>
                  {visible.map(({ prospect, run, hook, runsCount }) => {
                    const derived = derivedStatus(run);
                    return (
                      <tr
                        key={prospect.id}
                        tabIndex={0}
                        onClick={() => onSelect(prospect.id)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter" || e.key === " ") {
                            e.preventDefault();
                            onSelect(prospect.id);
                          }
                        }}
                      >
                        <td>
                          <div className="person">
                            <span className="avatar">{initials(prospect.name)}</span>
                            <span className="person-meta">
                              <span className="person-name">{prospect.name}</span>
                              <span className="person-role">
                                {prospect.role ?? "Role not provided"}
                                {runsCount > 1 ? ` · ${runsCount} runs` : ""}
                              </span>
                            </span>
                          </div>
                        </td>
                        <td>
                          <div className="company-cell">
                            <span className="company-name">{prospect.company}</span>
                            <span className="muted small">
                              {prospect.domain ? hostOf(prospect.domain) : "no domain"}
                            </span>
                          </div>
                        </td>
                        <td className="hook-cell">
                          {hook ? clamp(hook, 58) : <span className="muted">—</span>}
                        </td>
                        <td>
                          <span className={`status status-${derived.tone}`}>
                            <StatusDot tone={derived.tone} />
                            {derived.label}
                          </span>
                        </td>
                        <td className="num tabular-nums">{run?.sources.length ?? 0}</td>
                        <td>
                          {run && run.outcome !== "needs_info" && run.status === "completed" ? (
                            <Meter value={run.confidence} />
                          ) : (
                            <span className="muted small">—</span>
                          )}
                        </td>
                        <td className="right muted small nowrap tabular-nums">
                          {run ? timeAgo(run.finishedAt ?? run.startedAt) : "never"}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div className="mobile-queue-list">
              {visible.map(({ prospect, run, hook }) => {
                const derived = derivedStatus(run);
                return (
                  <button
                    key={prospect.id}
                    type="button"
                    className="mobile-queue-item"
                    onClick={() => onSelect(prospect.id)}
                  >
                    <div className="mobile-queue-top">
                      <div className="person">
                        <span className="avatar">{initials(prospect.name)}</span>
                        <span className="person-meta">
                          <span className="person-name">{prospect.name}</span>
                          <span className="person-role">
                            {prospect.role ? `${prospect.role} · ` : ""}{prospect.company}
                          </span>
                        </span>
                      </div>
                      <span className={`status status-${derived.tone}`}>
                        <StatusDot tone={derived.tone} />
                        {derived.label}
                      </span>
                    </div>
                    {hook ? <p className="mobile-queue-hook">{clamp(hook, 90)}</p> : null}
                    <div className="mobile-queue-meta tabular-nums">
                      <span>{run?.sources.length ?? 0} sources</span>
                      <span>
                        {run && run.outcome !== "needs_info" && run.status === "completed"
                          ? `${Math.round(run.confidence * 100)}% conf`
                          : "—"}
                      </span>
                      <span>{run ? timeAgo(run.finishedAt ?? run.startedAt) : "never"}</span>
                    </div>
                  </button>
                );
              })}
            </div>
          </>
        )}
      </section>

      <section className="panel">
        <header className="panel-head">
          <div>
            <h2>Recent runs</h2>
            <p className="muted small">Every execution across the workspace, newest first.</p>
          </div>
        </header>
        {recent.length === 0 ? (
          <div className="panel-empty">
            <p>Nothing has run yet.</p>
          </div>
        ) : (
          <div className="table-wrap">
            <table className="queue compact">
              <thead>
                <tr>
                  <th>Prospect</th>
                  <th>Status</th>
                  <th>Provider</th>
                  <th className="num">Sources</th>
                  <th className="num">Confidence</th>
                  <th className="right">When</th>
                </tr>
              </thead>
              <tbody>
                {recent.map(({ run, prospect }) => {
                  const derived = derivedStatus(run);
                  return (
                    <tr
                      key={run.id}
                      tabIndex={0}
                      onClick={() => onSelect(prospect.id)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" || e.key === " ") {
                          e.preventDefault();
                          onSelect(prospect.id);
                        }
                      }}
                    >
                      <td>
                        <span className="recent-person-inline">
                          <span className="recent-person-name">{prospect.name}</span>
                          <span className="muted small">· {prospect.company}</span>
                        </span>
                      </td>
                      <td>
                        <span className={`status status-${derived.tone}`}>
                          <StatusDot tone={derived.tone} />
                          {derived.label}
                        </span>
                      </td>
                      <td className="muted small">{run.provider ?? "—"}</td>
                      <td className="num tabular-nums">{run.sources.length}</td>
                      <td className="num tabular-nums">
                        {run.outcome === "needs_info" ? "—" : `${Math.round(run.confidence * 100)}%`}
                      </td>
                      <td className="right muted small nowrap tabular-nums">
                        {timeAgo(run.startedAt)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <div className="legend">
        {[
          ["warn", "Needs review — draft is ready for a human"],
          ["neutral", "Needs info — the process stopped instead of guessing"],
          ["good", "Approved — reviewed by a human"],
          ["bad", "Rejected — human declined the draft"],
          ["info", "Running — stages update live"]
        ].map(([tone, text]) => (
          <span key={text} className="legend-item">
            <StatusDot tone={tone} />
            <span>{text}</span>
          </span>
        ))}
      </div>
    </div>
  );
}
