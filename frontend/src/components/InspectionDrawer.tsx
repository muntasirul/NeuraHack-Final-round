import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  FolderPlus,
  GitCompare,
  Languages,
  Radio,
  ShieldAlert,
  Sparkles,
  UserCheck,
  X,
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
import type { PriorityDetailResponse } from "../types";

interface Props {
  detail: PriorityDetailResponse | null;
  loading: boolean;
  onClose: () => void;
  onOpenCase: (
    dmaId: string,
    pattern: string,
    nextStep: string,
    rank: number
  ) => void;
  readOnly: boolean;
}

const ROLE_META: { key: string; label: string; color: string }[] = [
  { key: "temporal", label: "Role 1: Temporal / NRW", color: "bg-cyan-400" },
  { key: "hydraulic", label: "Role 2: Hydraulic & Asset", color: "bg-amber-400" },
  { key: "citizen_nlp", label: "Role 3: Citizen NLP", color: "bg-yellow-300" },
  { key: "impact_ranker", label: "Role 4: Impact Ranker", color: "bg-rose-400" },
];

const MATRIX_STYLE: Record<string, string> = {
  elevated: "bg-rose-500/25 text-rose-200 border-rose-500/40",
  low: "bg-slate-800 text-slate-300 border-slate-700",
  down: "bg-purple-500/25 text-purple-200 border-purple-500/40",
  agree: "bg-emerald-500/20 text-emerald-200 border-emerald-500/40",
  conflict: "bg-yellow-500/30 text-yellow-100 border-yellow-400/60 font-bold",
  neutral: "bg-slate-800/70 text-slate-400 border-slate-700/70",
  unavailable: "bg-slate-900 text-slate-500 border-slate-800",
};

