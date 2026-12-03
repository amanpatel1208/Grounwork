export type CheckStatus = "ok" | "warn" | "fail";
export type StageStatus = "pending" | "running" | "ok" | "warn" | "fail" | "skipped";
export type RunStatus = "queued" | "running" | "completed" | "failed";
export type Outcome = "ready_for_review" | "needs_info" | "failed";
export type ReviewStatus = "pending" | "approved" | "rejected";
export type ProviderMode = "gemini" | "simulated";

export interface Check {
  id: string;
  label: string;
  status: CheckStatus;
  detail?: string;
}

export interface Source {
  url: string;
  title: string;
}

export interface Prospect {
  id: string;
  name: string;
  company: string;
  domain: string | null;
  role: string | null;
  linkedinUrl: string | null;
  notes: string | null;
  createdAt: string;
}

export interface Run {
  id: string;
  prospectId: string;
  status: RunStatus;
  outcome: Outcome | null;
  confidence: number;
  provider: ProviderMode | null;
  model: string | null;
  sources: Source[];
  conflicts: string[];
  startedAt: string;
  finishedAt: string | null;
  reviewStatus: ReviewStatus;
  error: { code: string; message: string } | null;
}

export interface Stage {
  id: string;
  runId: string;
  seq: number;
  stage: string;
  label: string;
  status: StageStatus;
  summary: string | null;
  details: { checks?: Check[]; queries?: string[] };
  startedAt: string | null;
  finishedAt: string | null;
  durationMs: number | null;
}

export interface Finding {
  id: string;
  runId: string;
  seq: number;
  title: string;
  detail: string;
  sourceUrl: string;
  sourceTitle: string;
  publishedAt: string | null;
  strength: number;
  sensitivity: "none" | "sensitive";
  selected: boolean;
  claim: string;
  verified: boolean;
  targetedRunId: string | null;
}

export interface Draft {
  id: string;
  runId: string;
  subject: string;
  body: string;
  hook: string;
  status: ReviewStatus;
  unsupported: string[];
  createdAt: string;
  updatedAt: string;
}

export interface ProspectDetail {
  prospect: Prospect;
  runsCount: number;
  fullRunsUsed?: number;
  targetedRunsUsed: number;
  targetedRuns: Array<{
    id: string;
    instruction: string;
    status: string;
    createdAt: string;
    completedAt: string | null;
  }>;
  run: Run | null;
  stages: Stage[];
  findings: Finding[];
  draft: Draft | null;
}

export interface ProspectSummary {
  prospect: Prospect;
  run: Run | null;
  runsCount: number;
  hook: string | null;
}

export interface Stats {
  total: number;
  ready: number;
  approved: number;
  needsInfo: number;
  rejected: number;
  failed: number;
  running: number;
  avgConfidence: number;
}

export interface RecentRun {
  run: Run;
  prospect: Prospect;
}

export interface Health {
  ok: boolean;
  mode: ProviderMode;
  gemini: boolean;
  model: string;
  node: string;
}

export interface DerivedStatus {
  key:
    | "ready"
    | "needs_info"
    | "approved"
    | "rejected"
    | "running"
    | "failed"
    | "not_run";
  label: string;
  tone: "good" | "warn" | "bad" | "info" | "accent" | "neutral";
}
