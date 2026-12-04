import React, { useRef, useState } from "react";
import {
  Activity,
  CheckCircle2,
  ExternalLink,
  FileWarning,
  Gauge,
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
import type { HealthResponse, QuarantineRow } from "../types";

interface Props {
  health: HealthResponse | null;
  summary: any;
  logs: any[];
  quarantine: QuarantineRow[];
  loadTest: any;
  readOnly: boolean;
  onUploadCsv: (file: File) => Promise<void>;
}

export const ObservabilityView: React.FC<Props> = ({
  health,
  summary,
  logs,
  quarantine,
  loadTest,
  readOnly,
  onUploadCsv,
}) => {
  const fileRef = useRef<HTMLInputElement | null>(null);
  const [uploading, setUploading] = useState(false);

  const roleChartData = Object.entries(summary?.roles ?? {}).map(
    ([role, info]: [string, any]) => ({
      role,
      latency_ms: Number(info.latency_ms ?? 0),
      up: info.up ? "UP" : "DOWN",
    })
  );

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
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
      {/* Health Component Tiles */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
        {[
          { label: "Overall Status", val: health?.status ?? "unknown" },
          { label: "SQLite WAL DB", val: health?.components.db ?? "unknown" },
          { label: "Model Service", val: health?.components.model_service ?? "unknown" },
          { label: "Ingest Feed", val: health?.components.ingest ?? "unknown" },
          { label: "Snapshot Cache", val: health?.components.cache ?? "unknown" },
        ].map((tile) => {
          const good = tile.val === "ok" || tile.val === "warm";
          return (
            <div
              key={tile.label}
              className={`rounded-xl border p-3.5 ${
                good
                  ? "border-emerald-500/30 bg-emerald-950/15"
                  : "border-amber-500/40 bg-amber-950/20"
              }`}
            >
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span>{tile.label}</span>
                {good ? (
                  <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                ) : (
                  <XCircle className="h-4 w-4 text-amber-400" />
                )}
              </div>
              <div className="mt-1 font-mono text-sm font-bold uppercase text-white">
                {tile.val}
              </div>
            </div>
          );
        })}
      </div>

      {/* Live Metrics Summary + Per-Role Latency Chart */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 lg:col-span-5">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="flex items-center gap-1.5 text-xs font-semibold text-white">
              <Gauge className="h-4 w-4 text-cyan-400" />
              Live API Metrics &amp; Prometheus
            </h3>
            <a
              href="/api/v1/metrics"
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 font-mono text-[11px] text-cyan-300 hover:underline"
            >
              /api/v1/metrics <ExternalLink className="h-3 w-3" />
            </a>
          </div>
          <div className="grid grid-cols-2 gap-2.5 text-xs sm:grid-cols-3">
            <div className="rounded-lg bg-slate-950/80 p-2.5">
              <div className="text-[10px] text-slate-400">Total Requests</div>
              <div className="font-mono text-lg font-bold text-white">
                {summary?.total_requests ?? 0}
              </div>
            </div>
            <div className="rounded-lg bg-slate-950/80 p-2.5">
              <div className="text-[10px] text-slate-400">P50 / P95 (ms)</div>
              <div className="font-mono text-lg font-bold text-cyan-300">
                {summary?.latency_ms?.p50 ?? 0} / {summary?.latency_ms?.p95 ?? 0}
              </div>
            </div>
            <div className="rounded-lg bg-slate-950/80 p-2.5">
              <div className="text-[10px] text-slate-400">5xx Errors</div>
              <div className="font-mono text-lg font-bold text-rose-300">
                {summary?.total_5xx_errors ?? 0}
              </div>
            </div>
            <div className="rounded-lg bg-slate-950/80 p-2.5">
              <div className="text-[10px] text-slate-400">Quarantined Rows</div>
              <div className="font-mono text-lg font-bold text-amber-300">
                {summary?.quarantine_rows ?? quarantine.length}
              </div>
            </div>
            <div className="rounded-lg bg-slate-950/80 p-2.5">
              <div className="text-[10px] text-slate-400">Fallback Triggers</div>
              <div className="font-mono text-lg font-bold text-purple-300">
                {summary?.total_fallback_triggers ?? 0}
              </div>
            </div>
            <div className="rounded-lg bg-slate-950/80 p-2.5">
              <div className="text-[10px] text-slate-400">Degraded DMAs</div>
              <div className="font-mono text-lg font-bold text-amber-200">
                {summary?.degraded_dmas ?? 0}
              </div>
            </div>
          </div>

          <div className="mt-3 flex flex-wrap gap-1.5">
            {Object.entries(health?.components.roles ?? {}).map(([r, st]) => (
              <span
                key={r}
                className={`rounded px-2 py-0.5 font-mono text-[10px] ${
                  st === "ok"
                    ? "bg-emerald-500/15 text-emerald-300"
                    : "bg-rose-500/20 text-rose-200"
                }`}
              >
                {r}: {st}
              </span>
            ))}
          </div>
        </div>

        {/* Per-Role Latency Bar Chart */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 lg:col-span-7">
          <div className="mb-2 flex items-center justify-between">
            <h3 className="flex items-center gap-1.5 text-xs font-semibold text-white">
              <Activity className="h-4 w-4 text-cyan-400" />
              Intelligence Role Execution Latency (ms)
            </h3>
            <span className="font-mono text-[10px] text-slate-400">CPU-only pipeline</span>
          </div>
          <div className="h-48 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={roleChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="role" tick={{ fill: "#94a3b8", fontSize: 11 }} />
                <YAxis tick={{ fill: "#38bdf8", fontSize: 11 }} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0f172a",
                    borderColor: "#334155",
                    fontSize: "11px",
                  }}
                />
                <Bar dataKey="latency_ms" name="Latency (ms)" fill="#06b6d4" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Load Test Benchmark Results */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
        <div className="mb-2 flex items-center justify-between">
          <h3 className="flex items-center gap-1.5 text-xs font-semibold text-white">
            <Server className="h-4 w-4 text-emerald-400" />
            Automated Load-Test Benchmark (`scripts/load_test.py`)
          </h3>
          {loadTest?.available && (
            <span className="font-mono text-[10px] text-emerald-300">
              Target: {loadTest.target_environment ?? loadTest.base_url}
            </span>
          )}
        </div>
        {!loadTest?.available ? (
          <div className="rounded-lg border border-dashed border-slate-700 bg-slate-950/60 p-4 text-xs text-slate-400">
            Load-test results will appear here automatically once <code>scripts/load_test.py</code> finishes generating <code>docs/load_test_results.json</code>.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left font-mono text-xs">
              <thead className="border-b border-slate-800 text-[11px] text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Endpoint</th>
                  <th className="py-2 pr-3">Concurrency</th>
                  <th className="py-2 pr-3">Requests</th>
                  <th className="py-2 pr-3">RPS</th>
                  <th className="py-2 pr-3">P50 (ms)</th>
                  <th className="py-2 pr-3">P95 (ms)</th>
                  <th className="py-2 pr-3">P99 (ms)</th>
                  <th className="py-2">Error Rate</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70 text-slate-200">
                {(loadTest.benchmarks ?? []).map((b: any, i: number) => (
                  <tr key={i}>
                    <td className="py-2 pr-3 text-cyan-300">{b.endpoint}</td>
                    <td className="py-2 pr-3">{b.concurrency}</td>
                    <td className="py-2 pr-3">{b.total_requests}</td>
                    <td className="py-2 pr-3 font-bold text-emerald-300">{b.rps}</td>
                    <td className="py-2 pr-3">{b.p50_ms}</td>
                    <td className="py-2 pr-3">{b.p95_ms}</td>
                    <td className="py-2 pr-3">{b.p99_ms}</td>
                    <td className="py-2">{(Number(b.error_rate) * 100).toFixed(2)}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Quarantine Log + Live Redacted JSON Logs */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        {/* Quarantine Table */}
        <div className="overflow-hidden rounded-xl border border-slate-800 bg-slate-900/60 xl:col-span-6">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 bg-slate-900/90 px-4 py-2.5">
            <h3 className="flex items-center gap-1.5 text-xs font-semibold text-white">
              <FileWarning className="h-4 w-4 text-rose-400" />
              Rejected Ingest Quarantine Log ({quarantine.length})
            </h3>
            <div>
              <input
                ref={fileRef}
                type="file"
                accept=".csv"
                onChange={handleFileChange}
                className="hidden"
              />
              <button
                disabled={readOnly || uploading}
                onClick={() => fileRef.current?.click()}
                className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2 py-1 text-[11px] text-slate-200 hover:bg-slate-700 disabled:opacity-40"
              >
                <Upload className="h-3 w-3" />
                {uploading ? "Uploading..." : "Upload CSV"}
              </button>
            </div>
          </div>

          <div className="max-h-80 overflow-y-auto">
            {quarantine.length === 0 ? (
              <div className="p-5 text-center text-xs text-slate-400">
                Quarantine empty. Click <strong>Invalid Ingest</strong> in the top bar (or upload a CSV) to test schema rejection &amp; PII redaction.
              </div>
            ) : (
              <table className="w-full text-left font-mono text-[11px]">
                <thead className="sticky top-0 bg-slate-950 text-slate-400">
                  <tr>
                    <th className="px-3 py-2">File / Row</th>
                    <th className="px-3 py-2">Rejection Reasons</th>
                    <th className="px-3 py-2">Redacted Payload</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/80">
                  {quarantine.map((q) => (
                    <tr key={q.id}>
                      <td className="px-3 py-2 text-slate-300">
                        {q.source_file} #{q.row_number}
                      </td>
                      <td className="px-3 py-2 text-rose-300">
                        {q.reasons.join(", ")}
                      </td>
                      <td className="max-w-[220px] truncate px-3 py-2 text-slate-400">
                        {JSON.stringify(q.raw_redacted)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>

        {/* Live Structured Redacted JSON Logs */}
        <div className="overflow-hidden rounded-xl border border-slate-800 bg-slate-900/60 xl:col-span-6">
          <div className="flex items-center justify-between border-b border-slate-800 bg-slate-900/90 px-4 py-2.5">
            <h3 className="flex items-center gap-1.5 text-xs font-semibold text-white">
              <Terminal className="h-4 w-4 text-cyan-400" />
              Live PII-Redacted Structured JSON Logs ({logs.length})
            </h3>
            <span className="font-mono text-[10px] text-slate-400">
              Phones, emails &amp; names masked
            </span>
          </div>
          <div className="max-h-80 space-y-1 overflow-y-auto bg-slate-950 p-3 font-mono text-[10px] leading-relaxed text-slate-300">
            {logs.map((entry, idx) => (
              <div
                key={idx}
                className={`rounded px-2 py-1 ${
                  entry.level === "WARNING" || entry.level === "ERROR"
                    ? "bg-amber-950/35 text-amber-200"
                    : "bg-slate-900/60 text-slate-300"
                }`}
              >
                {JSON.stringify(entry)}
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
