import React, { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Clock, Shield, User } from "lucide-react";
import { api, formatUtcAndLocal } from "./api";
import { CasesView } from "./components/CasesView";
import { CommandView } from "./components/CommandView";
import { DmaMap } from "./components/DmaMap";
import { InlineInspector } from "./components/InlineInspector";
import { ObservabilityView } from "./components/ObservabilityView";
import { Sidebar, type NavTab } from "./components/Sidebar";
import { UserPortalView } from "./components/UserPortalView";
import {
  ACTIVE_OPERATORS,
  type AuditEntry,
  type CaseRecord,
  type ChaosState,
  type CrewRecord,
  type CriticalSite,
  type HealthResponse,
  type LandmarkRecord,
  type PanelMode,
  type PrioritiesResponse,
  type PriorityDetailResponse,
  type QuarantineRow,
  type RecentReportItem,
  type ReportCluster,
  type ScenarioState,
} from "./types";

const VIEW_TITLE: Record<NavTab, { title: string; subtitle: string }> = {
  queue: {
    title: "DMA Leak Investigation Queue",
    subtitle: "Multi-role AI fusion with grounded English & Bangla evidence",
  },
  map: {
    title: "Interactive Dhaka DMA Geo Map",
    subtitle:
      "Risk-colored polygons, critical hospitals/clinics/schools & deduplicated citizen report clusters",
  },
  cases: {
    title: "Human-Owned Cases & Immutable Audit Trail",
    subtitle:
      "Shift-constrained crew assignment, full lifecycle tracking & JSON/CSV audit exports",
  },
  observability: {
    title: "Live Observability, Quarantine & Load-Test",
    subtitle:
      "Component /health, Prometheus /metrics, PII-redacted logs & 3,600-request benchmark",
  },
};

const LiveClockPill: React.FC = () => {
  const [now, setNow] = useState<Date>(() => new Date());

  useEffect(() => {
    const id = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(id);
  }, []);

  const formatted = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Dhaka",
    weekday: "short",
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  }).format(now);

  return (
    <span
      title="Real-time Bangladesh Standard Time (Asia/Dhaka, UTC+6)"
      className="inline-flex items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50/80 px-3 py-1 font-mono text-[11px] font-medium tabular-nums text-emerald-900"
    >
      <span className="h-2 w-2 animate-pulse rounded-full bg-emerald-500" />
      <span>{formatted} BST</span>
    </span>
  );
};

