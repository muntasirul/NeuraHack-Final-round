import React from "react";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  ChevronRight,
  ClipboardCheck,
  Radio,
  ShieldCheck,
  Users,
  Wrench,
} from "lucide-react";
import type {
  CrewRecord,
  CriticalSite,
  PrioritiesResponse,
  PriorityItem,
  ReportCluster,
} from "../types";
import { DmaMap } from "./DmaMap";

interface Props {
  priorities: PrioritiesResponse | null;
  crews: CrewRecord[];
  geoDmas: any;
  criticalSites: CriticalSite[];
  clusters: ReportCluster[];
  selectedDmaId: string | null;
  onSelectDma: (dmaId: string) => void;
  openCaseCount: number;
}

const PATTERN_BADGE: Record<string, { label: string; cls: string }> = {
  night_flow_leak_with_reports: {
    label: "Leak + Reports",
    cls: "bg-red-500/20 text-red-200 ring-1 ring-red-500/45",
  },
  night_flow_leak_unverified: {
    label: "Night-Flow Leak",
    cls: "bg-orange-500/20 text-orange-200 ring-1 ring-orange-500/45",
  },
  combined_heat_and_leak: {
    label: "Heat + Leak (Multi-Cause)",
    cls: "bg-rose-500/25 text-rose-100 ring-1 ring-rose-400/60",
  },
  degraded_stale_pressure: {
    label: "Degraded / Stale Feed",
    cls: "bg-amber-500/20 text-amber-200 ring-1 ring-amber-400/50",
  },
  report_driven_unverified: {
    label: "Report Flood (Unverified)",
    cls: "bg-yellow-500/20 text-yellow-100 ring-1 ring-yellow-400/55",
  },
  billing_artifact: {
    label: "Billing Artifact",
    cls: "bg-indigo-500/20 text-indigo-200 ring-1 ring-indigo-400/50",
  },
  normal_monitoring: {
    label: "Normal Monitoring",
    cls: "bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-500/30",
  },
};

function StackedFactorBar({ item }: { item: PriorityItem }) {
  const w = item.weights ?? {};
  const r = item.roles ?? {};
  const tPart = (w.temporal ?? 0) * (r.temporal?.score ?? 0) * 100;
  const hPart = (w.hydraulic ?? 0) * (r.hydraulic?.score ?? 0) * 100;
  const cPart = (w.citizen_nlp ?? 0) * (r.citizen_nlp?.score ?? 0) * 100;
  const iPart = (w.impact_ranker ?? 0) * (r.impact_ranker?.score ?? 0) * 100;

  return (
    <div className="mt-2">
      <div className="flex h-2 w-full overflow-hidden rounded-full bg-slate-800/90">
        <div
          style={{ width: `${Math.min(100, tPart)}%` }}
          className="bg-cyan-400 transition-all duration-300"
          title={`Temporal: ${tPart.toFixed(1)} pts`}
        />
        <div
          style={{ width: `${Math.min(100, hPart)}%` }}
          className="bg-amber-400 transition-all duration-300"
          title={`Hydraulic: ${hPart.toFixed(1)} pts`}
        />
        <div
          style={{ width: `${Math.min(100, cPart)}%` }}
          className="bg-yellow-300 transition-all duration-300"
          title={`Citizen NLP: ${cPart.toFixed(1)} pts`}
        />
        <div
          style={{ width: `${Math.min(100, iPart)}%` }}
          className="bg-rose-400 transition-all duration-300"
          title={`Impact Ranker: ${iPart.toFixed(1)} pts`}
        />
      </div>
      <div className="mt-1 flex flex-wrap gap-3 font-mono text-[10px] tabular-nums text-slate-400">
        <span className="text-cyan-300">
          T:{String(Math.round((r.temporal?.score ?? 0) * 100)).padStart(2, "0")}
        </span>
        <span className="text-amber-300">
          H:{String(Math.round((r.hydraulic?.score ?? 0) * 100)).padStart(2, "0")}
        </span>
        <span className="text-yellow-200">
          C:{String(Math.round((r.citizen_nlp?.score ?? 0) * 100)).padStart(2, "0")}
        </span>
        <span className="text-rose-300">
          I:{String(Math.round((r.impact_ranker?.score ?? 0) * 100)).padStart(2, "0")}
        </span>
      </div>
    </div>
  );
}

