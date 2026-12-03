import type { DerivedStatus, Run } from "../types.ts";

export function clamp(text: string, max = 150): string {
  const clean = text.replace(/\s+/g, " ").trim();
  return clean.length > max ? `${clean.slice(0, max - 1)}…` : clean;
}

export function timeAgo(iso: string | null | undefined): string {
  if (!iso) return "never";
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return "unknown";
  const seconds = Math.max(0, Math.round((Date.now() - then) / 1000));
  if (seconds < 8) return "just now";
  if (seconds < 60) return `${seconds}s ago`;
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.round(hours / 24);
  if (days < 30) return `${days}d ago`;
  return new Date(iso).toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

export function formatDate(iso: string | null): string {
  if (!iso) return "undated";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "undated";
  return date.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

export function duration(ms: number | null): string {
  if (ms === null) return "—";
  return ms < 1000 ? `${ms}ms` : `${(ms / 1000).toFixed(1)}s`;
}

export function wordCount(text: string): number {
  return text.trim().split(/\s+/).filter(Boolean).length;
}

export function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
}

export function hostOf(url: string): string {
  try {
    return new URL(url).host.replace(/^www\./, "");
  } catch {
    return url;
  }
}

export function derivedStatus(run: Run | null): DerivedStatus {
  if (!run) return { key: "not_run", label: "Not run", tone: "neutral" };
  if (run.status === "queued" || run.status === "running") {
    return { key: "running", label: "Running", tone: "info" };
  }
  if (run.status === "failed") return { key: "failed", label: "Failed", tone: "bad" };
  if (run.reviewStatus === "approved") return { key: "approved", label: "Approved", tone: "good" };
  if (run.reviewStatus === "rejected") return { key: "rejected", label: "Rejected", tone: "bad" };
  if (run.outcome === "needs_info") return { key: "needs_info", label: "Needs info", tone: "neutral" };
  return { key: "ready", label: "Needs review", tone: "warn" };
}

export function confidenceTone(value: number): "low" | "mid" | "high" {
  if (value < 0.45) return "low";
  if (value < 0.7) return "mid";
  return "high";
}
