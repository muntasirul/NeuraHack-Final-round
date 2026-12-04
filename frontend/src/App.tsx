import React, { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import { CommandView } from "./components/CommandView";
import { ControlBar } from "./components/ControlBar";
import { InspectionDrawer } from "./components/InspectionDrawer";
import { CasesView } from "./components/CasesView";
import { ObservabilityView } from "./components/ObservabilityView";
import type {
  AuditEntry,
  CaseRecord,
  ChaosState,
  CrewRecord,
  CriticalSite,
  HealthResponse,
  PrioritiesResponse,
  PriorityDetailResponse,
  QuarantineRow,
  ReportCluster,
  ScenarioState,
} from "./types";

export default function App() {
  const [activeTab, setActiveTab] = useState<"command" | "cases" | "observability">("command");
  const [operator, setOperator] = useState("coord_rahim");
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState<{ kind: "ok" | "err"; msg: string } | null>(null);

  const [priorities, setPriorities] = useState<PrioritiesResponse | null>(null);
  const [geoDmas, setGeoDmas] = useState<any>(null);
  const [criticalSites, setCriticalSites] = useState<CriticalSite[]>([]);
  const [crews, setCrews] = useState<CrewRecord[]>([]);
  const [clusters, setClusters] = useState<ReportCluster[]>([]);
  const [cases, setCases] = useState<CaseRecord[]>([]);
  const [audit, setAudit] = useState<AuditEntry[]>([]);
  const [scenarioState, setScenarioState] = useState<ScenarioState | null>(null);
  const [chaos, setChaos] = useState<ChaosState | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [obsSummary, setObsSummary] = useState<any>(null);
  const [obsLogs, setObsLogs] = useState<any[]>([]);
  const [quarantine, setQuarantine] = useState<QuarantineRow[]>([]);
  const [loadTest, setLoadTest] = useState<any>(null);

  const [selectedDmaId, setSelectedDmaId] = useState<string | null>(null);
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
      ]);

      setPriorities(pRes);
      if (!gRes.degraded_read_only) setGeoDmas(gRes);
      if (!sRes.degraded_read_only) setCriticalSites(sRes.sites);
      setCrews(crRes.crews);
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
    } catch (err: any) {
      showToast("err", `Refresh failed: ${err?.message ?? err}`);
    }
  }, [showToast]);

  const loadDetail = useCallback(async (dmaId: string) => {
    setDetailLoading(true);
    try {
      const d = await api.getPriorityDetail(dmaId);
      setDetail(d);
    } catch (err: any) {
      showToast("err", `Detail failed: ${err?.message ?? err}`);
    } finally {
      setDetailLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    refreshAll();
    const timer = window.setInterval(refreshAll, 5000);
    return () => window.clearInterval(timer);
  }, [refreshAll]);

  useEffect(() => {
    if (selectedDmaId) {
      loadDetail(selectedDmaId);
    } else {
      setDetail(null);
    }
  }, [selectedDmaId, priorities?.state_version, loadDetail]);

  const handleReplay = async (name: string) => {
    setBusy(true);
    try {
      const res = await api.replayScenario(name, operator);
      await refreshAll();
      if (selectedDmaId) await loadDetail(selectedDmaId);
      showToast("ok", res.description || `Replayed scenario ${name.toUpperCase()}`);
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
      showToast(
        "ok",
        next ? "Model service disabled → deterministic fallback active" : "Model service restored"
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
      showToast(
        "ok",
        !isOff
          ? `Disabled role '${role}' — weights re-normalized`
          : `Re-enabled role '${role}'`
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
          ? "Simulated DB outage active — serving cached read-only snapshot"
          : "Database connectivity restored"
      );
    } catch (err: any) {
      showToast("err", err?.message ?? String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleOpenCaseFromDrawer = async (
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
          notes: `Opened from priority rank #${rank} (${pattern})`,
        },
        operator
      );
      await refreshAll();
      setSelectedDmaId(null);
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
        { crew_id: crewId, note: note || undefined, override_reason: overrideReason },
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

  const readOnly = Boolean(priorities?.degraded_read_only || chaos?.db_fail);
  const openCaseCount = cases.filter((c) => c.status !== "closed").length;

  return (
    <div className="min-h-screen bg-[#0B1120] text-slate-100">
      <ControlBar
        activeTab={activeTab}
        onTabChange={setActiveTab}
        operator={operator}
        onOperatorChange={setOperator}
        priorities={priorities}
        scenarioState={scenarioState}
        chaos={chaos}
        busy={busy}
        onReplay={handleReplay}
        onToggleModelDown={handleToggleModelDown}
        onToggleRole={handleToggleRole}
        onToggleDbFail={handleToggleDbFail}
        openCaseCount={openCaseCount}
      />

      {toast && (
        <div className="fixed bottom-4 right-4 z-50 max-w-md">
          <div
            className={`rounded-lg border px-4 py-2.5 text-xs font-medium shadow-xl ${
              toast.kind === "ok"
                ? "border-emerald-500/50 bg-slate-900 text-emerald-200"
                : "border-rose-500/60 bg-rose-950 text-rose-100"
            }`}
          >
            {toast.msg}
          </div>
        </div>
      )}

      <main className="mx-auto max-w-[1680px] p-4">
        {activeTab === "command" && (
          <CommandView
            priorities={priorities}
            crews={crews}
            geoDmas={geoDmas}
            criticalSites={criticalSites}
            clusters={clusters}
            selectedDmaId={selectedDmaId}
            onSelectDma={setSelectedDmaId}
            openCaseCount={openCaseCount}
          />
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
            readOnly={readOnly}
            onUploadCsv={handleUploadCsv}
          />
        )}
      </main>

      <InspectionDrawer
        detail={detail}
        loading={detailLoading}
        onClose={() => setSelectedDmaId(null)}
        onOpenCase={handleOpenCaseFromDrawer}
        readOnly={readOnly}
      />
    </div>
  );
}
