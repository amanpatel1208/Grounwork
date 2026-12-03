import type {
  Draft,
  Health,
  ProspectDetail,
  ProspectSummary,
  RecentRun,
  Run,
  Stats
} from "./types.ts";

export class ApiError extends Error {
  code: string;
  status: number;

  constructor(message: string, code: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: { "content-type": "application/json", ...(init?.headers ?? {}) }
  });
  if (!response.ok) {
    let message = `${response.status} ${response.statusText}`;
    let code = String(response.status);
    try {
      const body = (await response.json()) as { error?: { code?: string; message?: string } };
      if (body?.error?.message) message = body.error.message;
      if (body?.error?.code) code = body.error.code;
    } catch {
      /* ignore */
    }
    throw new ApiError(message, code, response.status);
  }
  return (await response.json()) as T;
}

export const api = {
  health: () => request<Health>("/api/health"),

  list: () => request<{ prospects: ProspectSummary[]; stats: Stats }>("/api/prospects"),

  stats: () => request<Stats>("/api/stats"),

  detail: (id: string) => request<ProspectDetail>(`/api/prospects/${id}`),

  create: (input: {
    name: string;
    company: string;
    role?: string;
    domain?: string;
    linkedinUrl?: string;
    notes?: string;
  }) =>
    request<{ prospectId: string; runId: string }>("/api/prospects", {
      method: "POST",
      body: JSON.stringify(input)
    }),

  run: (prospectId: string) =>
    request<{ runId: string }>(`/api/prospects/${prospectId}/run`, { method: "POST" }),

  postTargetedResearch: (prospectId: string, instruction: string) =>
    request<{ targetedRunId: string }>(`/api/prospects/${prospectId}/targeted-research`, {
      method: "POST",
      body: JSON.stringify({ instruction })
    }),

  runDetail: (runId: string) =>
    request<{ run: Run; stages: ProspectDetail["stages"]; findings: ProspectDetail["findings"]; draft: Draft | null }>(
      `/api/runs/${runId}`
    ),

  recent: (limit = 8) => request<{ runs: RecentRun[] }>(`/api/runs?limit=${limit}`),

  patchDraft: (draftId: string, patch: { subject?: string; body?: string; status?: string }) =>
    request<{ draft: Draft; run: Run }>(`/api/drafts/${draftId}`, {
      method: "PATCH",
      body: JSON.stringify(patch)
    }),

  review: (runId: string, status: "approved" | "rejected") =>
    request<{ run: Run; draft: Draft | null }>(`/api/runs/${runId}/review`, {
      method: "POST",
      body: JSON.stringify({ status })
    })
};
