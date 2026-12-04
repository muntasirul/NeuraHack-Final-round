import React from "react";
import {
  AlertCircle,
  AlertTriangle,
  FolderPlus,
  MapPin,
  MessageSquareText,
  Radio,
  ShieldCheck,
  Users,
} from "lucide-react";
import { formatUtcAndLocal } from "../api";
import type {
  CrewRecord,
  PrioritiesResponse,
  PriorityDetailResponse,
  PriorityItem,
  RecentReportItem,
  ReportCluster,
} from "../types";
import { InlineInspector } from "./InlineInspector";

interface Props {
  priorities: PrioritiesResponse | null;
  crews: CrewRecord[];
  clusters: ReportCluster[];
  recentReports: RecentReportItem[];
  selectedDmaId: string | null;
  onSelectDma: (dmaId: string) => void;
  detail: PriorityDetailResponse | null;
  detailLoading: boolean;
  onOpenCase: (
    dmaId: string,
    pattern: string,
    nextStep: string,
    rank: number
  ) => void;
  readOnly: boolean;
}

const PATTERN_BADGE: Record<string, { label: string; cls: string }> = {
  night_flow_leak_with_reports: {
    label: "Leak + Reports",
    cls: "bg-rose-50 text-rose-700 border-rose-200",
  },
  night_flow_leak_unverified: {
    label: "Night-Flow Leak",
    cls: "bg-orange-50 text-orange-700 border-orange-200",
  },
  combined_heat_and_leak: {
    label: "Heat + Leak",
    cls: "bg-rose-100 text-rose-800 border-rose-300",
  },
  degraded_stale_pressure: {
    label: "Stale / Offline",
    cls: "bg-amber-50 text-amber-800 border-amber-300",
  },
  report_driven_unverified: {
    label: "Report Flood",
    cls: "bg-yellow-50 text-yellow-800 border-yellow-300",
  },
  billing_artifact: {
    label: "Billing Artifact",
    cls: "bg-indigo-50 text-indigo-700 border-indigo-200",
  },
  normal_monitoring: {
    label: "Normal",
    cls: "bg-emerald-50 text-emerald-700 border-emerald-200",
  },
};

function MiniStackedBar({ item }: { item: PriorityItem }) {
  const w = item.weights ?? {};
  const r = item.roles ?? {};
  const t = (w.temporal ?? 0) * (r.temporal?.score ?? 0) * 100;
  const h = (w.hydraulic ?? 0) * (r.hydraulic?.score ?? 0) * 100;
  const c = (w.citizen_nlp ?? 0) * (r.citizen_nlp?.score ?? 0) * 100;
  const i = (w.impact_ranker ?? 0) * (r.impact_ranker?.score ?? 0) * 100;

  return (
    <div className="mt-1 flex h-1.5 w-28 overflow-hidden rounded-full bg-slate-100">
      <div style={{ width: `${Math.min(100, t)}%` }} className="bg-sky-500" />
      <div style={{ width: `${Math.min(100, h)}%` }} className="bg-amber-500" />
      <div style={{ width: `${Math.min(100, c)}%` }} className="bg-yellow-400" />
      <div style={{ width: `${Math.min(100, i)}%` }} className="bg-rose-500" />
    </div>
  );
}