export const CommandView: React.FC<Props> = ({
  priorities,
  crews,
  geoDmas,
  criticalSites,
  clusters,
  selectedDmaId,
  onSelectDma,
  openCaseCount,
}) => {
  const items = priorities?.items ?? [];
  const loading = !priorities;

  const actionableCount = items.filter(
    (i) => i.pattern !== "normal_monitoring"
  ).length;
  const degradedCount = priorities?.degraded_dmas?.length ?? 0;
  const totalFreeSlots = crews.reduce((acc, c) => acc + c.remaining_capacity, 0);

  return (
    <div className="space-y-4">
      {/* Top KPI + Field Crew Shift Availability Strip */}
      <div className="grid grid-cols-1 gap-3 xl:grid-cols-12">
        {/* 4 Operational KPI Cards */}
        <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4 xl:col-span-4">
          <div className="rounded-xl border border-slate-800 bg-[#111827] p-3">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              Actionable DMAs
            </div>
            <div className="mt-1 flex items-baseline gap-1.5 font-mono text-2xl font-bold tabular-nums text-white">
              {actionableCount}
              <span className="text-xs font-normal text-slate-500">/{items.length || 8}</span>
            </div>
          </div>

          <div
            className={`rounded-xl border p-3 ${
              degradedCount > 0
                ? "border-amber-500/40 bg-amber-950/20"
                : "border-slate-800 bg-[#111827]"
            }`}
          >
            <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              Degraded Sensors
            </div>
            <div
              className={`mt-1 font-mono text-2xl font-bold tabular-nums ${
                degradedCount > 0 ? "text-amber-300" : "text-emerald-300"
              }`}
            >
              {degradedCount}
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-[#111827] p-3">
            <div className="flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              <span>Active Cases</span>
              <ClipboardCheck className="h-3.5 w-3.5 text-cyan-400" />
            </div>
            <div className="mt-1 font-mono text-2xl font-bold tabular-nums text-cyan-300">
              {openCaseCount}
            </div>
          </div>

          <div className="rounded-xl border border-emerald-500/30 bg-emerald-950/15 p-3">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-emerald-300/90">
              Free Crew Slots
            </div>
            <div className="mt-1 font-mono text-2xl font-bold tabular-nums text-emerald-300">
              {totalFreeSlots}
            </div>
          </div>
        </div>

        {/* Live Field Crew Shift Capacity Strip */}
        <div className="rounded-xl border border-slate-800 bg-[#111827] p-3 xl:col-span-8">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs font-semibold text-slate-200">
              <Users className="h-4 w-4 text-cyan-400" />
              Field Crew Shift Capacity
            </div>
            <span className="inline-flex items-center gap-1 rounded-md bg-emerald-500/10 px-2 py-0.5 font-mono text-[10px] font-medium text-emerald-300 ring-1 ring-emerald-500/30">
              <ShieldCheck className="h-3 w-3" />
              Human-in-the-Loop Only · Manual Approval Required
            </span>
          </div>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-5">
            {crews.map((c) => {
              const avail = c.available_now;
              return (
                <div
                  key={c.crew_id}
                  className={`rounded-lg border px-2.5 py-2 text-xs transition ${
                    avail
                      ? "border-emerald-500/45 bg-emerald-500/10"
                      : c.status === "busy"
                      ? "border-amber-500/30 bg-amber-500/5"
                      : "border-slate-800 bg-[#0B1120]/70 opacity-70"
                  }`}
                >
                  <div className="flex items-center justify-between gap-1">
                    <span className="font-mono font-bold text-slate-100">
                      {c.crew_id}
                    </span>
                    <span
                      className={`rounded px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wide ${
                        avail
                          ? "bg-emerald-500/25 text-emerald-200"
                          : c.status === "busy"
                          ? "bg-amber-500/25 text-amber-200"
                          : "bg-slate-800 text-slate-400"
                      }`}
                    >
                      {avail ? "Available" : c.status.replace("_", " ")}
                    </span>
                  </div>
                  <div className="mt-0.5 truncate text-[11px] text-slate-300">
                    {c.crew_name}
                  </div>
                  <div className="mt-1 flex items-center justify-between font-mono text-[10px] tabular-nums text-slate-400">
                    <span className="truncate">{c.crew_type}</span>
                    <span className={avail ? "font-semibold text-emerald-300" : "text-slate-500"}>
                      {c.remaining_capacity}/{c.max_jobs_per_shift} free
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Main Split: 58% Ranked Priority Queue / 42% Interactive Leaflet Map */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        {/* Left: Ranked Priority Queue */}
        <div className="xl:col-span-7">
          <div className="overflow-hidden rounded-xl border border-slate-800 bg-[#111827]">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 bg-slate-900/90 px-4 py-3">
              <div>
                <h2 className="text-sm font-semibold text-white">
                  Ranked DMA Investigation Queue ({items.length})
                </h2>
                <p className="text-[11px] text-slate-400">
                  Select any DMA to inspect role weights, conflict matrix, 28d baseline chart &amp; বাংলা সতর্কবার্তা
                </p>
              </div>
              <div className="flex items-center gap-3 text-[10px] text-slate-400">
                <span className="inline-flex items-center gap-1">
                  <span className="h-2 w-2 rounded-full bg-cyan-400" /> Temporal
                </span>
                <span className="inline-flex items-center gap-1">
                  <span className="h-2 w-2 rounded-full bg-amber-400" /> Hydraulic
                </span>
                <span className="inline-flex items-center gap-1">
                  <span className="h-2 w-2 rounded-full bg-yellow-300" /> Citizen NLP
                </span>
                <span className="inline-flex items-center gap-1">
                  <span className="h-2 w-2 rounded-full bg-rose-400" /> Impact
                </span>
              </div>
            </div>

            {loading ? (
              <div className="space-y-3 p-4">
                {[1, 2, 3, 4, 5].map((n) => (
                  <div
                    key={n}
                    className="h-20 animate-pulse rounded-lg bg-slate-800/50"
                  />
                ))}
              </div>
            ) : (
              <div className="divide-y divide-slate-800/80">
                {items.map((item) => {
                  const badge =
                    PATTERN_BADGE[item.pattern] ?? PATTERN_BADGE.normal_monitoring;
                  const isSelected = selectedDmaId === item.dma_id;
                  const hFeat = item.roles?.hydraulic?.features ?? {};
                  const feedState = hFeat.feed_state ?? "no_sensor";
                  const lagMin = hFeat.lag_minutes;
                  const confPct = Math.round(item.confidence * 100);

                  return (
                    <button
                      key={item.dma_id}
                      type="button"
                      onClick={() => onSelectDma(item.dma_id)}
                      className={`group w-full px-4 py-3.5 text-left transition hover:bg-slate-800/45 focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-cyan-400 ${
                        isSelected
                          ? "bg-cyan-500/10 ring-1 ring-inset ring-cyan-400/50"
                          : ""
                      }`}
                    >
                      <div className="flex items-start justify-between gap-4">
                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <span
                              className={`inline-flex h-6 w-7 shrink-0 items-center justify-center rounded-md font-mono text-xs font-bold tabular-nums ${
                                item.rank <= 2 && item.pattern !== "normal_monitoring"
                                  ? "bg-rose-500/25 text-rose-200 ring-1 ring-rose-500/40"
                                  : "bg-slate-800 text-slate-300"
                              }`}
                            >
                              #{item.rank}
                            </span>
                            <span className="font-mono text-sm font-bold text-white">
                              {item.dma_id}
                            </span>
                            <span className="truncate text-xs text-slate-300">
                              {item.dma_name}
                            </span>
                            <span
                              className={`rounded-md px-2 py-0.5 text-[10px] font-semibold ${badge.cls}`}
                            >
                              {badge.label}
                            </span>
                            {item.review_required && (
                              <span className="inline-flex items-center gap-1 rounded-md bg-amber-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-amber-200 ring-1 ring-amber-400/40">
                                <AlertTriangle className="h-2.5 w-2.5" />
                                Review Required
                              </span>
                            )}
                            {item.conflict_detected && (
                              <span className="inline-flex items-center gap-1 rounded-md bg-yellow-500/25 px-1.5 py-0.5 text-[10px] font-semibold text-yellow-100 ring-1 ring-yellow-400/50">
                                <AlertCircle className="h-2.5 w-2.5" />
                                Conflict
                              </span>
                            )}
                            {item.excavation_suppressed && (
                              <span className="rounded-md bg-indigo-500/25 px-1.5 py-0.5 text-[10px] font-semibold text-indigo-200 ring-1 ring-indigo-400/40">
                                Excavation Suppressed
                              </span>
                            )}
                            {item.degraded_mode && (
                              <span className="inline-flex items-center gap-1 rounded-md bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] tabular-nums text-amber-300 ring-1 ring-amber-500/35">
                                <Radio className="h-2.5 w-2.5" />
                                {feedState.toUpperCase()}
                                {lagMin != null ? ` ${Math.round(lagMin)}m` : ""}
                              </span>
                            )}
                          </div>

                          <StackedFactorBar item={item} />

                          <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[11px]">
                            <span className="inline-flex items-center gap-1.5 text-slate-300">
                              <Wrench className="h-3 w-3 shrink-0 text-cyan-400" />
                              <span className="truncate">
                                {item.explanation?.safe_next_step_text}
                              </span>
                            </span>
                            <span
                              className={`font-mono text-[10px] ${
                                item.recommended_crew_id
                                  ? "font-medium text-emerald-300"
                                  : "text-slate-400"
                              }`}
                            >
                              {item.crew_recommendation}
                            </span>
                          </div>
                        </div>

                        {/* Right-Aligned Tabular Score & Confidence Meter */}
                        <div className="flex shrink-0 items-center gap-2.5">
                          <div className="w-20 text-right">
                            <div className="font-mono text-xl font-extrabold tabular-nums leading-none text-white">
                              {item.priority_score.toFixed(1)}
                            </div>
                            <div
                              className={`mt-1.5 inline-flex items-center justify-end gap-1 font-mono text-[10px] tabular-nums ${
                                confPct >= 70
                                  ? "text-emerald-300"
                                  : confPct >= 50
                                  ? "text-amber-300"
                                  : "text-rose-300"
                              }`}
                            >
                              {confPct >= 70 && <CheckCircle2 className="h-2.5 w-2.5" />}
                              Conf {confPct}%
                            </div>
                            <div className="mt-1 h-1 w-full overflow-hidden rounded-full bg-slate-800">
                              <div
                                className={`h-full ${
                                  confPct >= 70
                                    ? "bg-emerald-400"
                                    : confPct >= 50
                                    ? "bg-amber-400"
                                    : "bg-rose-400"
                                }`}
                                style={{ width: `${confPct}%` }}
                              />
                            </div>
                          </div>
                          <ChevronRight className="h-4 w-4 text-slate-500 transition group-hover:translate-x-0.5 group-hover:text-cyan-300" />
                        </div>
                      </div>
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        </div>

        {/* Right: Interactive Leaflet DMA Map (42%) */}
        <div className="xl:col-span-5">
          <DmaMap
            geoDmas={geoDmas}
            criticalSites={criticalSites}
            clusters={clusters}
            selectedDmaId={selectedDmaId}
            onSelectDma={onSelectDma}
          />
        </div>
      </div>
    </div>
  );
};
