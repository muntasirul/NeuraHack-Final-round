import React, { useRef, useState } from "react";
import {
  Activity,
  Award,
  CheckCircle2,
  ExternalLink,
  FileWarning,
  Gauge,
  Languages,
  Send,
  Server,
  Terminal,
  Upload,
  XCircle,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../api";
import type { HealthResponse, QuarantineRow } from "../types";

interface Props {
  health: HealthResponse | null;
  summary: any;
  logs: any[];
  quarantine: QuarantineRow[];
  loadTest: any;
  validation: any;
  readOnly: boolean;
  onUploadCsv: (file: File) => Promise<void>;
}

const NLP_PRESETS = [
  "মিরপুর ১০ এ মেইন পাইপ ফেটে পরিষ্কার পানি বের হচ্ছে",
  "জলাবদ্ধতা না, ধানমন্ডি ২৭-এ সকাল থেকে পানি নেই",
  "beribadh road e panir chap khub kom, shower e matro trickle",
  "Mirpur e pani nai (ambiguous bare area test)",
];

export const ObservabilityView: React.FC<Props> = ({
  health,
  summary,
  logs,
  quarantine,
  loadTest,
  validation,
  readOnly,
  onUploadCsv,
}) => {
  const fileRef = useRef<HTMLInputElement | null>(null);
  const [uploading, setUploading] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [nlpText, setNlpText] = useState(NLP_PRESETS[0]);
  const [nlpLoading, setNlpLoading] = useState(false);
  const [nlpResult, setNlpResult] = useState<any>(null);
  const [nlpError, setNlpError] = useState<string | null>(null);

  const runNlpPreview = async (sample?: string) => {
    const text = (sample ?? nlpText).trim();
    if (!text) return;
    if (sample !== undefined) setNlpText(sample);
    setNlpLoading(true);
    setNlpError(null);
    try {
      const res = await api.previewNlp(text);
      setNlpResult(res);
    } catch (err: any) {
      setNlpError(err?.message ?? String(err));
    } finally {
      setNlpLoading(false);
    }
  };

  const roleChartData = Object.entries(summary?.roles ?? {}).map(
    ([role, info]: [string, any]) => ({
      role,
      latency_ms: Number(info.latency_ms ?? 0),
    })
  );

  const processFile = async (f: File) => {
    setUploading(true);
    try {
      await onUploadCsv(f);
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  return (
    <div className="space-y-5">
      {/* Row 1: 5 Component /health Status Tiles */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
        {[
          { label: "Overall Status", val: health?.status ?? "unknown" },
          { label: "SQLite WAL DB", val: health?.components.db ?? "unknown" },
          {
            label: "Model Service",
            val: health?.components.model_service ?? "unknown",
          },
          { label: "Ingest Feed", val: health?.components.ingest ?? "unknown" },
          {
            label: "Snapshot Cache",
            val: health?.components.cache ?? "unknown",
          },
        ].map((tile) => {
          const good = tile.val === "ok" || tile.val === "warm";
          return (
            <div
              key={tile.label}
              className={`rounded-xl border p-3.5 shadow-sm ${
                good
                  ? "border-emerald-200 bg-white"
                  : "border-amber-300 bg-amber-50/70"
              }`}
            >
              <div className="flex items-center justify-between text-xs text-slate-500">
                <span>{tile.label}</span>
                {good ? (
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                ) : (
                  <XCircle className="h-4 w-4 text-amber-600" />
                )}
              </div>
              <div
                className={`mt-1 font-mono text-sm font-bold uppercase ${
                  good ? "text-slate-900" : "text-amber-900"
                }`}
              >
                {tile.val}
              </div>
            </div>
          );
        })}
      </div>

      {/* Row 2: Live API Metrics + Horizontal Per-Role Latency Bar Chart */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm lg:col-span-5">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="flex items-center gap-1.5 text-xs font-bold text-slate-900">
              <Gauge className="h-4 w-4 text-sky-600" />
              Live API Metrics &amp; Prometheus
            </h3>
            <a
              href="/api/v1/metrics"
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 font-mono text-[11px] font-medium text-sky-700 hover:underline"
            >
              /api/v1/metrics <ExternalLink className="h-3 w-3" />
            </a>
          </div>
          <div className="grid grid-cols-2 gap-2.5 text-xs tabular-nums sm:grid-cols-3">
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5">
              <div className="text-[10px] text-slate-500">Total Requests</div>
              <div className="mt-0.5 font-mono text-lg font-bold text-slate-900">
                {summary?.total_requests ?? 0}
              </div>
            </div>
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5">
              <div className="text-[10px] text-slate-500">P50 / P95 (ms)</div>
              <div className="mt-0.5 font-mono text-lg font-bold text-sky-700">
                {summary?.latency_ms?.p50 ?? 0} / {summary?.latency_ms?.p95 ?? 0}
              </div>
            </div>
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5">
              <div className="text-[10px] text-slate-500">5xx Errors</div>
              <div className="mt-0.5 font-mono text-lg font-bold text-rose-600">
                {summary?.total_5xx_errors ?? 0}
              </div>
            </div>
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5">
              <div className="text-[10px] text-slate-500">Quarantined Rows</div>
              <div className="mt-0.5 font-mono text-lg font-bold text-amber-700">
                {summary?.quarantine_rows ?? quarantine.length}
              </div>
            </div>
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5">
              <div className="text-[10px] text-slate-500">Fallback Triggers</div>
              <div className="mt-0.5 font-mono text-lg font-bold text-purple-700">
                {summary?.total_fallback_triggers ?? 0}
              </div>
            </div>
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5">
              <div className="text-[10px] text-slate-500">Degraded DMAs</div>
              <div className="mt-0.5 font-mono text-lg font-bold text-amber-700">
                {summary?.degraded_dmas ?? 0}
              </div>
            </div>
          </div>

          <div className="mt-3 flex flex-wrap gap-1.5">
            {Object.entries(health?.components.roles ?? {}).map(([r, st]) => (
              <span
                key={r}
                className={`rounded-md border px-2 py-0.5 font-mono text-[10px] font-medium ${
                  st === "ok"
                    ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                    : "border-rose-200 bg-rose-50 text-rose-700"
                }`}
              >
                {r}: {st}
              </span>
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm lg:col-span-7">
          <div className="mb-2 flex items-center justify-between">
            <h3 className="flex items-center gap-1.5 text-xs font-bold text-slate-900">
              <Activity className="h-4 w-4 text-sky-600" />
              Per-Role Execution Latency (ms)
            </h3>
            <span className="font-mono text-[10px] text-slate-500">
              5-Role CPU-Only Pipeline
            </span>
          </div>
          <div className="h-52 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={roleChartData}
                layout="vertical"
                margin={{ left: 20, right: 16 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis
                  type="number"
                  tick={{ fill: "#0284c7", fontSize: 11 }}
                  unit=" ms"
                />
                <YAxis
                  type="category"
                  dataKey="role"
                  width={100}
                  tick={{ fill: "#334155", fontSize: 11 }}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#ffffff",
                    borderColor: "#cbd5e1",
                    borderRadius: "8px",
                    fontSize: "11px",
                  }}
                />
                <Bar
                  dataKey="latency_ms"
                  name="Latency (ms)"
                  fill="#0284c7"
                  radius={[0, 4, 4, 0]}
                  barSize={18}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Row 2.5: Model Validation, Calibration & Live Bilingual NLP Tester */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Validation, Calibration & 5-Fold CV Card */}
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm lg:col-span-7">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h3 className="flex items-center gap-1.5 text-xs font-bold text-slate-900">
              <Award className="h-4 w-4 text-emerald-600" />
              Offline Model Validation, Calibration &amp; 5-Fold CV
            </h3>
            {validation?.available && (
              <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 font-mono text-[10px] font-semibold text-emerald-700">
                {validation.tagged_rows?.filter((r: any) => r.passed).length ?? 0}/
                {validation.tagged_rows?.length ?? 0} Tagged ·{" "}
                {validation.holdout?.filter((r: any) => r.passed).length ?? 0}/
                {validation.holdout?.length ?? 0} Holdout
              </span>
            )}
          </div>
          {!validation?.available ? (
            <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 p-4 text-xs text-slate-500">
              Run <code>scripts/evaluate_offline.py</code> to populate validation metrics.
            </div>
          ) : (
            <div className="space-y-3">
              <div className="grid grid-cols-3 gap-2 text-xs tabular-nums sm:grid-cols-6">
                {[
                  {
                    label: "PR-AUC",
                    val: validation.synthetic_stress?.pr_auc?.toFixed(4),
                    cls: "text-emerald-700",
                  },
                  {
                    label: "F1 Score",
                    val: validation.synthetic_stress?.f1?.toFixed(4),
                    cls: "text-emerald-700",
                  },
                  {
                    label: "NDCG@3",
                    val: validation.synthetic_stress?.ndcg_at_3?.toFixed(4),
                    cls: "text-sky-700",
                  },
                  {
                    label: "Brier",
                    val: validation.synthetic_stress?.brier_score?.toFixed(4),
                    cls: "text-sky-700",
                  },
                  {
                    label: "ECE",
                    val: validation.synthetic_stress?.ece?.toFixed(4),
                    cls: "text-indigo-700",
                  },
                  {
                    label: "Billing Acc",
                    val: validation.synthetic_stress?.billing_artifact_accuracy?.toFixed(2),
                    cls: "text-slate-900",
                  },
                ].map((m) => (
                  <div
                    key={m.label}
                    className="rounded-lg border border-slate-200 bg-slate-50 p-2 text-center"
                  >
                    <div className="text-[10px] text-slate-500">{m.label}</div>
                    <div className={`mt-0.5 font-mono text-sm font-bold ${m.cls}`}>
                      {m.val ?? "—"}
                    </div>
                  </div>
                ))}
              </div>

              {validation.model_cv && (
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  <div className="rounded-lg border border-slate-200 bg-slate-50/80 p-2.5 text-[11px]">
                    <div className="font-semibold text-slate-900">
                      Role 4: Monotonic Impact Ranker (HGB)
                    </div>
                    <div className="mt-1 flex flex-wrap gap-x-3 gap-y-0.5 font-mono text-[10.5px] text-slate-600">
                      <span>
                        5-Fold CV R²:{" "}
                        <strong className="text-emerald-700">
                          {validation.model_cv.impact_ranker?.cv5_r2?.toFixed(4)}
                        </strong>
                      </span>
                      <span>
                        Spearman:{" "}
                        <strong className="text-sky-700">
                          {validation.model_cv.impact_ranker?.cv5_spearman?.toFixed(4)}
                        </strong>
                      </span>
                      <span>
                        MAE: {validation.model_cv.impact_ranker?.cv5_mae?.toFixed(4)}
                      </span>
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-200 bg-slate-50/80 p-2.5 text-[11px]">
                    <div className="font-semibold text-slate-900">
                      Role 3: Bilingual Citizen NLP (Calibrated LR)
                    </div>
                    <div className="mt-1 flex flex-wrap gap-x-3 gap-y-0.5 font-mono text-[10.5px] text-slate-600">
                      <span>
                        5-Fold CV Acc:{" "}
                        <strong className="text-emerald-700">
                          {(
                            (validation.model_cv.intent_classifier?.cv5_accuracy ?? 0) *
                            100
                          ).toFixed(1)}
                          %
                        </strong>
                      </span>
                      <span>
                        Macro-F1:{" "}
                        <strong className="text-sky-700">
                          {(
                            (validation.model_cv.intent_classifier?.cv5_macro_f1 ?? 0) *
                            100
                          ).toFixed(1)}
                          %
                        </strong>
                      </span>
                      <span>n={validation.model_cv.intent_classifier?.train_samples}</span>
                    </div>
                  </div>
                </div>
              )}

              {validation.synthetic_stress?.ablation_ndcg_at_3 && (
                <div className="flex flex-wrap items-center gap-2 text-[10.5px] text-slate-600">
                  <span className="font-semibold text-slate-700">Ablation NDCG@3:</span>
                  <span className="rounded bg-emerald-50 px-1.5 py-0.5 font-mono text-emerald-800 ring-1 ring-emerald-200">
                    Full 4-Role{" "}
                    {validation.synthetic_stress.ablation_ndcg_at_3.full_4_role_fusion?.toFixed(
                      4
                    )}
                  </span>
                  <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-slate-700">
                    No-Temporal{" "}
                    {validation.synthetic_stress.ablation_ndcg_at_3.no_temporal_3_roles?.toFixed(
                      4
                    )}
                  </span>
                  <span className="rounded bg-amber-50 px-1.5 py-0.5 font-mono text-amber-800 ring-1 ring-amber-200">
                    Fallback{" "}
                    {validation.synthetic_stress.ablation_ndcg_at_3.deterministic_fallback?.toFixed(
                      4
                    )}
                  </span>
                </div>
              )}
            </div>
          )}
        </div>

        {/* Interactive Live Bangla/Banglish/English Citizen NLP Tester */}
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm lg:col-span-5">
          <div className="mb-2 flex items-center justify-between">
            <h3 className="flex items-center gap-1.5 text-xs font-bold text-slate-900">
              <Languages className="h-4 w-4 text-sky-600" />
              Live Bilingual NLP &amp; Geo Tester
            </h3>
            <span className="font-mono text-[10px] text-slate-500">
              BN · Banglish · EN
            </span>
          </div>
          <div className="flex gap-1.5">
            <input
              type="text"
              value={nlpText}
              onChange={(e) => setNlpText(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") runNlpPreview();
              }}
              placeholder="Type any Bangla, Banglish, or English water complaint..."
              className="font-bengali flex-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 focus:border-sky-500 focus:outline-none focus:ring-1 focus:ring-sky-500"
            />
            <button
              type="button"
              disabled={readOnly || nlpLoading}
              onClick={() => runNlpPreview()}
              className="inline-flex items-center gap-1 rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-sky-700 disabled:opacity-40"
            >
              <Send className="h-3.5 w-3.5" />
              Test
            </button>
          </div>
          <div className="mt-2 flex flex-wrap gap-1">
            {NLP_PRESETS.map((p, idx) => (
              <button
                key={idx}
                type="button"
                disabled={readOnly || nlpLoading}
                onClick={() => runNlpPreview(p)}
                className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-[10px] text-slate-600 transition hover:border-sky-300 hover:bg-sky-50 hover:text-sky-800"
              >
                Sample {idx + 1}
              </button>
            ))}
          </div>

          {nlpError && (
            <div className="mt-2 rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-1.5 text-[11px] text-rose-800">
              {nlpError}
            </div>
          )}

          {nlpResult && (
            <div className="mt-2.5 space-y-2 rounded-lg border border-slate-200 bg-slate-50/90 p-2.5 text-[11px]">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="rounded bg-sky-100 px-1.5 py-0.5 font-mono text-[10px] font-semibold uppercase text-sky-800">
                  lang: {nlpResult.detected_language}
                </span>
                <span className="rounded bg-emerald-100 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-emerald-800">
                  intent: {(nlpResult.intents ?? []).join(", ")}
                </span>
                <span
                  className={`rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold ${
                    nlpResult.location?.needs_review
                      ? "bg-amber-100 text-amber-800"
                      : "bg-slate-200 text-slate-800"
                  }`}
                >
                  DMA: {nlpResult.location?.resolved_dma_id ?? "Needs Review"} (
                  {Math.round((nlpResult.location?.geo_confidence ?? 0) * 100)}%)
                </span>
                {nlpResult.negated_waterlogging && (
                  <span className="rounded bg-purple-100 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-purple-800">
                    negation guard active
                  </span>
                )}
              </div>
              <div className="space-y-1">
                {Object.entries(nlpResult.calibrated_probabilities ?? {}).map(
                  ([cls, prob]: [string, any]) => (
                    <div key={cls} className="flex items-center gap-2 font-mono text-[10px]">
                      <span className="w-24 text-slate-600">{cls}</span>
                      <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-slate-200">
                        <div
                          className="h-full rounded-full bg-sky-600"
                          style={{ width: `${Math.round(Number(prob) * 100)}%` }}
                        />
                      </div>
                      <span className="w-9 text-right tabular-nums text-slate-700">
                        {Math.round(Number(prob) * 100)}%
                      </span>
                    </div>
                  )
                )}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Row 3: Automated Load-Test Benchmark Table */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h3 className="flex items-center gap-1.5 text-xs font-bold text-slate-900">
            <Server className="h-4 w-4 text-emerald-600" />
            Automated Load-Test Benchmark (`scripts/load_test.py`)
          </h3>
          {loadTest?.available && (
            <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 font-mono text-[10px] font-medium text-emerald-700">
              {loadTest.target_environment ?? loadTest.base_url}
            </span>
          )}
        </div>
        {!loadTest?.available ? (
          <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 p-4 text-xs text-slate-500">
            Run <code>scripts/load_test.py</code> to populate benchmark metrics.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left font-mono text-xs tabular-nums">
              <thead className="border-b border-slate-200 bg-slate-50 text-[11px] text-slate-500">
                <tr>
                  <th className="px-3 py-2">Endpoint</th>
                  <th className="px-3 py-2 text-right">Concurrency</th>
                  <th className="px-3 py-2 text-right">Requests</th>
                  <th className="px-3 py-2 text-right">RPS</th>
                  <th className="px-3 py-2 text-right">P50 (ms)</th>
                  <th className="px-3 py-2 text-right">P95 (ms)</th>
                  <th className="px-3 py-2 text-right">P99 (ms)</th>
                  <th className="px-3 py-2 text-right">Error Rate</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-slate-800">
                {(loadTest.benchmarks ?? []).map((b: any, i: number) => (
                  <tr key={i} className="hover:bg-slate-50">
                    <td className="px-3 py-2 font-semibold text-sky-700">
                      {b.endpoint}
                    </td>
                    <td className="px-3 py-2 text-right">{b.concurrency}</td>
                    <td className="px-3 py-2 text-right">{b.total_requests}</td>
                    <td className="px-3 py-2 text-right font-bold text-emerald-700">
                      {b.rps}
                    </td>
                    <td className="px-3 py-2 text-right">{b.p50_ms}</td>
                    <td className="px-3 py-2 text-right">{b.p95_ms}</td>
                    <td className="px-3 py-2 text-right">{b.p99_ms}</td>
                    <td className="px-3 py-2 text-right font-semibold text-emerald-700">
                      {(Number(b.error_rate) * 100).toFixed(2)}%
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Row 4: Quarantine Log + Live PII-Redacted JSON Log Stream */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm xl:col-span-6">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-50/80 px-4 py-2.5">
            <h3 className="flex items-center gap-1.5 text-xs font-bold text-slate-900">
              <FileWarning className="h-4 w-4 text-rose-600" />
              Rejected Ingest Quarantine ({quarantine.length})
            </h3>
            <div
              onDragOver={(e) => {
                e.preventDefault();
                if (!readOnly) setDragOver(true);
              }}
              onDragLeave={() => setDragOver(false)}
              onDrop={async (e) => {
                e.preventDefault();
                setDragOver(false);
                if (readOnly || uploading) return;
                const f = e.dataTransfer.files?.[0];
                if (f) await processFile(f);
              }}
              className={`rounded-md border border-dashed px-2.5 py-1 text-[11px] font-medium transition ${
                dragOver
                  ? "border-sky-500 bg-sky-50 text-sky-700"
                  : "border-slate-300 bg-white text-slate-700"
              }`}
            >
              <input
                ref={fileRef}
                type="file"
                accept=".csv"
                onChange={async (e) => {
                  const f = e.target.files?.[0];
                  if (f) await processFile(f);
                }}
                className="hidden"
              />
              <button
                disabled={readOnly || uploading}
                onClick={() => fileRef.current?.click()}
                className="inline-flex items-center gap-1.5 disabled:opacity-40"
              >
                <Upload className="h-3 w-3 text-sky-600" />
                {uploading ? "Validating..." : "Drop / Upload CSV"}
              </button>
            </div>
          </div>

          <div className="max-h-80 overflow-y-auto">
            {quarantine.length === 0 ? (
              <div className="p-6 text-center text-xs text-slate-500">
                Quarantine is empty. Click{" "}
                <strong className="text-slate-800">Invalid</strong> in the
                sidebar (or drop a CSV above) to verify schema rejection &amp;
                PII redaction.
              </div>
            ) : (
              <table className="w-full text-left font-mono text-[11px]">
                <thead className="sticky top-0 border-b border-slate-200 bg-slate-50 text-slate-500">
                  <tr>
                    <th className="px-3 py-2">File / Row</th>
                    <th className="px-3 py-2">Rejection Reasons</th>
                    <th className="px-3 py-2">Redacted Payload</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {quarantine.map((q) => (
                    <tr key={q.id} className="hover:bg-slate-50">
                      <td className="px-3 py-2 text-slate-700">
                        {q.source_file} #{q.row_number}
                      </td>
                      <td className="px-3 py-2 font-medium text-rose-700">
                        {q.reasons.join(", ")}
                      </td>
                      <td className="max-w-[220px] truncate px-3 py-2 text-slate-500">
                        {JSON.stringify(q.raw_redacted)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>

        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm xl:col-span-6">
          <div className="flex items-center justify-between border-b border-slate-200 bg-slate-50/80 px-4 py-2.5">
            <h3 className="flex items-center gap-1.5 text-xs font-bold text-slate-900">
              <Terminal className="h-4 w-4 text-sky-600" />
              Live PII-Redacted Structured JSON Logs ({logs.length})
            </h3>
            <span className="font-mono text-[10px] text-slate-500">
              Phones, emails &amp; names masked
            </span>
          </div>
          <div className="max-h-80 space-y-1.5 overflow-y-auto bg-slate-50 p-3 font-mono text-[10px] leading-relaxed">
            {logs.map((entry, idx) => {
              const lvl = String(entry.level ?? "INFO").toUpperCase();
              const lvlBadge =
                lvl === "ERROR"
                  ? "bg-rose-100 text-rose-800"
                  : lvl === "WARNING"
                  ? "bg-amber-100 text-amber-800"
                  : "bg-sky-100 text-sky-800";
              return (
                <div
                  key={idx}
                  className="flex items-start gap-2 rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-slate-700"
                >
                  <span
                    className={`shrink-0 rounded px-1.5 py-0.5 text-[9px] font-bold ${lvlBadge}`}
                  >
                    {lvl}
                  </span>
                  <span className="break-all text-slate-700">
                    {JSON.stringify(entry)}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
};
