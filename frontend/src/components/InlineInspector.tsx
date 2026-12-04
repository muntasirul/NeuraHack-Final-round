import React, { useState } from "react";
import {
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  FolderPlus,
  GitCompare,
  Languages,
  Radio,
  ShieldAlert,
  Sparkles,
  UserCheck,
} from "lucide-react";
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { formatUtcAndLocal } from "../api";
import type { PriorityDetailResponse, RecentReportItem } from "../types";

interface Props {
  detail: PriorityDetailResponse | null;
  loading: boolean;
  recentReports?: RecentReportItem[];
  onOpenCase: (
    dmaId: string,
    pattern: string,
    nextStep: string,
    rank: number
  ) => void;
  readOnly: boolean;
}

const ROLE_META: { key: string; label: string; short: string; color: string; text: string }[] = [
  { key: "temporal", label: "Role 1: Temporal / NRW", short: "Temp", color: "bg-sky-500", text: "text-sky-700" },
  { key: "hydraulic", label: "Role 2: Hydraulic & Asset", short: "Hydr", color: "bg-amber-500", text: "text-amber-700" },
  { key: "citizen_nlp", label: "Role 3: Citizen NLP", short: "NLP", color: "bg-yellow-500", text: "text-yellow-700" },
  { key: "impact_ranker", label: "Role 4: Impact Ranker", short: "Imp", color: "bg-rose-500", text: "text-rose-700" },
];

const MATRIX_STYLE: Record<string, string> = {
  elevated: "bg-rose-50 text-rose-700 border-rose-200 font-semibold",
  low: "bg-slate-50 text-slate-600 border-slate-200",
  down: "bg-purple-50 text-purple-700 border-purple-200",
  agree: "bg-emerald-50 text-emerald-700 border-emerald-200 font-medium",
  conflict: "bg-amber-100 text-amber-900 border-amber-300 font-bold",
  neutral: "bg-slate-50 text-slate-400 border-slate-200",
  unavailable: "bg-slate-100 text-slate-400 border-slate-200",
};