export default function App() {
  const [panelMode, setPanelMode] = useState<PanelMode>("controller");
  const [activeTab, setActiveTab] = useState<NavTab>("queue");
  const [operator, setOperator] = useState("coord_rahim");
  const [lastControllerActor, setLastControllerActor] = useState("coord_rahim");
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState<{ kind: "ok" | "err"; msg: string } | null>(
    null
  );

  const [priorities, setPriorities] = useState<PrioritiesResponse | null>(null);
  const [geoDmas, setGeoDmas] = useState<any>(null);
  const [criticalSites, setCriticalSites] = useState<CriticalSite[]>([]);
  const [landmarks, setLandmarks] = useState<LandmarkRecord[]>([]);
  const [crews, setCrews] = useState<CrewRecord[]>([]);
  const [clusters, setClusters] = useState<ReportCluster[]>([]);
  const [recentReports, setRecentReports] = useState<RecentReportItem[]>([]);
  const [cases, setCases] = useState<CaseRecord[]>([]);
  const [audit, setAudit] = useState<AuditEntry[]>([]);
  const [scenarioState, setScenarioState] = useState<ScenarioState | null>(null);
  const [chaos, setChaos] = useState<ChaosState | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [obsSummary, setObsSummary] = useState<any>(null);
  const [obsLogs, setObsLogs] = useState<any[]>([]);
  const [quarantine, setQuarantine] = useState<QuarantineRow[]>([]);
  const [loadTest, setLoadTest] = useState<any>(null);
  const [validation, setValidation] = useState<any>(null);

  const [selectedDmaId, setSelectedDmaId] = useState<string>("DMA-GUL-014");
  const [detail, setDetail] = useState<PriorityDetailResponse | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const showToast = useCallback((kind: "ok" | "err", msg: string) => {
    setToast({ kind, msg });
    window.setTimeout(() => {
      setToast((cur) => (cur?.msg === msg ? null : cur));
    }, 4500);
  }, []);

  const refreshAll = useCallback(async () => {
    try {
      const [
        pRes,
        gRes,
        sRes,
        crRes,
        clRes,
        csRes,
        auRes,
        scRes,
        chRes,
        hRes,
        sumRes,
        logRes,
        qRes,
        ltRes,
        valRes,
        repRes,
        lmRes,
      ] = await Promise.all([
        api.getPriorities(),
        api.getGeoDmas(),
        api.getCriticalSites(),
        api.getCrews(),
        api.getReportClusters(),
        api.getCases(),
        api.getAudit(150),
        api.getScenarioState(),
        api.getChaos(),
        api.getHealth(),
        api.getObsSummary(),
        api.getObsLogs(80),
        api.getQuarantine(),
        api.getLoadTestLatest(),
        api.getValidationLatest(),
        api.getRecentReports(60),
        api.getLandmarks(),
      ]);

      setPriorities(pRes);
      if (!gRes.degraded_read_only) setGeoDmas(gRes);
      if (!sRes.degraded_read_only) setCriticalSites(sRes.sites);
      if (!lmRes.degraded_read_only) setLandmarks(lmRes.landmarks);
      setCrews((prev) =>
        !crRes.degraded_read_only || prev.length === 0 ? crRes.crews : prev
      );
      if (!clRes.degraded_read_only) setClusters(clRes.clusters);
      if (!csRes.degraded_read_only) setCases(csRes.cases);
      if (!auRes.degraded_read_only) setAudit(auRes.entries);
      setScenarioState(scRes);
      setChaos(chRes);
      setHealth(hRes);
      setObsSummary(sumRes);
      setObsLogs(logRes.logs);
      if (!qRes.degraded_read_only) setQuarantine(qRes.items);
      setLoadTest(ltRes);
      setValidation(valRes);
      if (!repRes.degraded_read_only) setRecentReports(repRes.reports);
    } catch (err: any) {
      showToast("err", `Refresh failed: ${err?.message ?? err}`);
    }
  }, [showToast]);

  const loadDetail = useCallback(
    async (dmaId: string) => {
      setDetailLoading(true);
      try {
        const d = await api.getPriorityDetail(dmaId);
        setDetail(d);
      } catch (err: any) {
        showToast("err", `Detail failed: ${err?.message ?? err}`);
      } finally {
        setDetailLoading(false);
      }
    },
    [showToast]
  );

  useEffect(() => {
    refreshAll();
    const timer = window.setInterval(refreshAll, 5000);
    return () => window.clearInterval(timer);
  }, [refreshAll]);

  useEffect(() => {
    if (selectedDmaId) {
      loadDetail(selectedDmaId);
    }
  }, [selectedDmaId, priorities?.state_version, loadDetail]);

  const handleReplay = async (name: string) => {
    setBusy(true);
    try {
      const res = await api.replayScenario(name, operator);
      await refreshAll();
      // Auto-focus the hero DMA for the replayed scenario for instant clarity.
      const focusMap: Record<string, string> = {
        a: "DMA-JTR-002",
        b: "DMA-DHN-003",
        c: "DMA-GUL-014",
        bc: "DMA-DHN-003",
        d: "DMA-MDP-007",
        e: "DMA-GUL-014",
        reset: "DMA-GUL-014",
      };
      const nextFocus = focusMap[name] ?? selectedDmaId;
      setSelectedDmaId(nextFocus);
      await loadDetail(nextFocus);
      if (name === "invalid") setActiveTab("observability");
      showToast("ok", res.description || `Replayed ${name.toUpperCase()}`);
    } catch (err: any) {
      showToast("err", err?.message ?? String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleToggleModelDown = async () => {
    setBusy(true);
    try {
      const next = !(chaos?.model_service_down ?? false);
      await api.setModelServiceDown(next);
      await refreshAll();
      await loadDetail(selectedDmaId);
      showToast(
        "ok",
        next
          ? "Model service unavailable → deterministic fallback active"
          : "Model service restored"
      );
    } catch (err: any) {
      showToast("err", err?.message ?? String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleToggleRole = async (role: string) => {
    setBusy(true);
    try {
      const isOff = (chaos?.disabled_roles ?? []).includes(role);
      await api.setRoleDisabled(role, !isOff);
      await refreshAll();
      await loadDetail(selectedDmaId);
      showToast(
        "ok",
        !isOff
          ? `Disabled '${role}' — weights re-normalized`
          : `Re-enabled '${role}'`
      );
    } catch (err: any) {
      showToast("err", err?.message ?? String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleToggleDbFail = async () => {
    setBusy(true);
    try {
      const next = !(chaos?.db_fail ?? false);
      await api.setDbFail(next);
      await refreshAll();
      showToast(
        "ok",
        next
          ? "DB outage simulated — serving cached read-only snapshot"
          : "Database connectivity restored"
      );
    } catch (err: any) {
      showToast("err", err?.message ?? String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleOpenCaseFromInspector = async (
    dmaId: string,
    pattern: string,
    nextStep: string,
    rank: number
  ) => {
    try {
      const created = await api.createCase(
        {
          dma_id: dmaId,
          pattern,
          next_step: nextStep,
          rank_at_open: rank,
          notes: `Opened from rank #${rank} (${pattern})`,
        },
        operator
      );
      await refreshAll();
      setActiveTab("cases");
      showToast("ok", `Opened ${created.case_id} for ${dmaId}`);
    } catch (err: any) {
      showToast("err", err?.message ?? String(err));
    }
  };

  const handleCreateCase = async (dmaId: string, notes: string) => {
    const item = priorities?.items.find((i) => i.dma_id === dmaId);
    try {
      const created = await api.createCase(
        {
          dma_id: dmaId,
          pattern: item?.pattern,
          next_step: item?.safe_next_step,
          rank_at_open: item?.rank,
          notes: notes || undefined,
        },
        operator
      );
      await refreshAll();
      showToast("ok", `Opened ${created.case_id} for ${dmaId}`);
    } catch (err: any) {
      showToast("err", err?.message ?? String(err));
    }
  };

  const handleAssign = async (
    caseId: string,
    crewId: string,
    note: string,
    overrideReason?: string
  ) => {
    try {
      await api.assignCase(
        caseId,
        {
          crew_id: crewId,
          note: note || undefined,
          override_reason: overrideReason,
        },
        operator
      );
      await refreshAll();
      showToast("ok", `Assigned ${caseId} to ${crewId}`);
    } catch (err: any) {
      showToast("err", err?.message ?? String(err));
    }
  };

  const handleTransition = async (
    caseId: string,
    action: "acknowledge" | "investigate" | "escalate" | "close",
    note: string,
    resolutionCode?: string
  ) => {
    try {
      await api.transitionCase(
        caseId,
        action,
        { note: note || undefined, resolution_code: resolutionCode },
        operator
      );
      await refreshAll();
      showToast("ok", `${caseId} → ${action}`);
    } catch (err: any) {
      showToast("err", err?.message ?? String(err));
    }
  };

  const handleUploadCsv = async (file: File) => {
    try {
      const res = await api.uploadIngestCsv(file);
      await refreshAll();
      showToast(
        "ok",
        `Ingested ${file.name}: ${res.accepted} accepted, ${res.rejected} quarantined`
      );
    } catch (err: any) {
      showToast("err", err?.message ?? String(err));
    }
  };

  const handleOperatorChange = (nextOp: string) => {
    setOperator(nextOp);
    const meta = ACTIVE_OPERATORS.find((a) => a.id === nextOp);
    if (meta?.panel === "user") {
      setPanelMode("user");
    } else {
      setLastControllerActor(nextOp);
      setPanelMode("controller");
    }
  };

  const handlePanelModeChange = (nextMode: PanelMode) => {
    setPanelMode(nextMode);
    if (nextMode === "user") {
      setOperator("User_Muntasirul");
    } else {
      const currentMeta = ACTIVE_OPERATORS.find((a) => a.id === operator);
      if (currentMeta?.panel === "user") {
        setOperator(lastControllerActor || "coord_rahim");
      }
    }
  };

  const handleSubmitCitizenReport = async (payload: {
    text: string;
    channel: string;
    landmark: string | null;
    dma_id_hint: string | null;
    lat: number | null;
    lon: number | null;
  }) => {
    try {
      const res = await api.submitCitizenReport(payload, operator);
      await refreshAll();
      const targetDma = res.nlp?.location?.resolved_dma_id;
      if (targetDma) {
        setSelectedDmaId(targetDma);
        await loadDetail(targetDma);
      }
      showToast(
        "ok",
        `Submitted ${res.report_id} (${res.nlp.intents.join(", ")}) as ${res.submitted_by}`
      );
      return res;
    } catch (err: any) {
      showToast("err", err?.message ?? String(err));
      throw err;
    }
  };

  const handleInspectInController = (dmaId?: string | null) => {
    handlePanelModeChange("controller");
    setActiveTab("queue");
    if (dmaId) {
      setSelectedDmaId(dmaId);
      loadDetail(dmaId);
    }
  };

  const readOnly = Boolean(priorities?.degraded_read_only || chaos?.db_fail);
  const openCaseCount = cases.filter((c) => c.status !== "closed").length;
  const userReportCount = recentReports.filter(
    (r) => r.source === "user_portal"
  ).length;
  const degradedDmas = priorities?.degraded_dmas ?? [];
  const disabledRoles = chaos?.disabled_roles ?? [];
  const hdr =
    panelMode === "user"
      ? {
          title: "Dhaka Citizen Water Complaint Portal",
          subtitle:
            "Report water outages, low pressure, pipe leaks, or waterlogging in বাংলা, Banglish, or English",
        }
      : VIEW_TITLE[activeTab];

  return (
    <div className="flex min-h-screen flex-col bg-[#F8FAFC] text-slate-900 lg:flex-row">
      {/* Left Sidebar (Civic Daylight) */}
      <Sidebar
        panelMode={panelMode}
        onPanelModeChange={handlePanelModeChange}
        activeTab={activeTab}
        onTabChange={setActiveTab}
        operator={operator}
        onOperatorChange={handleOperatorChange}
        priorities={priorities}
        scenarioState={scenarioState}
        chaos={chaos}
        busy={busy}
        onReplay={handleReplay}
        onToggleModelDown={handleToggleModelDown}
        onToggleRole={handleToggleRole}
        onToggleDbFail={handleToggleDbFail}
        openCaseCount={openCaseCount}
        userReportCount={userReportCount}
      />

      {/* Main Content Area */}
      <div className="min-w-0 flex-1">
        {/* Clean Light Workspace Header */}
        <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/95 px-5 py-3.5 backdrop-blur">
          <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-3">
            <div>
              <h1 className="text-base font-bold tracking-tight text-slate-900 sm:text-lg">
                {hdr.title}
              </h1>
              <p className="text-xs text-slate-500">{hdr.subtitle}</p>
            </div>

            <div className="flex flex-wrap items-center gap-2 text-xs">
              <button
                type="button"
                onClick={() =>
                  handlePanelModeChange(
                    panelMode === "user" ? "controller" : "user"
                  )
                }
                className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-[11px] font-semibold transition ${
                  panelMode === "user"
                    ? "border-sky-300 bg-sky-50 text-sky-800 hover:bg-sky-100"
                    : "border-emerald-300 bg-emerald-50 text-emerald-800 hover:bg-emerald-100"
                }`}
              >
                {panelMode === "user" ? (
                  <>
                    <Shield className="h-3.5 w-3.5" />
                    Switch to Controller
                  </>
                ) : (
                  <>
                    <User className="h-3.5 w-3.5" />
                    Switch to User Panel
                  </>
                )}
              </button>
              <LiveClockPill />
              <span
                title="Dataset simulated operational clock (as_of) used for SLA, shift windows & Scenario C lag"
                className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50 px-3 py-1 font-mono text-[11px] tabular-nums text-slate-700"
              >
                <Clock className="h-3.5 w-3.5 text-sky-600" />
                <span className="font-semibold text-slate-500">Sim:</span>
                {formatUtcAndLocal(priorities?.as_of)}
              </span>
              {scenarioState && scenarioState.applied_scenarios.length > 0 && (
                <span className="rounded-full border border-amber-200 bg-amber-50 px-2.5 py-1 font-mono text-[11px] font-semibold text-amber-800">
                  Active:{" "}
                  {scenarioState.applied_scenarios
                    .map((s) => s.toUpperCase())
                    .join(", ")}
                </span>
              )}
            </div>
          </div>

          {/* Contextual Resilience Banners (Shown Only When Triggered) */}
          {(priorities?.degraded_read_only ||
            priorities?.fallback_active ||
            degradedDmas.length > 0 ||
            disabledRoles.length > 0) && (
            <div className="mx-auto mt-2.5 flex max-w-[1440px] flex-wrap gap-2 text-xs">
              {priorities?.degraded_read_only && (
                <div className="flex items-center gap-1.5 rounded-lg border border-rose-300 bg-rose-50 px-3 py-1.5 text-rose-900">
                  <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-rose-600" />
                  <strong>DB Read-Only Snapshot:</strong> Serving last-good cached
                  rankings; write endpoints return HTTP 503.
                </div>
              )}
              {priorities?.fallback_active && (
                <div className="flex items-center gap-1.5 rounded-lg border border-amber-300 bg-amber-50 px-3 py-1.5 text-amber-950">
                  <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-600" />
                  <strong>Fallback Ranker Active:</strong> Deterministic rules
                  engaged; confidence capped ≤ 50%, manual review required.
                </div>
              )}
              {degradedDmas.length > 0 && (
                <div className="flex items-center gap-1.5 rounded-lg border border-amber-300 bg-amber-50 px-3 py-1.5 text-amber-950">
                  <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-600" />
                  <strong>Degraded Telemetry:</strong> Stale/offline pressure
                  feeds on{" "}
                  <span className="font-mono font-bold">
                    {degradedDmas.join(", ")}
                  </span>{" "}
                  — last readings preserved, confidence capped.
                </div>
              )}
              {disabledRoles.length > 0 && (
                <div className="flex items-center gap-1.5 rounded-lg border border-purple-300 bg-purple-50 px-3 py-1.5 text-purple-950">
                  <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-purple-600" />
                  <strong>Intelligence Role Gap:</strong>{" "}
                  <span className="font-mono font-bold">
                    {disabledRoles.join(", ")}
                  </span>{" "}
                  disabled — weights re-normalized across active roles.
                </div>
              )}
            </div>
          )}
        </header>

        {/* Active View Content */}
        <main className="mx-auto max-w-[1440px] p-5">
          {panelMode === "user" ? (
            <UserPortalView
              operator={operator}
              items={priorities?.items ?? []}
              geoDmas={geoDmas}
              landmarks={landmarks}
              criticalSites={criticalSites}
              recentReports={recentReports}
              readOnly={readOnly}
              onSubmitReport={handleSubmitCitizenReport}
              onInspectInController={handleInspectInController}
            />
          ) : (
            <>
              {activeTab === "queue" && (
                <CommandView
                  priorities={priorities}
                  crews={crews}
                  clusters={clusters}
                  recentReports={recentReports}
                  selectedDmaId={selectedDmaId}
                  onSelectDma={setSelectedDmaId}
                  detail={detail}
                  detailLoading={detailLoading}
                  onOpenCase={handleOpenCaseFromInspector}
                  readOnly={readOnly}
                />
              )}

              {activeTab === "map" && (
                <div className="grid grid-cols-1 items-start gap-4 xl:grid-cols-12">
                  <div className="xl:col-span-7">
                    <DmaMap
                      geoDmas={geoDmas}
                      criticalSites={criticalSites}
                      clusters={clusters}
                      selectedDmaId={selectedDmaId}
                      onSelectDma={setSelectedDmaId}
                    />
                  </div>
                  <div className="xl:col-span-5">
                    <InlineInspector
                      detail={detail}
                      loading={detailLoading}
                      recentReports={recentReports}
                      onOpenCase={handleOpenCaseFromInspector}
                      readOnly={readOnly}
                    />
                  </div>
                </div>
              )}

              {activeTab === "cases" && (
                <CasesView
                  cases={cases}
                  crews={crews}
                  audit={audit}
                  priorities={priorities?.items ?? []}
                  readOnly={readOnly}
                  onCreateCase={handleCreateCase}
                  onAssign={handleAssign}
                  onTransition={handleTransition}
                />
              )}

              {activeTab === "observability" && (
                <ObservabilityView
                  health={health}
                  summary={obsSummary}
                  logs={obsLogs}
                  quarantine={quarantine}
                  loadTest={loadTest}
                  validation={validation}
                  readOnly={readOnly}
                  onUploadCsv={handleUploadCsv}
                />
              )}
            </>
          )}
        </main>
      </div>

      {/* Clean Auto-Dismiss Toast */}
      {toast && (
        <div className="fixed bottom-4 right-4 z-50 max-w-md">
          <div
            className={`rounded-xl border px-4 py-2.5 text-xs font-medium shadow-lg ${
              toast.kind === "ok"
                ? "border-emerald-200 bg-white text-emerald-800"
                : "border-rose-300 bg-rose-50 text-rose-900"
            }`}
          >
            {toast.msg}
          </div>
        </div>
      )}
    </div>
  );
}