export const InspectionDrawer: React.FC<Props> = ({
  detail,
  loading,
  onClose,
  onOpenCase,
  readOnly,
}) => {
  const [chartMode, setChartMode] = useState<"history" | "diurnal">("history");

  // Keyboard accessibility: Esc closes the slide-over drawer.
  useEffect(() => {
    if (!detail && !loading) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [detail, loading, onClose]);

  if (!detail && !loading) return null;

  const item = detail?.item;
  const exp = item?.explanation;
  const series = detail?.series ?? [];
  const firstSynDate = series.find((p) => p.is_synthetic)?.date;
  const lastSynDate = [...series].reverse().find((p) => p.is_synthetic)?.date;
  const chartData = series.map((p) => ({
    label: p.is_point_in_time ? `${p.date.slice(5)} 18Z` : p.date.slice(5),
    date: p.date,
    nightFlow: p.night_flow_kl_h,
    apparentLoss: p.apparent_loss_kl ?? 0,
    isSynthetic: p.is_synthetic,
    source: p.source,
    flags: p.data_quality_flags.join("|"),
  }));

  const diurnalData = (detail?.diurnal_profile ?? []).map((val, utcH) => {
    const localH = (utcH + 6) % 24;
    return {
      hour: `${String(localH).padStart(2, "0")}:00`,
      flow: Number(val.toFixed(2)),
    };
  });

  const stale = detail?.staleness_marker;

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-[#0B1120]/75 backdrop-blur-sm"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label="DMA Deep Inspection Drawer"
        className="animate-drawer-in flex h-full w-full max-w-[760px] flex-col border-l border-slate-700/80 bg-[#0B1120] shadow-2xl"
      >
        {/* Sticky Drawer Header */}
        <div className="flex items-start justify-between gap-3 border-b border-slate-800 bg-[#111827] px-5 py-4">
          {loading || !item || !exp ? (
            <div className="flex-1 space-y-2">
              <div className="h-5 w-48 animate-pulse rounded bg-slate-800" />
              <div className="h-3.5 w-72 animate-pulse rounded bg-slate-800/70" />
            </div>
          ) : (
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded-md bg-cyan-500/20 px-2 py-0.5 font-mono text-xs font-bold tabular-nums text-cyan-200 ring-1 ring-cyan-500/40">
                  RANK #{item.rank}
                </span>
                <h2 className="font-mono text-lg font-bold text-white">
                  {item.dma_id}
                </h2>
                <span className="text-sm font-medium text-slate-300">
                  {item.dma_name}
                </span>
              </div>
              <p className="mt-1 text-xs text-slate-300">{exp.pattern_label}</p>
              <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px] tabular-nums">
                <span className="rounded-md bg-slate-800/90 px-2 py-0.5 font-mono text-white">
                  Score: <strong>{item.priority_score.toFixed(1)}</strong>/100
                </span>
                <span
                  className={`rounded-md px-2 py-0.5 font-mono font-semibold ${
                    item.confidence >= 0.7
                      ? "bg-emerald-500/20 text-emerald-200"
                      : item.confidence >= 0.5
                      ? "bg-amber-500/20 text-amber-200"
                      : "bg-rose-500/20 text-rose-200"
                  }`}
                >
                  Confidence: {Math.round(item.confidence * 100)}%
                </span>
                {item.review_required && (
                  <span className="rounded-md bg-amber-500/25 px-2 py-0.5 font-semibold text-amber-100 ring-1 ring-amber-400/40">
                    Human Review Required
                  </span>
                )}
                <span className="rounded-md bg-slate-900 px-2 py-0.5 font-mono text-slate-400 ring-1 ring-slate-800">
                  auto_dispatch: false
                </span>
              </div>
            </div>
          )}

          <div className="flex shrink-0 items-center gap-2">
            {item && (
              <button
                disabled={readOnly}
                title={
                  readOnly
                    ? "Disabled during DB Read-Only Snapshot mode"
                    : "Open a human-owned investigation case for this DMA"
                }
                onClick={() =>
                  onOpenCase(
                    item.dma_id,
                    item.pattern,
                    item.safe_next_step,
                    item.rank
                  )
                }
                className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-3.5 py-2 text-xs font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:cursor-not-allowed disabled:opacity-40"
              >
                <FolderPlus className="h-3.5 w-3.5" />
                Open Investigation Case
              </button>
            )}
            <button
              onClick={onClose}
              title="Close drawer (Esc)"
              className="rounded-lg border border-slate-700 bg-slate-800 p-2 text-slate-300 transition hover:bg-slate-700 hover:text-white"
              aria-label="Close drawer"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Scrollable Drawer Body */}
        {loading && !item ? (
          <div className="space-y-4 p-5">
            <div className="h-28 animate-pulse rounded-xl bg-slate-800/50" />
            <div className="h-44 animate-pulse rounded-xl bg-slate-800/50" />
            <div className="h-56 animate-pulse rounded-xl bg-slate-800/50" />
          </div>
        ) : (
          item &&
          exp && (
            <div className="flex-1 space-y-5 overflow-y-auto p-5">
              {/* Hero Bilingual Decision Block: Bangla Alert Card */}
              <section className="rounded-xl border border-emerald-500/35 bg-emerald-950/25 p-4">
                <div className="mb-2 flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-300">
                    <Languages className="h-4 w-4" />
                    বাংলা সতর্কবার্তা (Grounded Bangla Operator Alert — Role 5)
                  </span>
                  <span className="rounded bg-emerald-500/15 px-1.5 py-0.5 font-mono text-[10px] text-emerald-300 ring-1 ring-emerald-500/30">
                    assert_safe: PASS
                  </span>
                </div>
                <p className="font-bengali text-[15px] text-emerald-50">
                  {exp.bangla_alert}
                </p>
              </section>

              {/* Multi-Cause Separation Highlight (Scenario D) */}
              {exp.multi_cause_narrative && (
                <section className="rounded-xl border border-rose-500/45 bg-rose-950/30 p-4 text-xs text-rose-100">
                  <div className="mb-1.5 flex items-center gap-1.5 font-semibold text-rose-300">
                    <Sparkles className="h-4 w-4" />
                    Multi-Cause Separation (Daytime Heat Demand vs Persistent Leak)
                  </div>
                  <p className="leading-relaxed">{exp.multi_cause_narrative}</p>
                </section>
              )}

              {/* Degraded Telemetry Preservation Highlight (Scenario C) */}
              {stale &&
                (stale.feed_state === "stale" ||
                  stale.feed_state === "offline") && (
                  <section className="rounded-xl border border-amber-500/50 bg-amber-950/30 p-4 text-xs text-amber-100">
                    <div className="mb-2 flex items-center gap-1.5 font-semibold text-amber-300">
                      <Radio className="h-4 w-4" />
                      Degraded Telemetry State ({stale.feed_state.toUpperCase()} —{" "}
                      {Math.round(stale.lag_minutes ?? 0)} min lag)
                    </div>
                    <div className="grid grid-cols-1 gap-1.5 font-mono text-[11px] tabular-nums sm:grid-cols-2">
                      <div>
                        Last Live At: {formatUtcAndLocal(stale.last_live_at)}
                      </div>
                      <div>
                        Original Metric TS:{" "}
                        {formatUtcAndLocal(item.observation_ts)}
                      </div>
                      <div>
                        Quality Overlay TS: {formatUtcAndLocal(stale.overlay_ts)}
                      </div>
                      <div>
                        Overlay Flags: {stale.overlay_flags.join(", ") || "—"}
                      </div>
                    </div>
                    {item.last_known_metrics && (
                      <div className="mt-2 rounded-md bg-amber-950/50 px-2.5 py-1.5 font-mono text-[11px] tabular-nums text-amber-200">
                        Retained last known readings: Night Flow{" "}
                        <strong>
                          {item.last_known_metrics.night_flow_kl_h} kL/h
                        </strong>{" "}
                        · Metered{" "}
                        <strong>
                          {item.last_known_metrics.metered_consumption_kl} kL
                        </strong>{" "}
                        · Inflow{" "}
                        <strong>{item.last_known_metrics.inflow_kl} kL</strong>
                      </div>
                    )}
                  </section>
                )}

              {/* Grounded English Decision Card */}
              <section className="rounded-xl border border-slate-800 bg-[#111827] p-4 text-xs">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono text-xs font-bold text-cyan-300">
                    {exp.headline}
                  </span>
                  <span className="rounded bg-slate-900 px-2 py-0.5 font-mono text-[10px] text-slate-400 ring-1 ring-slate-800">
                    Underlying: {exp.underlying_pattern}
                  </span>
                </div>

                <div className="space-y-3">
                  <div>
                    <div className="mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                      Grounded Evidence (Bound to Stored Database Fields)
                    </div>
                    <ul className="space-y-1.5">
                      {exp.evidence.map((ev, i) => (
                        <li
                          key={i}
                          className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-[#0B1120] px-3 py-2 text-slate-200 ring-1 ring-slate-800/80"
                        >
                          <span>• {ev.text}</span>
                          <code className="text-[10px] text-cyan-400/85">
                            {ev.field}
                          </code>
                        </li>
                      ))}
                    </ul>
                  </div>

                  <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                    <div className="rounded-lg border border-slate-800 bg-[#0B1120] p-3">
                      <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                        Operational Impact
                      </div>
                      <div className="mt-1 leading-relaxed text-slate-100">
                        {exp.impact}
                      </div>
                    </div>
                    <div className="rounded-lg border border-cyan-500/35 bg-cyan-950/20 p-3">
                      <div className="text-[10px] font-semibold uppercase tracking-wider text-cyan-300">
                        Recommended Safe Next Step
                      </div>
                      <div className="mt-1 font-medium leading-relaxed text-cyan-100">
                        {exp.safe_next_step_text}
                      </div>
                      <div className="mt-1.5 font-mono text-[10px] text-slate-300">
                        Crew: {item.crew_recommendation}
                      </div>
                    </div>
                  </div>

                  {exp.caveats.length > 0 && (
                    <div className="rounded-lg border border-amber-500/35 bg-amber-950/20 p-3">
                      <div className="mb-1 flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-amber-300">
                        <AlertTriangle className="h-3.5 w-3.5" />
                        Uncertainty &amp; Caveats
                      </div>
                      <ul className="space-y-1 text-amber-100">
                        {exp.caveats.map((c, i) => (
                          <li key={i}>• {c}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                    <div className="rounded-lg border border-slate-800 bg-[#0B1120] p-3">
                      <div className="mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                        Alternatives Considered
                      </div>
                      <ul className="space-y-1 text-slate-300">
                        {exp.alternatives_considered.map((a, i) => (
                          <li key={i}>• {a}</li>
                        ))}
                      </ul>
                    </div>
                    <div className="rounded-lg border border-slate-800 bg-[#0B1120] p-3">
                      <div className="mb-1.5 flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-emerald-300">
                        <UserCheck className="h-3.5 w-3.5" />
                        What Humans Still Decide
                      </div>
                      <ul className="space-y-1 text-slate-300">
                        {exp.human_decisions.map((h, i) => (
                          <li key={i}>• {h}</li>
                        ))}
                      </ul>
                    </div>
                  </div>
                </div>
              </section>

              {/* 4 Quantitative Role Cards */}
              <section className="rounded-xl border border-slate-800 bg-[#111827] p-4">
                <div className="mb-3 flex items-center justify-between text-xs">
                  <h3 className="font-semibold text-white">
                    Quantitative Intelligence Roles &amp; Active Fusion Weights
                  </h3>
                  <span className="font-mono text-[10px] text-slate-400">
                    Re-normalized to 100% across live roles
                  </span>
                </div>
                <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                  {ROLE_META.map((rm) => {
                    const ro = item.roles?.[rm.key];
                    const weightPct = Math.round(
                      (item.weights?.[rm.key] ?? 0) * 100
                    );
                    const scorePct = Math.round((ro?.score ?? 0) * 100);
                    const confPct = Math.round(
                      (ro?.effective_confidence ?? ro?.confidence ?? 0) * 100
                    );
                    const isDown = ro?.status === "down";

                    return (
                      <div
                        key={rm.key}
                        className={`rounded-lg border p-3 text-xs ${
                          isDown
                            ? "border-purple-500/45 bg-purple-950/25"
                            : ro?.status === "degraded"
                            ? "border-amber-500/45 bg-amber-950/20"
                            : "border-slate-800 bg-[#0B1120]"
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-slate-200">
                            {rm.label}
                          </span>
                          <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] tabular-nums text-slate-300">
                            w={weightPct}%
                          </span>
                        </div>
                        <div className="mt-2 flex items-center gap-2.5">
                          <div className="h-2 flex-1 overflow-hidden rounded-full bg-slate-800">
                            <div
                              className={`h-full transition-all duration-300 ${
                                isDown ? "bg-purple-500/40" : rm.color
                              }`}
                              style={{ width: `${scorePct}%` }}
                            />
                          </div>
                          <span className="w-11 text-right font-mono text-xs font-bold tabular-nums text-white">
                            {isDown ? "DOWN" : `${scorePct}`}
                          </span>
                        </div>
                        <div className="mt-1.5 flex items-center justify-between font-mono text-[10px] tabular-nums text-slate-400">
                          <span>Status: {ro?.status ?? "unknown"}</span>
                          <span>
                            Conf: {confPct}%
                            {ro?.effective_confidence != null &&
                            ro.effective_confidence < ro.confidence
                              ? ` (from ${Math.round(ro.confidence * 100)}%)`
                              : ""}
                          </span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </section>

              {/* 4x4 Signal Agreement vs Conflict Matrix */}
              {Object.keys(item.agreement_matrix ?? {}).length > 0 && (
                <section className="rounded-xl border border-slate-800 bg-[#111827] p-4 text-xs">
                  <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
                    <h3 className="flex items-center gap-1.5 font-semibold text-white">
                      <GitCompare className="h-4 w-4 text-cyan-400" />
                      Signal Agreement vs Conflict Matrix
                    </h3>
                    {item.conflict_detected ? (
                      <span className="inline-flex items-center gap-1 rounded-md bg-yellow-500/20 px-2 py-0.5 font-mono text-[10px] text-yellow-200 ring-1 ring-yellow-400/50">
                        <ShieldAlert className="h-3 w-3" />
                        {item.conflict_reason}
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 rounded-md bg-emerald-500/15 px-2 py-0.5 font-mono text-[10px] text-emerald-300">
                        <CheckCircle2 className="h-3 w-3" />
                        Signals aligned / no conflict
                      </span>
                    )}
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full border-collapse text-center font-mono text-[11px]">
                      <thead>
                        <tr className="text-slate-400">
                          <th className="p-1.5 text-left">Role</th>
                          {ROLE_META.map((r) => (
                            <th key={r.key} className="p-1.5">
                              {r.key
                                .replace("_ranker", "")
                                .replace("_nlp", "")}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {ROLE_META.map((r1) => (
                          <tr key={r1.key}>
                            <td className="p-1.5 text-left text-slate-300">
                              {r1.key
                                .replace("_ranker", "")
                                .replace("_nlp", "")}
                            </td>
                            {ROLE_META.map((r2) => {
                              const val =
                                item.agreement_matrix?.[r1.key]?.[r2.key] ??
                                "neutral";
                              return (
                                <td key={r2.key} className="p-1">
                                  <span
                                    className={`block rounded border px-1.5 py-0.5 ${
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
                </section>
              )}

              {/* Recharts 35-Day Trend + 24-Hour Diurnal Curve */}
              {chartData.length > 0 && (
                <section className="rounded-xl border border-slate-800 bg-[#111827] p-4">
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h3 className="text-xs font-semibold text-white">
                        {chartMode === "history"
                          ? "28-Day Synthetic Backfill vs Starter & Live Scenario History"
                          : "Derived 24-Hour Diurnal Flow Profile (UTC+6 Local)"}
                      </h3>
                      <p className="text-[11px] text-slate-400">
                        {chartMode === "history"
                          ? "Shaded window = synthetic_backfill baseline; unshaded = starter / live scenario observations"
                          : "Minimum overnight flow anchored at 03:00 local; 24h sum equals daily inflow_kl"}
                      </p>
                    </div>
                    <div className="flex rounded-lg bg-[#0B1120] p-0.5 text-[11px] ring-1 ring-slate-800">
                      <button
                        onClick={() => setChartMode("history")}
                        className={`rounded-md px-2.5 py-1 font-medium transition ${
                          chartMode === "history"
                            ? "bg-cyan-500/20 text-cyan-200"
                            : "text-slate-400 hover:text-slate-200"
                        }`}
                      >
                        35d Trend
                      </button>
                      <button
                        onClick={() => setChartMode("diurnal")}
                        className={`rounded-md px-2.5 py-1 font-medium transition ${
                          chartMode === "diurnal"
                            ? "bg-cyan-500/20 text-cyan-200"
                            : "text-slate-400 hover:text-slate-200"
                        }`}
                      >
                        24h Diurnal
                      </button>
                    </div>
                  </div>

                  <div className="h-60 w-full">
                    {chartMode === "history" ? (
                      <ResponsiveContainer width="100%" height="100%">
                        <ComposedChart data={chartData}>
                          <CartesianGrid
                            strokeDasharray="3 3"
                            stroke="#1e293b"
                          />
                          <XAxis
                            dataKey="label"
                            tick={{ fill: "#94a3b8", fontSize: 10 }}
                            interval="preserveStartEnd"
                          />
                          <YAxis
                            yAxisId="left"
                            tick={{ fill: "#38bdf8", fontSize: 10 }}
                            label={{
                              value: "Night Flow (kL/h)",
                              angle: -90,
                              position: "insideLeft",
                              fill: "#38bdf8",
                              fontSize: 10,
                            }}
                          />
                          <YAxis
                            yAxisId="right"
                            orientation="right"
                            tick={{ fill: "#fb923c", fontSize: 10 }}
                            label={{
                              value: "Apparent Loss (kL/d)",
                              angle: 90,
                              position: "insideRight",
                              fill: "#fb923c",
                              fontSize: 10,
                            }}
                          />
                          <Tooltip
                            contentStyle={{
                              backgroundColor: "#0f172a",
                              borderColor: "#334155",
                              borderRadius: "8px",
                              fontSize: "11px",
                            }}
                          />
                          {firstSynDate && lastSynDate && (
                            <ReferenceArea
                              yAxisId="left"
                              x1={firstSynDate.slice(5)}
                              x2={lastSynDate.slice(5)}
                              fill="#334155"
                              fillOpacity={0.28}
                            />
                          )}
                          {detail?.baseline_night_flow_kl_h != null && (
                            <ReferenceLine
                              yAxisId="left"
                              y={detail.baseline_night_flow_kl_h}
                              stroke="#38bdf8"
                              strokeDasharray="4 4"
                              label={{
                                value: `28d Base ${detail.baseline_night_flow_kl_h}`,
                                fill: "#7dd3fc",
                                fontSize: 10,
                                position: "insideTopLeft",
                              }}
                            />
                          )}
                          {stale?.overlay_ts && chartData.length > 0 && (
                            <ReferenceLine
                              yAxisId="left"
                              x={chartData[chartData.length - 1].label}
                              stroke="#f59e0b"
                              strokeWidth={2}
                              strokeDasharray="3 3"
                              label={{
                                value: `STALE (${Math.round(
                                  stale.lag_minutes ?? 0
                                )}m)`,
                                fill: "#fbbf24",
                                fontSize: 10,
                                position: "top",
                              }}
                            />
                          )}
                          <Area
                            yAxisId="right"
                            type="monotone"
                            dataKey="apparentLoss"
                            name="Apparent Loss (kL/d)"
                            stroke="#fb923c"
                            fill="#fb923c"
                            fillOpacity={0.18}
                          />
                          <Line
                            yAxisId="left"
                            type="monotone"
                            dataKey="nightFlow"
                            name="Night Flow (kL/h)"
                            stroke="#38bdf8"
                            strokeWidth={2.5}
                            dot={{ r: 2 }}
                          />
                        </ComposedChart>
                      </ResponsiveContainer>
                    ) : (
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={diurnalData}>
                          <CartesianGrid
                            strokeDasharray="3 3"
                            stroke="#1e293b"
                          />
                          <XAxis
                            dataKey="hour"
                            tick={{ fill: "#94a3b8", fontSize: 10 }}
                            interval={2}
                          />
                          <YAxis tick={{ fill: "#38bdf8", fontSize: 10 }} />
                          <Tooltip
                            contentStyle={{
                              backgroundColor: "#0f172a",
                              borderColor: "#334155",
                              borderRadius: "8px",
                              fontSize: "11px",
                            }}
                          />
                          <Bar
                            dataKey="flow"
                            name="Estimated Flow (kL/h)"
                            fill="#06b6d4"
                            radius={[4, 4, 0, 0]}
                          />
                        </BarChart>
                      </ResponsiveContainer>
                    )}
                  </div>
                </section>
              )}
            </div>
          )
        )}
      </div>
    </div>
  );
};