export const InlineInspector: React.FC<Props> = ({
  detail,
  loading,
  recentReports = [],
  onOpenCase,
  readOnly,
}) => {
  const [subTab, setSubTab] = useState<"overview" | "roles" | "chart">("overview");
  const [chartMode, setChartMode] = useState<"history" | "diurnal">("history");
  const [showAlternatives, setShowAlternatives] = useState(false);
  const [showHumanDecisions, setShowHumanDecisions] = useState(false);

  if (loading && !detail) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
        <div className="h-6 w-48 animate-pulse rounded bg-slate-100" />
        <div className="h-24 animate-pulse rounded-xl bg-slate-100" />
        <div className="h-32 animate-pulse rounded-xl bg-slate-100" />
      </div>
    );
  }

  const item = detail?.item;
  const exp = item?.explanation;

  if (!item || !exp) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-xs text-slate-500 shadow-sm">
        Select any DMA from the priority queue or map to inspect grounded evidence, 4-role weights, and বাংলা সতর্কবার্তা.
      </div>
    );
  }

  const series = detail?.series ?? [];
  const firstSynDate = series.find((p) => p.is_synthetic)?.date;
  const lastSynDate = [...series].reverse().find((p) => p.is_synthetic)?.date;
  const chartData = series.map((p) => ({
    label: p.is_point_in_time ? `${p.date.slice(5)} 18Z` : p.date.slice(5),
    date: p.date,
    nightFlow: p.night_flow_kl_h,
    apparentLoss: p.apparent_loss_kl ?? 0,
  }));

  const diurnalData = (detail?.diurnal_profile ?? []).map((val, utcH) => {
    const localH = (utcH + 6) % 24;
    return {
      hour: `${String(localH).padStart(2, "0")}:00`,
      flow: Number(val.toFixed(2)),
    };
  });

  const stale = detail?.staleness_marker;
  const confPct = Math.round(item.confidence * 100);

  return (
    <div className="flex flex-col overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
      {/* Inspector Header */}
      <div className="border-b border-slate-200 bg-slate-50/70 px-4 py-3.5">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded-md bg-sky-600 px-2 py-0.5 font-mono text-[11px] font-bold tabular-nums text-white">
                #{item.rank}
              </span>
              <h3 className="font-mono text-base font-bold text-slate-900">
                {item.dma_id}
              </h3>
              <span
                className={`rounded-full px-2 py-0.5 font-mono text-[11px] font-bold tabular-nums ${
                  confPct >= 70
                    ? "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200"
                    : confPct >= 50
                    ? "bg-amber-50 text-amber-700 ring-1 ring-amber-200"
                    : "bg-rose-50 text-rose-700 ring-1 ring-rose-200"
                }`}
              >
                Conf {confPct}%
              </span>
            </div>
            <div className="mt-0.5 text-xs font-medium text-slate-600">
              {item.dma_name} · Score{" "}
              <strong className="font-mono text-slate-900 tabular-nums">
                {item.priority_score.toFixed(1)}
              </strong>
              /100
            </div>
          </div>

          <button
            type="button"
            disabled={readOnly}
            title={
              readOnly
                ? "Disabled during DB Read-Only Snapshot mode"
                : "Open human-owned case for this DMA"
            }
            onClick={() =>
              onOpenCase(
                item.dma_id,
                item.pattern,
                item.safe_next_step,
                item.rank
              )
            }
            className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-semibold text-white shadow-sm transition hover:bg-sky-700 disabled:cursor-not-allowed disabled:opacity-40"
          >
            <FolderPlus className="h-3.5 w-3.5" />
            Open Case
          </button>
        </div>

        {/* Sub-Tabs inside Persistent Inspector */}
        <div className="mt-3 flex gap-1 rounded-lg bg-slate-200/70 p-0.5 text-[11px] font-medium">
          <button
            type="button"
            onClick={() => setSubTab("overview")}
            className={`flex-1 rounded-md py-1.5 transition ${
              subTab === "overview"
                ? "bg-white font-semibold text-sky-700 shadow-sm"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            Evidence &amp; বাংলা
          </button>
          <button
            type="button"
            onClick={() => setSubTab("roles")}
            className={`flex-1 rounded-md py-1.5 transition ${
              subTab === "roles"
                ? "bg-white font-semibold text-sky-700 shadow-sm"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            4 Roles &amp; Matrix
          </button>
          <button
            type="button"
            onClick={() => setSubTab("chart")}
            className={`inline-flex flex-1 items-center justify-center gap-1 rounded-md py-1.5 transition ${
              subTab === "chart"
                ? "bg-white font-semibold text-sky-700 shadow-sm"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            <BarChart3 className="h-3 w-3" />
            28d Trend
          </button>
        </div>
      </div>

      {/* Inspector Body */}
      <div className="space-y-3.5 p-4 text-xs">
        {subTab === "overview" && (
          <>
            {/* Grounded Bangla Alert */}
            <div className="rounded-xl border border-emerald-200 bg-emerald-50/75 p-3.5">
              <div className="mb-1.5 flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 text-[11px] font-bold text-emerald-800">
                  <Languages className="h-3.5 w-3.5" />
                  বাংলা সতর্কবার্তা (Role 5)
                </span>
                <span className="rounded bg-white px-1.5 py-0.5 font-mono text-[10px] font-medium text-emerald-700 ring-1 ring-emerald-200">
                  assert_safe: PASS
                </span>
              </div>
              <p className="font-bengali text-[14.5px] text-emerald-950">
                {exp.bangla_alert}
              </p>
            </div>

            {/* 4 Mini Role Score Chips */}
            <div className="grid grid-cols-4 gap-2 text-center font-mono">
              {ROLE_META.map((rm) => {
                const ro = item.roles?.[rm.key];
                const isDown = ro?.status === "down";
                return (
                  <div
                    key={rm.key}
                    className={`rounded-lg border p-2 ${
                      isDown
                        ? "border-purple-200 bg-purple-50"
                        : "border-slate-200 bg-slate-50"
                    }`}
                  >
                    <div className="text-[10px] text-slate-500">
                      {rm.short} ({Math.round((item.weights?.[rm.key] ?? 0) * 100)}%)
                    </div>
                    <div
                      className={`mt-0.5 text-sm font-bold tabular-nums ${
                        isDown ? "text-purple-700" : rm.text
                      }`}
                    >
                      {isDown ? "DOWN" : Math.round((ro?.score ?? 0) * 100)}
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Transparent Confidence Drivers */}
            {item.confidence_drivers && item.confidence_drivers.length > 0 && (
              <div className="rounded-lg border border-slate-200 bg-slate-50/80 px-3 py-2">
                <div className="mb-1 flex items-center justify-between text-[10px] font-bold uppercase tracking-wider text-slate-500">
                  <span>Confidence Drivers ({confPct}%)</span>
                  {item.roles?.temporal?.features?.leak_probability != null && (
                    <span className="font-mono text-sky-700">
                      Platt P(leak)={" "}
                      {Math.round(
                        Number(item.roles.temporal.features.leak_probability) * 100
                      )}
                      %
                    </span>
                  )}
                </div>
                <div className="flex flex-wrap gap-1">
                  {item.confidence_drivers.map((drv, i) => (
                    <span
                      key={i}
                      className="rounded-md border border-slate-200 bg-white px-2 py-0.5 text-[10.5px] text-slate-700"
                    >
                      {drv}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {/* Multi-Cause Highlight (Scenario D) */}
            {exp.multi_cause_narrative && (
              <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-rose-950">
                <div className="mb-1 flex items-center gap-1.5 font-bold text-rose-800">
                  <Sparkles className="h-3.5 w-3.5" />
                  Multi-Cause Separation (Heat vs Leak)
                </div>
                <p className="leading-relaxed">{exp.multi_cause_narrative}</p>
              </div>
            )}

            {/* Degraded Telemetry Highlight (Scenario C) */}
            {stale &&
              (stale.feed_state === "stale" ||
                stale.feed_state === "offline") && (
                <div className="rounded-xl border border-amber-300 bg-amber-50 p-3 text-amber-950">
                  <div className="mb-1.5 flex items-center gap-1.5 font-bold text-amber-800">
                    <Radio className="h-3.5 w-3.5" />
                    Telemetry {stale.feed_state.toUpperCase()} ({Math.round(stale.lag_minutes ?? 0)}m lag)
                  </div>
                  <div className="space-y-0.5 font-mono text-[11px] tabular-nums">
                    <div>Last Live: {formatUtcAndLocal(stale.last_live_at)}</div>
                    <div>Metric TS: {formatUtcAndLocal(item.observation_ts)}</div>
                    <div>Overlay TS: {formatUtcAndLocal(stale.overlay_ts)}</div>
                  </div>
                  {item.last_known_metrics && (
                    <div className="mt-1.5 rounded bg-white/80 px-2 py-1 font-mono text-[10px] text-amber-900 ring-1 ring-amber-200">
                      Preserved NF {item.last_known_metrics.night_flow_kl_h} kL/h · Metered{" "}
                      {item.last_known_metrics.metered_consumption_kl} kL · Inflow{" "}
                      {item.last_known_metrics.inflow_kl} kL
                    </div>
                  )}
                </div>
              )}

            {/* Safe Next Step & Impact */}
            <div className="rounded-xl border border-sky-200 bg-sky-50/70 p-3">
              <div className="text-[10px] font-bold uppercase tracking-wider text-sky-700">
                Safe Next Step (auto_dispatch: false)
              </div>
              <div className="mt-0.5 font-semibold text-slate-900">
                {exp.safe_next_step_text}
              </div>
              <div className="mt-1 text-[11px] text-slate-600">{exp.impact}</div>
              <div className="mt-1.5 font-mono text-[10px] font-medium text-sky-800">
                Crew: {item.crew_recommendation}
              </div>
            </div>

            {/* Grounded Evidence */}
            <div>
              <div className="mb-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-500">
                Grounded Evidence (Stored DB Metrics)
              </div>
              <ul className="space-y-1.5">
                {exp.evidence.map((ev, i) => (
                  <li
                    key={i}
                    className="rounded-lg border border-slate-200 bg-slate-50/80 px-2.5 py-2 text-slate-800"
                  >
                    <div>• {ev.text}</div>
                    <code className="text-[10px] text-sky-700">{ev.field}</code>
                  </li>
                ))}
              </ul>
            </div>

            {/* Citizen Reports for Selected DMA */}
            {recentReports.filter((r) => r.resolved_dma_id === item.dma_id)
              .length > 0 && (
              <div>
                <div className="mb-1.5 text-[10px] font-bold uppercase tracking-wider text-emerald-700">
                  Citizen Complaints for {item.dma_id} (DB)
                </div>
                <div className="space-y-1.5">
                  {recentReports
                    .filter((r) => r.resolved_dma_id === item.dma_id)
                    .slice(0, 5)
                    .map((r) => (
                      <div
                        key={r.report_id}
                        className={`rounded-lg border px-2.5 py-2 text-[11px] ${
                          r.source === "user_portal"
                            ? "border-emerald-200 bg-emerald-50/70"
                            : "border-slate-200 bg-slate-50"
                        }`}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-1 font-mono text-[10px]">
                          <span className="font-bold text-slate-800">
                            {r.report_id}
                            {r.submitted_by ? ` (${r.submitted_by})` : ""}
                          </span>
                          <span className="text-sky-700">
                            {r.intents.join(", ")}
                          </span>
                        </div>
                        <p className="font-bengali mt-0.5 text-slate-800">
                          {r.text}
                        </p>
                      </div>
                    ))}
                </div>
              </div>
            )}

            {/* Caveats */}
            {exp.caveats.length > 0 && (
              <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-3">
                <div className="mb-1 flex items-center gap-1 text-[10px] font-bold uppercase text-amber-800">
                  <AlertTriangle className="h-3.5 w-3.5" />
                  Caveats &amp; Uncertainty
                </div>
                <ul className="space-y-1 text-amber-950">
                  {exp.caveats.map((c, i) => (
                    <li key={i}>• {c}</li>
                  ))}
                </ul>
              </div>
            )}

            {/* Collapsible Dropdowns: Alternatives Considered & What Humans Still Decide */}
            <div className="space-y-2">
              <div className="overflow-hidden rounded-lg border border-slate-200 bg-slate-50">
                <button
                  type="button"
                  onClick={() => setShowAlternatives((v) => !v)}
                  aria-expanded={showAlternatives}
                  className="flex w-full items-center justify-between px-3 py-2 text-left transition hover:bg-slate-100/80"
                >
                  <span className="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-600">
                    Alternatives Considered
                    <span className="rounded-full bg-white px-1.5 py-0.5 font-mono text-[9.5px] text-slate-500 ring-1 ring-slate-200">
                      {exp.alternatives_considered.length}
                    </span>
                  </span>
                  <span className="inline-flex items-center gap-1 text-[10px] font-semibold text-sky-700">
                    {showAlternatives ? "Hide" : "Show"}
                    {showAlternatives ? (
                      <ChevronUp className="h-3.5 w-3.5" />
                    ) : (
                      <ChevronDown className="h-3.5 w-3.5" />
                    )}
                  </span>
                </button>
                {showAlternatives && (
                  <ul className="space-y-1 border-t border-slate-200 bg-white px-3 py-2.5 text-[11px] text-slate-700">
                    {exp.alternatives_considered.map((a, i) => (
                      <li key={i}>• {a}</li>
                    ))}
                  </ul>
                )}
              </div>

              <div className="overflow-hidden rounded-lg border border-slate-200 bg-slate-50">
                <button
                  type="button"
                  onClick={() => setShowHumanDecisions((v) => !v)}
                  aria-expanded={showHumanDecisions}
                  className="flex w-full items-center justify-between px-3 py-2 text-left transition hover:bg-slate-100/80"
                >
                  <span className="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-emerald-700">
                    <UserCheck className="h-3.5 w-3.5" />
                    What Humans Still Decide
                    <span className="rounded-full bg-white px-1.5 py-0.5 font-mono text-[9.5px] text-emerald-700 ring-1 ring-emerald-200">
                      {exp.human_decisions.length}
                    </span>
                  </span>
                  <span className="inline-flex items-center gap-1 text-[10px] font-semibold text-sky-700">
                    {showHumanDecisions ? "Hide" : "Show"}
                    {showHumanDecisions ? (
                      <ChevronUp className="h-3.5 w-3.5" />
                    ) : (
                      <ChevronDown className="h-3.5 w-3.5" />
                    )}
                  </span>
                </button>
                {showHumanDecisions && (
                  <ul className="space-y-1 border-t border-slate-200 bg-white px-3 py-2.5 text-[11px] text-slate-700">
                    {exp.human_decisions.map((h, i) => (
                      <li key={i}>• {h}</li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          </>
        )}

        {subTab === "roles" && (
          <>
            <div className="space-y-2.5">
              {ROLE_META.map((rm) => {
                const ro = item.roles?.[rm.key];
                const weightPct = Math.round((item.weights?.[rm.key] ?? 0) * 100);
                const scorePct = Math.round((ro?.score ?? 0) * 100);
                const conf = Math.round(
                  (ro?.effective_confidence ?? ro?.confidence ?? 0) * 100
                );
                const isDown = ro?.status === "down";
                return (
                  <div
                    key={rm.key}
                    className={`rounded-xl border p-3 ${
                      isDown
                        ? "border-purple-200 bg-purple-50"
                        : ro?.status === "degraded"
                        ? "border-amber-200 bg-amber-50/70"
                        : "border-slate-200 bg-slate-50/70"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-slate-800">{rm.label}</span>
                      <span className="rounded bg-white px-1.5 py-0.5 font-mono text-[10px] font-semibold text-slate-600 ring-1 ring-slate-200">
                        weight {weightPct}%
                      </span>
                    </div>
                    <div className="mt-2 flex items-center gap-2.5">
                      <div className="h-2 flex-1 overflow-hidden rounded-full bg-slate-200">
                        <div
                          className={`h-full ${isDown ? "bg-purple-400" : rm.color}`}
                          style={{ width: `${scorePct}%` }}
                        />
                      </div>
                      <span className="w-10 text-right font-mono font-bold tabular-nums text-slate-900">
                        {isDown ? "DOWN" : scorePct}
                      </span>
                    </div>
                    <div className="mt-1.5 flex justify-between font-mono text-[10px] text-slate-500">
                      <span>Status: {ro?.status}</span>
                      <span>
                        Conf: {conf}%
                        {ro?.effective_confidence != null &&
                        ro.effective_confidence < ro.confidence
                          ? ` (penalized from ${Math.round(ro.confidence * 100)}%)`
                          : ""}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>

            {Object.keys(item.agreement_matrix ?? {}).length > 0 && (
              <div className="rounded-xl border border-slate-200 bg-white p-3">
                <div className="mb-2 flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 font-semibold text-slate-800">
                    <GitCompare className="h-4 w-4 text-sky-600" />
                    Agreement vs Conflict Matrix
                  </span>
                  {item.conflict_detected ? (
                    <span className="inline-flex items-center gap-1 rounded bg-amber-100 px-2 py-0.5 font-mono text-[10px] font-bold text-amber-900">
                      <ShieldAlert className="h-3 w-3" />
                      {item.conflict_reason}
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 rounded bg-emerald-50 px-2 py-0.5 font-mono text-[10px] font-medium text-emerald-700">
                      <CheckCircle2 className="h-3 w-3" />
                      Aligned
                    </span>
                  )}
                </div>
                <table className="w-full border-collapse text-center font-mono text-[10px]">
                  <thead>
                    <tr className="text-slate-500">
                      <th className="p-1 text-left">Role</th>
                      {ROLE_META.map((r) => (
                        <th key={r.key} className="p-1">
                          {r.short}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {ROLE_META.map((r1) => (
                      <tr key={r1.key}>
                        <td className="p-1 text-left font-semibold text-slate-700">
                          {r1.short}
                        </td>
                        {ROLE_META.map((r2) => {
                          const val =
                            item.agreement_matrix?.[r1.key]?.[r2.key] ?? "neutral";
                          return (
                            <td key={r2.key} className="p-0.5">
                              <span
                                className={`block rounded border px-1 py-0.5 ${
                                  MATRIX_STYLE[val] ?? MATRIX_STYLE.neutral
                                }`}
                              >
                                {val}
                              </span>
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}

        {subTab === "chart" && (
          <div className="space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div>
                <div className="font-semibold text-slate-900">
                  {chartMode === "history"
                    ? "28-Day Baseline vs Current"
                    : "24h Diurnal Flow Profile (BST)"}
                </div>
                <div className="text-[11px] text-slate-500">
                  {chartMode === "history"
                    ? "Shaded = synthetic_backfill · Unshaded = starter/live"
                    : "Min at 03:00 local = night_flow; sum = inflow_kl"}
                </div>
              </div>
              <div className="flex rounded-lg bg-slate-100 p-0.5 text-[11px] font-medium">
                <button
                  type="button"
                  onClick={() => setChartMode("history")}
                  className={`rounded-md px-2 py-1 ${
                    chartMode === "history"
                      ? "bg-white text-sky-700 shadow-sm"
                      : "text-slate-500"
                  }`}
                >
                  35d
                </button>
                <button
                  type="button"
                  onClick={() => setChartMode("diurnal")}
                  className={`rounded-md px-2 py-1 ${
                    chartMode === "diurnal"
                      ? "bg-white text-sky-700 shadow-sm"
                      : "text-slate-500"
                  }`}
                >
                  24h
                </button>
              </div>
            </div>

            <div className="h-64 w-full rounded-xl border border-slate-200 bg-slate-50/60 p-2">
              {chartMode === "history" ? (
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis
                      dataKey="label"
                      tick={{ fill: "#64748b", fontSize: 10 }}
                      interval="preserveStartEnd"
                    />
                    <YAxis
                      yAxisId="left"
                      tick={{ fill: "#0284c7", fontSize: 10 }}
                    />
                    <YAxis
                      yAxisId="right"
                      orientation="right"
                      tick={{ fill: "#ea580c", fontSize: 10 }}
                    />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#ffffff",
                        borderColor: "#cbd5e1",
                        borderRadius: "8px",
                        fontSize: "11px",
                        color: "#0f172a",
                      }}
                    />
                    {firstSynDate && lastSynDate && (
                      <ReferenceArea
                        yAxisId="left"
                        x1={firstSynDate.slice(5)}
                        x2={lastSynDate.slice(5)}
                        fill="#94a3b8"
                        fillOpacity={0.14}
                      />
                    )}
                    {detail?.baseline_night_flow_kl_h != null && (
                      <ReferenceLine
                        yAxisId="left"
                        y={detail.baseline_night_flow_kl_h}
                        stroke="#0284c7"
                        strokeDasharray="4 4"
                      />
                    )}
                    {stale?.overlay_ts && chartData.length > 0 && (
                      <ReferenceLine
                        yAxisId="left"
                        x={chartData[chartData.length - 1].label}
                        stroke="#d97706"
                        strokeWidth={2}
                        strokeDasharray="3 3"
                      />
                    )}
                    <Area
                      yAxisId="right"
                      type="monotone"
                      dataKey="apparentLoss"
                      name="Apparent Loss (kL/d)"
                      stroke="#ea580c"
                      fill="#fb923c"
                      fillOpacity={0.18}
                    />
                    <Line
                      yAxisId="left"
                      type="monotone"
                      dataKey="nightFlow"
                      name="Night Flow (kL/h)"
                      stroke="#0284c7"
                      strokeWidth={2.5}
                      dot={{ r: 2 }}
                    />
                  </ComposedChart>
                </ResponsiveContainer>
              ) : (
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={diurnalData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis
                      dataKey="hour"
                      tick={{ fill: "#64748b", fontSize: 10 }}
                      interval={2}
                    />
                    <YAxis tick={{ fill: "#0284c7", fontSize: 10 }} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#ffffff",
                        borderColor: "#cbd5e1",
                        borderRadius: "8px",
                        fontSize: "11px",
                      }}
                    />
                    <Bar
                      dataKey="flow"
                      name="Est. Flow (kL/h)"
                      fill="#0284c7"
                      radius={[4, 4, 0, 0]}
                    />
                  </BarChart>
                </ResponsiveContainer>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
