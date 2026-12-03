import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api.ts";
import { Dashboard, type QueueFilter } from "./components/Dashboard.tsx";
import { Detail } from "./components/Detail.tsx";
import { NewProspect } from "./components/NewProspect.tsx";
import { Chip, Spinner, StatusDot } from "./components/ui.tsx";
import type { Health, ProspectDetail, ProspectSummary, RecentRun, Stats } from "./types.ts";

interface Toast {
  id: number;
  message: string;
  tone: "good" | "bad";
}

const NAV: Array<{ key: QueueFilter; label: string; stat: keyof Stats }> = [
  { key: "all", label: "All prospects", stat: "total" },
  { key: "ready", label: "Needs review", stat: "ready" },
  { key: "needs_info", label: "Needs info", stat: "needsInfo" },
  { key: "approved", label: "Approved", stat: "approved" },
  { key: "rejected", label: "Rejected", stat: "rejected" }
];

export default function App() {
  const [health, setHealth] = useState<Health | null>(null);
  const [summaries, setSummaries] = useState<ProspectSummary[]>([]);
  const [stats, setStats] = useState<Stats | null>(null);
  const [recent, setRecent] = useState<RecentRun[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<ProspectDetail | null>(null);
  const [filter, setFilter] = useState<QueueFilter>("all");
  const [newOpen, setNewOpen] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [theme, setTheme] = useState<"light" | "dark">(() => {
    const saved = localStorage.getItem("groundwork-theme");
    if (saved === "dark" || saved === "light") return saved;
    return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  });
  const [toast, setToast] = useState<Toast | null>(null);
  const toastTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("groundwork-theme", theme);
  }, [theme]);

  const notify = useCallback((message: string, tone: "good" | "bad" = "good") => {
    if (toastTimer.current) clearTimeout(toastTimer.current);
    const id = Date.now();
    setToast({ id, message, tone });
    toastTimer.current = setTimeout(() => {
      setToast((current) => (current?.id === id ? null : current));
    }, 3600);
  }, []);

  const loadQueue = useCallback(async () => {
    try {
      const [list, recentRuns] = await Promise.all([api.list(), api.recent(8)]);
      setSummaries(list.prospects);
      setStats(list.stats);
      setRecent(recentRuns.runs);
      setLoadError(null);
    } catch (error) {
      const msg = error instanceof Error ? error.message : String(error);
      setLoadError(msg);
      notify(msg, "bad");
    }
  }, [notify]);

  useEffect(() => {
    return () => {
      if (toastTimer.current) clearTimeout(toastTimer.current);
    };
  }, []);

  const loadDetail = useCallback(async (id: string) => {
    try {
      const next = await api.detail(id);
      setDetail(next);
    } catch (error) {
      notify(error instanceof Error ? error.message : String(error), "bad");
    }
  }, [notify]);

  const go = useCallback((id: string | null) => {
    setSelectedId(id);
    const next = id ? `#/p/${encodeURIComponent(id)}` : "";
    const current = location.hash.replace(/^#/, "");
    if (current !== (id ? `/p/${encodeURIComponent(id)}` : "")) {
      history.replaceState(null, "", next || location.pathname + location.search);
    }
  }, []);

  useEffect(() => {
    const apply = () => {
      const match = location.hash.match(/^#\/p\/(.+)$/);
      setSelectedId(match ? decodeURIComponent(match[1]) : null);
    };
    apply();
    window.addEventListener("hashchange", apply);
    return () => window.removeEventListener("hashchange", apply);
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [h] = await Promise.all([api.health(), loadQueue()]);
        if (!cancelled) setHealth(h);
      } catch (error) {
        if (!cancelled) notify(error instanceof Error ? error.message : String(error), "bad");
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [loadQueue, notify]);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    void loadDetail(selectedId);
  }, [selectedId, loadDetail]);

  // Live polling for the open run (with overlap guard).
  useEffect(() => {
    const run = detail?.run;
    if (!selectedId || !run) return;
    if (run.status !== "queued" && run.status !== "running") return;

    let cancelled = false;
    let inFlight = false;
    const timer = setInterval(async () => {
      if (inFlight) return;
      inFlight = true;
      try {
        const next = await api.detail(selectedId);
        if (cancelled) return;
        setDetail(next);
        if (next.run && next.run.status !== "queued" && next.run.status !== "running") {
          clearInterval(timer);
          void loadQueue();
        }
      } catch {
        /* transient */
      } finally {
        inFlight = false;
      }
    }, 600);

    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [selectedId, detail?.run?.id, detail?.run?.status, loadQueue]);

  // Keep the queue fresh while any run is active (e.g. seed autorun).
  const anyRunning = summaries.some(
    (summary) => summary.run && (summary.run.status === "queued" || summary.run.status === "running")
  );

  useEffect(() => {
    if (!anyRunning) return;
    let inFlight = false;
    const timer = setInterval(async () => {
      if (inFlight) return;
      inFlight = true;
      try {
        await loadQueue();
      } finally {
        inFlight = false;
      }
    }, 1500);
    return () => clearInterval(timer);
  }, [anyRunning, loadQueue]);

  async function startRun(prospectId: string) {
    setBusy(true);
    try {
      await api.run(prospectId);
      await loadDetail(prospectId);
      await loadQueue();
      notify("Run started");
    } catch (error) {
      notify(error instanceof Error ? error.message : String(error), "bad");
    } finally {
      setBusy(false);
    }
  }

  const selectedSummary = summaries.find((summary) => summary.prospect.id === selectedId);
  const title = selectedId ? (detail?.prospect.name ?? selectedSummary?.prospect.name ?? "Prospect") : "Prospect queue";

  useEffect(() => {
    if (!mobileNavOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMobileNavOpen(false);
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [mobileNavOpen]);

  return (
    <div className="app">
      {mobileNavOpen ? (
        <div
          className="mobile-nav-scrim"
          onClick={() => setMobileNavOpen(false)}
          aria-hidden="true"
        />
      ) : null}

      <aside className={`sidebar ${mobileNavOpen ? "is-open" : ""}`} aria-label="Workspace navigation">
        <div className="brand">
          <div className="brand-mark" aria-hidden="true">
            <span />
            <span />
          </div>
          <div className="brand-copy">
            <div className="brand-name">Groundwork</div>
            <div className="brand-tag">prospect → signal → draft</div>
          </div>
          <button
            type="button"
            className="mobile-nav-close"
            onClick={() => setMobileNavOpen(false)}
            aria-label="Close navigation menu"
          >
            ✕
          </button>
        </div>

        <nav className="nav">
          <div className="nav-label">Queue</div>
          {NAV.map((item) => (
            <button
              key={item.key}
              className={`nav-item ${filter === item.key && !selectedId ? "is-active" : ""}`}
              onClick={() => {
                setFilter(item.key);
                go(null);
                setMobileNavOpen(false);
              }}
            >
              <span>{item.label}</span>
              <span className="nav-count">{stats ? (stats[item.stat] as number) : 0}</span>
            </button>
          ))}
        </nav>

        <div className="side-section">
          <div className="nav-label">Provider</div>
          <div className="provider-card">
            <div className="provider-row">
              <StatusDot tone={health?.gemini ? "good" : "warn"} />
              <span>{health?.gemini ? "Gemini live" : "Simulated mode"}</span>
            </div>
            <div className="provider-model">{health?.model ?? "—"}</div>
            {health && !health.gemini ? (
              <p className="provider-note">
                Add <code>GEMINI_API_KEY</code> to <code>.env</code> and restart for live research.
                Seeded companies still work from labelled fixtures.
              </p>
            ) : (
              <p className="provider-note">Research is grounded with Google Search.</p>
            )}
          </div>
        </div>

        <div className="side-foot">
          <div className="nav-label">Guardrail</div>
          <p className="side-copy">
            The process never sends. It stops when the evidence is thin, suppresses sensitive
            signals, and waits for a human to approve the draft.
          </p>
          <div className="side-meta">Zamp ASA · PS-3 · 2026</div>
        </div>
      </aside>

      <main className="main">
        <header className="topbar">
          <div className="topbar-title">
            <button
              type="button"
              className="mobile-nav-btn"
              onClick={() => setMobileNavOpen(true)}
              aria-label="Open navigation menu"
              aria-expanded={mobileNavOpen}
            >
              ☰
            </button>
            <h1>{title}</h1>
            {selectedId && detail ? (
              <Chip tone={detail.run?.outcome === "needs_info" ? "neutral" : "warn"}>
                {detail.run?.reviewStatus === "approved"
                  ? "approved"
                  : detail.run?.reviewStatus === "rejected"
                    ? "rejected"
                    : detail.run?.outcome === "needs_info"
                      ? "needs info"
                      : "review"}
              </Chip>
            ) : (
              <span className="muted small">{stats?.total ?? 0} prospects</span>
            )}
          </div>
          <div className="topbar-actions">
            <button
              className="btn"
              onClick={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
              title="Toggle dark mode"
              aria-label="Toggle dark mode"
            >
              {theme === "dark" ? "☀ Light" : "☾ Dark"}
            </button>
            <span className={`mode-chip ${health?.gemini ? "mode-live" : "mode-sim"}`}>
              {health?.gemini ? "GEMINI" : "SIMULATED"}
            </span>
            <button className="btn btn-primary" onClick={() => setNewOpen(true)}>
              + New prospect
            </button>
          </div>
        </header>

        {health && !health.gemini ? (
          <div className="mode-banner">
            <strong>Simulated mode.</strong> Runs use bundled demo fixtures and every source is
            labelled <em>simulated</em>. Set <code>GEMINI_API_KEY</code> in <code>.env</code>, restart,
            and the same pipeline uses Gemini with Google Search grounding.
          </div>
        ) : null}

        <div className="content">
          {loadError && !selectedId ? (
            <div className="banner banner-bad" role="alert" style={{ marginBottom: 16 }}>
              <div>
                <strong>Unable to load workspace data:</strong> {loadError}
              </div>
              <div>
                <button
                  className="btn btn-sm"
                  onClick={() => {
                    setLoading(true);
                    void loadQueue().finally(() => setLoading(false));
                  }}
                >
                  Retry
                </button>
              </div>
            </div>
          ) : null}
          {loading && selectedId ? (
            <div className="center">
              <Spinner size={18} /> Loading workspace…
            </div>
          ) : selectedId ? (
            detail ? (
              <Detail
                detail={detail}
                busy={busy}
                onBack={() => go(null)}
                onRun={() => void startRun(detail.prospect.id)}
                onRefresh={async () => {
                  await loadDetail(detail.prospect.id);
                  await loadQueue();
                }}
                notify={notify}
              />
            ) : (
              <div className="center">
                <Spinner size={16} /> Loading prospect…
              </div>
            )
          ) : (
            <Dashboard
              summaries={summaries}
              stats={stats}
              recent={recent}
              filter={filter}
              loading={loading}
              onFilter={setFilter}
              onSelect={go}
              onNew={() => setNewOpen(true)}
            />
          )}
        </div>
      </main>

      {newOpen ? (
        <NewProspect
          simulated={!health?.gemini}
          onClose={() => setNewOpen(false)}
          onCreated={(prospectId) => {
            go(prospectId);
            void loadQueue();
            notify("Prospect added — run started");
          }}
        />
      ) : null}

      {toast ? (
        <div className={`toast toast-${toast.tone}`} role="status" aria-live="polite">
          <span>{toast.message}</span>
          <button className="iconbtn" onClick={() => setToast(null)} aria-label="Dismiss">
            ✕
          </button>
        </div>
      ) : null}
    </div>
  );
}