export const CommandView: React.FC<Props> = ({
  priorities,
  crews,
  clusters,
  recentReports,
  selectedDmaId,
  onSelectDma,
  detail,
  detailLoading,
  onOpenCase,
  readOnly,
}) => {
  const items = priorities?.items ?? [];
  const actionable = items.filter((i) => i.pattern !== "normal_monitoring").length;
  const totalLossMid = Math.round(
    items.reduce((acc, it) => {
      const band = it.roles?.impact_ranker?.features?.loss_band_kl_day;
      if (!band || it.excavation_suppressed) return acc;
      return acc + (Number(band[0] ?? 0) + Number(band[1] ?? 0)) / 2;
    }, 0)
  );
  const rawReports = clusters.reduce((acc, c) => acc + c.raw_count, 0);
  const totalFreeSlots = crews.reduce((acc, c) => acc + c.remaining_capacity, 0);

  return (
    <div className="space-y-4">
      {/* 4 Crisp White KPI Cards */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="text-[11px] font-medium text-slate-500">
            Actionable DMAs
          </div>
          <div className="mt-1 font-mono text-2xl font-bold tabular-nums text-slate-900">
            {actionable}{" "}
            <span className="text-xs font-normal text-slate-400">
              / {items.length || 8}
            </span>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="text-[11px] font-medium text-slate-500">
            Est. Suspected Loss
          </div>
          <div className="mt-1 font-mono text-2xl font-bold tabular-nums text-rose-600">
            {totalLossMid}{" "}
            <span className="text-xs font-normal text-slate-400">kL/day</span>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="text-[11px] font-medium text-slate-500">
            Citizen Reports (72h)
          </div>
          <div className="mt-1 font-mono text-2xl font-bold tabular-nums text-sky-700">
            {clusters.length}{" "}
            <span className="text-xs font-normal text-slate-400">
              clusters ({rawReports} raw)
            </span>
          </div>
        </div>

        <div className="rounded-xl border border-emerald-200 bg-white p-4 shadow-sm">
          <div className="text-[11px] font-medium text-emerald-700">
            Shift Crew Capacity
          </div>
          <div className="mt-1 font-mono text-2xl font-bold tabular-nums text-emerald-600">
            {totalFreeSlots}{" "}
            <span className="text-xs font-normal text-slate-400">jobs free</span>
          </div>
        </div>
      </div>

      {/* Crew Shift Availability Strip */}
      <div className="rounded-xl border border-slate-200 bg-white p-3.5 shadow-sm">
        <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs font-semibold text-slate-800">
            <Users className="h-4 w-4 text-sky-600" />
            Field Crew Shift Availability
          </div>
          <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 font-mono text-[10px] font-semibold text-emerald-700">
            <ShieldCheck className="h-3 w-3" />
            Human-in-the-Loop Only · Manual Approval Required
          </span>
        </div>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-5">
          {crews.map((c) => (
            <div
              key={c.crew_id}
              className={`rounded-lg border px-2.5 py-2 text-xs ${
                c.available_now
                  ? "border-emerald-200 bg-emerald-50/70"
                  : c.status === "busy"
                  ? "border-amber-200 bg-amber-50/50"
                  : "border-slate-200 bg-slate-50 opacity-75"
              }`}
            >
              <div className="flex items-center justify-between gap-1">
                <span className="font-mono font-bold text-slate-900">
                  {c.crew_id}
                </span>
                <span
                  className={`rounded-full px-1.5 py-0.5 text-[9px] font-bold uppercase ${
                    c.available_now
                      ? "bg-emerald-100 text-emerald-800"
                      : c.status === "busy"
                      ? "bg-amber-100 text-amber-800"
                      : "bg-slate-200 text-slate-600"
                  }`}
                >
                  {c.available_now
                    ? "Available"
                    : (c.status ?? "unknown").replace("_", " ")}
                </span>
              </div>
              <div className="mt-0.5 truncate text-[11px] text-slate-600">
                {c.crew_name}
              </div>
              <div className="mt-1 flex items-center justify-between font-mono text-[10px] tabular-nums text-slate-500">
                <span className="truncate">{c.crew_type}</span>
                <span
                  className={
                    c.available_now ? "font-bold text-emerald-700" : "text-slate-400"
                  }
                >
                  {c.remaining_capacity}/{c.max_jobs_per_shift} free
                </span>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Main Split: Clean Light SaaS Queue Table + Live Citizen Complaints (7 cols) + Persistent Inspector (5 cols) */}
      <div className="grid grid-cols-1 items-start gap-4 xl:grid-cols-12">
        <div className="space-y-4 xl:col-span-7">
          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-50/80 px-4 py-3">
            <div>
              <h2 className="text-sm font-bold text-slate-900">
                Ranked DMA Priority Queue
              </h2>
              <p className="text-[11px] text-slate-500">
                Click any row to inspect grounded evidence, 4-role matrix &amp; বাংলা সতর্কবার্তা
              </p>
            </div>
            <div className="flex items-center gap-2.5 text-[10px] text-slate-500">
              <span className="inline-flex items-center gap-1">
                <span className="h-2 w-2 rounded-full bg-sky-500" /> Temp
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-2 w-2 rounded-full bg-amber-500" /> Hydr
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-2 w-2 rounded-full bg-yellow-400" /> NLP
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-2 w-2 rounded-full bg-rose-500" /> Imp
              </span>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold text-slate-500">
                <tr>
                  <th className="px-4 py-2.5">Rank &amp; DMA</th>
                  <th className="px-3 py-2.5">Pattern &amp; Flags</th>
                  <th className="px-3 py-2.5 text-right">Score</th>
                  <th className="px-3 py-2.5 text-right">Conf</th>
                  <th className="px-4 py-2.5">Crew</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((item) => {
                  const badge =
                    PATTERN_BADGE[item.pattern] ?? PATTERN_BADGE.normal_monitoring;
                  const selected = selectedDmaId === item.dma_id;
                  const hFeat = item.roles?.hydraulic?.features ?? {};
                  const confPct = Math.round(item.confidence * 100);

                  return (
                    <tr
                      key={item.dma_id}
                      onClick={() => onSelectDma(item.dma_id)}
                      className={`cursor-pointer transition ${
                        selected
                          ? "bg-sky-50/90"
                          : "hover:bg-slate-50"
                      }`}
                    >
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-2">
                          <span
                            className={`inline-flex h-5 w-6 items-center justify-center rounded font-mono text-[11px] font-bold tabular-nums ${
                              item.rank <= 2 && item.pattern !== "normal_monitoring"
                                ? "bg-rose-100 text-rose-700"
                                : "bg-slate-100 text-slate-600"
                            }`}
                          >
                            #{item.rank}
                          </span>
                          <div>
                            <div
                              className={`font-mono font-bold ${
                                selected ? "text-sky-900" : "text-slate-900"
                              }`}
                            >
                              {item.dma_id}
                            </div>
                            <div className="text-[11px] text-slate-500">
                              {item.dma_name}
                            </div>
                          </div>
                        </div>
                      </td>

                      <td className="px-3 py-3">
                        <div className="flex flex-wrap items-center gap-1">
                          <span
                            className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${badge.cls}`}
                          >
                            {badge.label}
                          </span>
                          {item.review_required && (
                            <span className="inline-flex items-center gap-0.5 rounded-full bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold text-amber-800">
                              <AlertTriangle className="h-2.5 w-2.5" />
                              Review
                            </span>
                          )}
                          {item.conflict_detected && (
                            <span className="inline-flex items-center gap-0.5 rounded-full bg-yellow-100 px-1.5 py-0.5 text-[10px] font-semibold text-yellow-900">
                              <AlertCircle className="h-2.5 w-2.5" />
                              Conflict
                            </span>
                          )}
                          {item.degraded_mode && (
                            <span className="inline-flex items-center gap-0.5 rounded-full bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-amber-700">
                              <Radio className="h-2.5 w-2.5" />
                              {Math.round(hFeat.lag_minutes ?? 0)}m
                            </span>
                          )}
                        </div>
                        <MiniStackedBar item={item} />
                      </td>

                      <td className="px-3 py-3 text-right font-mono text-sm font-extrabold tabular-nums text-slate-900">
                        {item.priority_score.toFixed(1)}
                      </td>

                      <td className="px-3 py-3 text-right">
                        <span
                          className={`font-mono text-xs font-bold tabular-nums ${
                            confPct >= 70
                              ? "text-emerald-700"
                              : confPct >= 50
                              ? "text-amber-600"
                              : "text-rose-600"
                          }`}
                        >
                          {confPct}%
                        </span>
                      </td>

                      <td className="px-4 py-3 font-mono text-[11px]">
                        {item.recommended_crew_id ? (
                          <span className="rounded-md bg-emerald-50 px-2 py-0.5 font-semibold text-emerald-700 ring-1 ring-emerald-200">
                            {item.recommended_crew_id}
                          </span>
                        ) : (
                          <span className="text-slate-400">
                            {item.pattern === "normal_monitoring"
                              ? "Routine"
                              : "Queued"}
                          </span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          </div>

          {/* Live Citizen Complaints Feed (Directly Visible on Controller Panel) */}
          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-50/80 px-4 py-2.5">
              <div className="flex items-center gap-2">
                <MessageSquareText className="h-4 w-4 text-emerald-600" />
                <div>
                  <h2 className="text-xs font-bold text-slate-900">
                    Live Citizen Complaints Feed (SQLite DB)
                  </h2>
                  <p className="text-[11px] text-slate-500">
                    Real-time submissions from User Portal &amp; citizen channels
                  </p>
                </div>
              </div>
              <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 font-mono text-[10px] font-semibold text-emerald-800">
                {recentReports.filter((r) => r.source === "user_portal").length}{" "}
                User Portal · {recentReports.length} Total
              </span>
            </div>

            {recentReports.length === 0 ? (
              <div className="p-4 text-center text-xs text-slate-500">
                No citizen complaints recorded yet.
              </div>
            ) : (
              <div className="max-h-72 divide-y divide-slate-100 overflow-y-auto">
                {recentReports.slice(0, 12).map((r) => {
                  const isPortal = r.source === "user_portal";
                  const dmaItem = items.find((i) => i.dma_id === r.resolved_dma_id);
                  return (
                    <div
                      key={r.report_id}
                      className={`px-4 py-2.5 text-xs transition hover:bg-slate-50 ${
                        isPortal ? "bg-emerald-50/35" : ""
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="font-mono text-[11px] font-bold text-slate-900">
                            {r.report_id}
                          </span>
                          {isPortal && (
                            <span className="rounded bg-emerald-100 px-1.5 py-0.5 font-mono text-[9.5px] font-bold uppercase text-emerald-800">
                              User Portal{r.submitted_by ? ` · ${r.submitted_by}` : ""}
                            </span>
                          )}
                          <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[9.5px] uppercase text-slate-600">
                            {r.channel}
                          </span>
                          {r.intents.map((intent) => (
                            <span
                              key={intent}
                              className="rounded bg-sky-50 px-1.5 py-0.5 font-mono text-[9.5px] font-semibold text-sky-700 ring-1 ring-sky-200"
                            >
                              {intent}
                            </span>
                          ))}
                        </div>

                        <div className="flex items-center gap-1.5">
                          {r.resolved_dma_id && (
                            <button
                              type="button"
                              onClick={() => onSelectDma(r.resolved_dma_id!)}
                              className="rounded-md border border-slate-200 bg-white px-2 py-0.5 text-[10px] font-semibold text-sky-700 transition hover:border-sky-300 hover:bg-sky-50"
                            >
                              Inspect {r.resolved_dma_id}
                            </button>
                          )}
                          {r.resolved_dma_id && dmaItem && !r.linked_case && (
                            <button
                              type="button"
                              disabled={readOnly}
                              onClick={() =>
                                onOpenCase(
                                  dmaItem.dma_id,
                                  dmaItem.pattern,
                                  dmaItem.safe_next_step,
                                  dmaItem.rank
                                )
                              }
                              className="inline-flex items-center gap-1 rounded-md bg-sky-600 px-2 py-0.5 text-[10px] font-semibold text-white transition hover:bg-sky-700 disabled:opacity-40"
                            >
                              <FolderPlus className="h-3 w-3" />
                              Open Case
                            </button>
                          )}
                          {r.linked_case && (
                            <span className="rounded-full bg-emerald-50 px-2 py-0.5 font-mono text-[9.5px] font-bold uppercase text-emerald-700 ring-1 ring-emerald-200">
                              {r.linked_case.case_id}: {r.linked_case.status}
                            </span>
                          )}
                        </div>
                      </div>

                      <p className="font-bengali mt-1 text-[12.5px] text-slate-800">
                        {r.text}
                      </p>

                      <div className="mt-1 flex flex-wrap items-center justify-between gap-2 text-[10px] text-slate-500">
                        <span className="inline-flex items-center gap-1">
                          <MapPin className="h-3 w-3 text-sky-600" />
                          {r.dma_name ?? r.resolved_dma_id ?? "Unresolved"}
                          {r.landmark ? ` · ${r.landmark}` : ""}
                        </span>
                        <span className="font-mono tabular-nums">
                          {formatUtcAndLocal(r.ts)}
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>

        {/* Right: Persistent Inline Deep Inspector */}
        <div className="xl:col-span-5">
          <InlineInspector
            detail={detail}
            loading={detailLoading}
            recentReports={recentReports}
            onOpenCase={onOpenCase}
            readOnly={readOnly}
          />
        </div>
      </div>
    </div>
  );
};
