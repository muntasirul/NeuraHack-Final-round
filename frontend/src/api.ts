import type {
  AuditEntry,
  CaseRecord,
  ChaosState,
  CrewRecord,
  CriticalSite,
  HealthResponse,
  LandmarkRecord,
  PrioritiesResponse,
  PriorityDetailResponse,
  QuarantineRow,
  RecentReportItem,
  ReportCluster,
  ScenarioState,
  UserReportSubmissionResponse,
} from "./types";

async function req<T>(
  path: string,
  options: RequestInit = {},
  operator?: string
): Promise<T> {
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string>),
  };
  if (!(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  if (operator) {
    headers["X-Operator"] = operator;
  }
  const res = await fetch(path, { ...options, headers });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const err = await res.json();
      detail = err.detail || JSON.stringify(err);
    } catch {
      // ignore parse failure
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getPriorities: () => req<PrioritiesResponse>("/api/v1/priorities"),
  getPriorityDetail: (dmaId: string) =>
    req<PriorityDetailResponse>(`/api/v1/priorities/${encodeURIComponent(dmaId)}`),
  getGeoDmas: () => req<any>("/api/v1/geo/dmas"),
  getCriticalSites: () =>
    req<{ degraded_read_only: boolean; sites: CriticalSite[] }>("/api/v1/critical-sites"),
  getLandmarks: () =>
    req<{ degraded_read_only: boolean; landmarks: LandmarkRecord[] }>("/api/v1/landmarks"),
  getCrews: () =>
    req<{ as_of: string; degraded_read_only: boolean; crews: CrewRecord[] }>("/api/v1/crews"),
  getReportClusters: () =>
    req<{ degraded_read_only: boolean; clusters: ReportCluster[]; reports: any[] }>(
      "/api/v1/reports/clusters"
    ),
  getRecentReports: (limit = 50) =>
    req<{
      degraded_read_only: boolean;
      as_of: string | null;
      reports: RecentReportItem[];
    }>(`/api/v1/reports/recent?limit=${limit}`),
  submitCitizenReport: (
    payload: {
      text: string;
      channel?: string;
      language?: string;
      landmark?: string | null;
      dma_id_hint?: string | null;
      lat?: number | null;
      lon?: number | null;
    },
    operator: string
  ) =>
    req<UserReportSubmissionResponse>(
      "/api/v1/reports",
      { method: "POST", body: JSON.stringify(payload) },
      operator
    ),

  getCases: () =>
    req<{ degraded_read_only: boolean; cases: CaseRecord[] }>("/api/v1/cases"),
  createCase: (
    payload: {
      dma_id: string;
      wo_id?: string | null;
      pattern?: string | null;
      next_step?: string | null;
      rank_at_open?: number | null;
      notes?: string;
    },
    operator: string
  ) =>
    req<CaseRecord>(
      "/api/v1/cases",
      { method: "POST", body: JSON.stringify(payload) },
      operator
    ),
  assignCase: (
    caseId: string,
    payload: { crew_id: string; note?: string; override_reason?: string },
    operator: string
  ) =>
    req<CaseRecord>(
      `/api/v1/cases/${encodeURIComponent(caseId)}/assign`,
      { method: "POST", body: JSON.stringify(payload) },
      operator
    ),
  transitionCase: (
    caseId: string,
    action: "acknowledge" | "investigate" | "escalate" | "close",
    payload: { note?: string; resolution_code?: string },
    operator: string
  ) =>
    req<CaseRecord>(
      `/api/v1/cases/${encodeURIComponent(caseId)}/${action}`,
      { method: "POST", body: JSON.stringify(payload) },
      operator
    ),
  getAudit: (limit = 150) =>
    req<{ degraded_read_only: boolean; entries: AuditEntry[] }>(
      `/api/v1/audit?limit=${limit}`
    ),

  replayScenario: (name: string, operator: string) =>
    req<any>(
      `/api/v1/scenarios/${encodeURIComponent(name)}/replay`,
      { method: "POST" },
      operator
    ),
  getScenarioState: () => req<ScenarioState>("/api/v1/scenarios/state"),

  getChaos: () => req<ChaosState>("/api/v1/chaos"),
  setModelServiceDown: (down: boolean) =>
    req<ChaosState>("/api/v1/chaos/model-service", {
      method: "POST",
      body: JSON.stringify({ down }),
    }),
  setRoleDisabled: (role: string, disabled: boolean) =>
    req<ChaosState>("/api/v1/chaos/role", {
      method: "POST",
      body: JSON.stringify({ role, disabled }),
    }),
  setDbFail: (fail: boolean) =>
    req<ChaosState>("/api/v1/chaos/db", {
      method: "POST",
      body: JSON.stringify({ fail }),
    }),

  getHealth: () => req<HealthResponse>("/api/v1/health"),
  getObsSummary: () => req<any>("/api/v1/observability/summary"),
  getObsLogs: (limit = 80) =>
    req<{ logs: any[] }>(`/api/v1/observability/logs?limit=${limit}`),
  getQuarantine: () =>
    req<{ degraded_read_only: boolean; count: number; items: QuarantineRow[] }>(
      "/api/v1/ingest/quarantine"
    ),
  getLoadTestLatest: () => req<any>("/api/v1/loadtest/latest"),
  getValidationLatest: () => req<any>("/api/v1/validation/latest"),
  previewNlp: (
    text: string,
    opts?: {
      landmark?: string;
      dma_id_hint?: string;
      lat?: number | null;
      lon?: number | null;
    }
  ) =>
    req<any>("/api/v1/nlp/preview", {
      method: "POST",
      body: JSON.stringify({
        text,
        landmark: opts?.landmark || undefined,
        dma_id_hint: opts?.dma_id_hint || undefined,
        lat: opts?.lat ?? undefined,
        lon: opts?.lon ?? undefined,
      }),
    }),
  uploadIngestCsv: (file: File, entity = "dma_metrics", source = "api") => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("entity", entity);
    fd.append("source", source);
    return req<any>("/api/v1/ingest/file", { method: "POST", body: fd });
  },
};

export function formatUtcAndLocal(ts: string | null | undefined): string {
  if (!ts) return "—";
  try {
    const d = new Date(ts);
    const utcStr = d.toISOString().slice(0, 16).replace("T", " ") + "Z";
    const bd = new Date(d.getTime() + 6 * 3600 * 1000);
    const bdStr = bd.toISOString().slice(11, 16) + " BST";
    return `${utcStr} (${bdStr})`;
  } catch {
    return ts;
  }
}
