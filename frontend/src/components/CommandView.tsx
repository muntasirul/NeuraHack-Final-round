import React from "react";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  ChevronRight,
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
}

const PATTERN_BADGE: Record<string, { label: string; cls: string }> = {
  night_flow_leak_with_reports: {
    label: "Leak + Reports",
    cls: "bg-red-500/20 text-red-200 ring-1 ring-red-500/40",
  },
  night_flow_leak_unverified: {
    label: "Night-Flow Leak",
    cls: "bg-orange-500/20 text-orange-200 ring-1 ring-orange-500/40",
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
    cls: "bg-yellow-500/20 text-yellow-200 ring-1 ring-yellow-400/50",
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
    <div className="mt-1.5">
      <div className="flex h-2 w-full overflow-hidden rounded-full bg-slate-800">
        <div
          style={{ width: `${Math.min(100, tPart)}%` }}
          className="bg-cyan-400"
          title={`Temporal: ${tPart.toFixed(1)} pts`}
        />
        <div
          style={{ width: `${Math.min(100, hPart)}%` }}
          className="bg-amber-400"
          title={`Hydraulic: ${hPart.toFixed(1)} pts`}
        />
        <div
          style={{ width: `${Math.min(100, cPart)}%` }}
          className="bg-yellow-300"
          title={`Citizen NLP: ${cPart.toFixed(1)} pts`}
        />
        <div
          style={{ width: `${Math.min(100, iPart)}%` }}
          className="bg-rose-400"
          title={`Impact Ranker: ${iPart.toFixed(1)} pts`}
        />
      </div>
      <div className="mt-0.5 flex flex-wrap gap-2 font-mono text-[10px] text-slate-400">
        <span className="text-cyan-300">T:{Math.round((r.temporal?.score ?? 0) * 100)}</span>
        <span className="text-amber-300">H:{Math.round((r.hydraulic?.score ?? 0) * 100)}</span>
        <span className="text-yellow-200">C:{Math.round((r.citizen_nlp?.score ?? 0) * 100)}</span>
        <span className="text-rose-300">I:{Math.round((r.impact_ranker?.score ?? 0) * 100)}</span>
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
}) => {
  const items = priorities?.items ?? [];

  return (
    <div className="space-y-4">
      {/* Live Crew Availability Strip */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs font-semibold text-slate-200">
            <Users className="h-4 w-4 text-cyan-400" />
            Field Crew Shift Availability (Constrained Dispatch — Auto-Dispatch Disabled)
          </div>
          <span className="inline-flex items-center gap-1 rounded bg-emerald-500/10 px-2 py-0.5 font-mono text-[10px] text-emerald-300 ring-1 ring-emerald-500/30">
            <ShieldCheck className="h-3 w-3" />
            HUMAN-IN-THE-LOOP ONLY · NO AUTO-SHUTOFF
          </span>
        </div>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-5">
          {crews.map((c) => {
            const avail = c.available_now;
            return (
              <div
                key={c.crew_id}
                className={`rounded-lg border px-2.5 py-2 text-xs ${
                  avail
                    ? "border-emerald-500/40 bg-emerald-500/10"
                    : c.status === "busy"
                    ? "border-amber-500/30 bg-amber-500/5"
                    : "border-slate-800 bg-slate-950/60 opacity-75"
                }`}
              >
                <div className="flex items-center justify-between gap-1">
                  <span className="font-mono font-bold text-slate-100">
                    {c.crew_id}
                  </span>
                  <span
                    className={`rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase ${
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
                <div className="mt-1 flex items-center justify-between font-mono text-[10px] text-slate-400">
                  <span>{c.crew_type}</span>
                  <span className={avail ? "text-emerald-300" : "text-slate-500"}>
                    {c.remaining_capacity}/{c.max_jobs_per_shift} free
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Main Split: Ranked Priority Queue + Interactive Map */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        {/* Left: Ranked Priority Queue */}
        <div className="xl:col-span-7">
          <div className="overflow-hidden rounded-xl border border-slate-800 bg-slate-900/60">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 bg-slate-900/90 px-4 py-2.5">
              <div>
                <h2 className="text-sm font-semibold text-white">
                  Ranked DMA Investigation Queue ({items.length} DMAs)
                </h2>
                <p className="text-[11px] text-slate-400">
                  Click any DMA to open Deep Inspection, 28d Baseline Chart, Conflict Matrix &amp; Bangla Alert
                </p>
              </div>
              <div className="flex items-center gap-2 text-[10px] text-slate-400">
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

            <div className="divide-y divide-slate-800/80">
              {items.map((item) => {
                const badge =
                  PATTERN_BADGE[item.pattern] ?? PATTERN_BADGE.normal_monitoring;
                const isSelected = selectedDmaId === item.dma_id;
                const hFeat = item.roles?.hydraulic?.features ?? {};
                const feedState = hFeat.feed_state ?? "no_sensor";
                const lagMin = hFeat.lag_minutes;

                return (
                  <button
                    key={item.dma_id}
                    type="button"
                    onClick={() => onSelectDma(item.dma_id)}
                    className={`w-full px-4 py-3 text-left transition hover:bg-slate-800/50 ${
                      isSelected ? "bg-cyan-500/10 ring-1 ring-inset ring-cyan-500/40" : ""
                    }`}
                  >
                    <div className="flex items-start justify-between gap-3">
                      {/* Rank + Identity + Chips */}
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span
                            className={`inline-flex h-6 w-7 items-center justify-center rounded font-mono text-xs font-bold ${
                              item.rank <= 2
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
                          <span className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${badge.cls}`}>
                            {badge.label}
                          </span>
                          {item.review_required && (
                            <span className="inline-flex items-center gap-0.5 rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-amber-200 ring-1 ring-amber-400/40">
                              <AlertTriangle className="h-2.5 w-2.5" />
                              Review Required
                            </span>
                          )}
                          {item.conflict_detected && (
                            <span className="inline-flex items-center gap-0.5 rounded bg-yellow-500/25 px-1.5 py-0.5 text-[10px] font-semibold text-yellow-200 ring-1 ring-yellow-400/50">
                              <AlertCircle className="h-2.5 w-2.5" />
                              Conflict
                            </span>
                          )}
                          {item.excavation_suppressed && (
                            <span className="rounded bg-indigo-500/25 px-1.5 py-0.5 text-[10px] font-semibold text-indigo-200 ring-1 ring-indigo-400/40">
                              Excavation Suppressed
                            </span>
                          )}
                          {item.degraded_mode && (
                            <span className="inline-flex items-center gap-0.5 rounded bg-slate-700 px-1.5 py-0.5 font-mono text-[10px] text-amber-300">
                              <Radio className="h-2.5 w-2.5" />
                              {feedState.toUpperCase()}
                              {lagMin != null ? ` (${Math.round(lagMin)}m lag)` : ""}
                            </span>
                          )}
                        </div>

                        <StackedFactorBar item={item} />

                        <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 text-[11px]">
                          <span className="inline-flex items-center gap-1 text-slate-300">
                            <Wrench className="h-3 w-3 text-cyan-400" />
                            <span>{item.explanation?.safe_next_step_text}</span>
                          </span>
                          <span
                            className={`font-mono text-[10px] ${
                              item.recommended_crew_id
                                ? "text-emerald-300"
                                : "text-slate-400"
                            }`}
                          >
                            {item.crew_recommendation}
                          </span>
                        </div>
                      </div>

                      {/* Score + Confidence */}
                      <div className="flex shrink-0 items-center gap-2">
                        <div className="text-right">
                          <div className="font-mono text-lg font-extrabold text-white">
                            {item.priority_score.toFixed(1)}
                          </div>
                          <div
                            className={`inline-flex items-center gap-1 font-mono text-[10px] ${
                              item.confidence >= 0.7
                                ? "text-emerald-300"
                                : item.confidence >= 0.5
                                ? "text-amber-300"
                                : "text-rose-300"
                            }`}
                          >
                            {item.confidence >= 0.7 && <CheckCircle2 className="h-2.5 w-2.5" />}
                            Conf {Math.round(item.confidence * 100)}%
                          </div>
                        </div>
                        <ChevronRight className="h-4 w-4 text-slate-500" />
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* Right: Interactive Leaflet DMA Map */}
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
