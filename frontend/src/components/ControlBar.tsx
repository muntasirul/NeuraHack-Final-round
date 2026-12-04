import React from "react";
import {
  Activity,
  AlertTriangle,
  Clock,
  Cpu,
  Database,
  Droplets,
  FileWarning,
  Layers,
  Play,
  RotateCcw,
  ShieldAlert,
  UserCheck,
} from "lucide-react";
import { formatUtcAndLocal } from "../api";
import type { ChaosState, PrioritiesResponse, ScenarioState } from "../types";

interface Props {
  activeTab: "command" | "cases" | "observability";
  onTabChange: (tab: "command" | "cases" | "observability") => void;
  operator: string;
  onOperatorChange: (op: string) => void;
  priorities: PrioritiesResponse | null;
  scenarioState: ScenarioState | null;
  chaos: ChaosState | null;
  busy: boolean;
  onReplay: (name: string) => void;
  onToggleModelDown: () => void;
  onToggleRole: (role: string) => void;
  onToggleDbFail: () => void;
  openCaseCount: number;
}

const SCENARIO_BUTTONS: {
  id: string;
  label: string;
  highlight?: boolean;
  danger?: boolean;
}[] = [
  { id: "reset", label: "Reset Baseline" },
  { id: "a", label: "A: Billing Spike" },
  { id: "b", label: "B: Report Flood" },
  { id: "c", label: "C: Stale Pressure" },
  { id: "bc", label: "B + C Combined", highlight: true },
  { id: "d", label: "D: Heat + Leak" },
  { id: "e", label: "E: Closure & Norm" },
  { id: "invalid", label: "Invalid Ingest", danger: true },
];

const QUANT_ROLES = [
  { id: "temporal", label: "Temporal" },
  { id: "hydraulic", label: "Hydraulic" },
  { id: "citizen_nlp", label: "Citizen NLP" },
  { id: "impact_ranker", label: "Impact Ranker" },
];

export const ControlBar: React.FC<Props> = ({
  activeTab,
  onTabChange,
  operator,
  onOperatorChange,
  priorities,
  scenarioState,
  chaos,
  busy,
  onReplay,
  onToggleModelDown,
  onToggleRole,
  onToggleDbFail,
  openCaseCount,
}) => {
  const applied = new Set(scenarioState?.applied_scenarios ?? []);
  const degradedDmas = priorities?.degraded_dmas ?? [];
  const disabledRoles = chaos?.disabled_roles ?? [];

  return (
    <header className="sticky top-0 z-30 border-b border-slate-800 bg-slate-950/95 backdrop-blur">
      {/* Top branding + Navigation + Metadata */}
      <div className="mx-auto flex max-w-[1680px] flex-wrap items-center justify-between gap-3 px-4 py-2.5">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-cyan-500/15 ring-1 ring-cyan-400/40">
            <Droplets className="h-5 w-5 text-cyan-400" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-sm font-bold tracking-tight text-white sm:text-base">
                Water Loss &amp; Leak Command Platform
              </h1>
              <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-cyan-300">
                {priorities?.policy_version ?? "fusion-policy-1.0.0"}
              </span>
              <span className="hidden rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-emerald-300 md:inline">
                {priorities?.model_version ?? "roles-1.0.0"}
              </span>
            </div>
            <div className="flex items-center gap-3 text-[11px] text-slate-400">
              <span className="inline-flex items-center gap-1">
                <Clock className="h-3 w-3 text-cyan-400" />
                Sim Clock: <strong className="font-mono text-slate-200">{formatUtcAndLocal(priorities?.as_of)}</strong>
              </span>
              {scenarioState && scenarioState.applied_scenarios.length > 0 && (
                <span className="hidden sm:inline">
                  Active:{" "}
                  <span className="font-mono text-amber-300">
                    {scenarioState.applied_scenarios.map((s) => s.toUpperCase()).join(", ")}
                  </span>
                </span>
              )}
            </div>
          </div>
        </div>

        {/* View Tabs */}
        <nav className="flex items-center gap-1 rounded-lg bg-slate-900 p-1 ring-1 ring-slate-800">
          <button
            onClick={() => onTabChange("command")}
            className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition ${
              activeTab === "command"
                ? "bg-cyan-500/20 text-cyan-200 ring-1 ring-cyan-400/40"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            <Layers className="h-3.5 w-3.5" />
            Command Queue &amp; Map
          </button>
          <button
            onClick={() => onTabChange("cases")}
            className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition ${
              activeTab === "cases"
                ? "bg-cyan-500/20 text-cyan-200 ring-1 ring-cyan-400/40"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            <UserCheck className="h-3.5 w-3.5" />
            Cases &amp; Audit
            {openCaseCount > 0 && (
              <span className="rounded-full bg-cyan-500/30 px-1.5 py-0.2 font-mono text-[10px] text-cyan-200">
                {openCaseCount}
              </span>
            )}
          </button>
          <button
            onClick={() => onTabChange("observability")}
            className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition ${
              activeTab === "observability"
                ? "bg-cyan-500/20 text-cyan-200 ring-1 ring-cyan-400/40"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            <Activity className="h-3.5 w-3.5" />
            Observability &amp; Load
          </button>
        </nav>

        {/* Operator Identity */}
        <div className="flex items-center gap-2 text-xs">
          <span className="text-slate-400">Operator:</span>
          <select
            value={operator}
            onChange={(e) => onOperatorChange(e.target.value)}
            className="rounded-md border border-slate-700 bg-slate-900 px-2 py-1 font-mono text-xs text-slate-200 focus:border-cyan-400 focus:outline-none"
          >
            <option value="coord_rahim">coord_rahim (Control Room)</option>
            <option value="lead_karim">lead_karim (Night Crew Lead)</option>
            <option value="nrw_analyst_sadia">nrw_analyst_sadia (NRW Analyst)</option>
          </select>
        </div>
      </div>

      {/* Scenario Replay + Chaos / Fault Injection Bar */}
      <div className="border-t border-slate-800/80 bg-slate-900/70">
        <div className="mx-auto flex max-w-[1680px] flex-wrap items-center justify-between gap-2 px-4 py-1.5">
          {/* Scenario Replay Buttons */}
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="mr-1 flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              <Play className="h-3 w-3 text-cyan-400" />
              Scenarios
            </span>
            {SCENARIO_BUTTONS.map((btn) => {
              const isApplied = applied.has(btn.id);
              const baseStyle =
                btn.id === "reset"
                  ? "border-slate-700 bg-slate-800 text-slate-200 hover:bg-slate-700"
                  : btn.highlight
                  ? "border-cyan-500/50 bg-cyan-500/15 text-cyan-200 hover:bg-cyan-500/25"
                  : btn.danger
                  ? "border-rose-500/40 bg-rose-500/10 text-rose-200 hover:bg-rose-500/20"
                  : isApplied
                  ? "border-emerald-500/60 bg-emerald-500/20 text-emerald-200"
                  : "border-slate-700 bg-slate-800/80 text-slate-300 hover:border-slate-600 hover:bg-slate-800";

              return (
                <button
                  key={btn.id}
                  disabled={busy}
                  onClick={() => onReplay(btn.id)}
                  className={`inline-flex items-center gap-1 rounded border px-2 py-1 text-[11px] font-medium transition disabled:opacity-50 ${baseStyle}`}
                >
                  {btn.id === "reset" && <RotateCcw className="h-3 w-3" />}
                  {btn.id === "invalid" && <FileWarning className="h-3 w-3" />}
                  {btn.label}
                </button>
              );
            })}
          </div>

          {/* Chaos / Resilience Fault Injection Controls */}
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="mr-1 flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-amber-400">
              <ShieldAlert className="h-3 w-3" />
              Fault Injection
            </span>

            <button
              disabled={busy}
              onClick={onToggleModelDown}
              className={`inline-flex items-center gap-1 rounded border px-2 py-1 text-[11px] font-medium transition ${
                chaos?.model_service_down
                  ? "border-amber-400 bg-amber-500/25 text-amber-100"
                  : "border-slate-700 bg-slate-800 text-slate-300 hover:border-amber-500/50"
              }`}
            >
              <Cpu className="h-3 w-3" />
              {chaos?.model_service_down ? "Model Down (Fallback ON)" : "Kill Model → Fallback"}
            </button>

            <div className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800/90 px-1.5 py-0.5 text-[11px]">
              <span className="text-slate-400">Disable Role:</span>
              {QUANT_ROLES.map((r) => {
                const isOff = disabledRoles.includes(r.id);
                return (
                  <button
                    key={r.id}
                    disabled={busy}
                    onClick={() => onToggleRole(r.id)}
                    className={`rounded px-1.5 py-0.5 text-[10px] font-medium transition ${
                      isOff
                        ? "bg-purple-500/35 text-purple-100 ring-1 ring-purple-400"
                        : "text-slate-300 hover:bg-slate-700"
                    }`}
                  >
                    {r.label}
                  </button>
                );
              })}
            </div>

            <button
              disabled={busy}
              onClick={onToggleDbFail}
              className={`inline-flex items-center gap-1 rounded border px-2 py-1 text-[11px] font-medium transition ${
                chaos?.db_fail
                  ? "border-rose-400 bg-rose-500/30 text-rose-100"
                  : "border-slate-700 bg-slate-800 text-slate-300 hover:border-rose-500/50"
              }`}
            >
              <Database className="h-3 w-3" />
              {chaos?.db_fail ? "DB Down (Snapshot ON)" : "Simulate DB Failure"}
            </button>
          </div>
        </div>
      </div>

      {/* Dynamic Resilience / Degraded Banners */}
      {(priorities?.degraded_read_only ||
        priorities?.fallback_active ||
        degradedDmas.length > 0 ||
        disabledRoles.length > 0) && (
        <div className="border-t border-slate-800 bg-slate-950 px-4 py-1.5">
          <div className="mx-auto flex max-w-[1680px] flex-wrap items-center gap-2 text-xs">
            {priorities?.degraded_read_only && (
              <div className="flex items-center gap-1.5 rounded bg-rose-500/20 px-2.5 py-1 text-rose-200 ring-1 ring-rose-500/50">
                <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                <strong>DB FAILURE — READ-ONLY SNAPSHOT:</strong> Serving cached last-good rankings; write endpoints return HTTP 503.
              </div>
            )}
            {priorities?.fallback_active && (
              <div className="flex items-center gap-1.5 rounded bg-amber-500/20 px-2.5 py-1 text-amber-200 ring-1 ring-amber-500/50">
                <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                <strong>FALLBACK RANKER ACTIVE:</strong> Model service unavailable; deterministic rules active, confidence capped ≤ 50%, manual review required.
              </div>
            )}
            {degradedDmas.length > 0 && (
              <div className="flex items-center gap-1.5 rounded bg-amber-500/15 px-2.5 py-1 text-amber-200 ring-1 ring-amber-400/40">
                <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                <strong>DEGRADED TELEMETRY:</strong> Stale/offline pressure feeds on{" "}
                <span className="font-mono">{degradedDmas.join(", ")}</span> — last known readings preserved, confidence capped.
              </div>
            )}
            {disabledRoles.length > 0 && (
              <div className="flex items-center gap-1.5 rounded bg-purple-500/20 px-2.5 py-1 text-purple-200 ring-1 ring-purple-400/50">
                <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                <strong>INTELLIGENCE ROLE GAP:</strong>{" "}
                <span className="font-mono">{disabledRoles.join(", ")}</span> disabled — weights re-normalized across live roles.
              </div>
            )}
          </div>
        </div>
      )}
    </header>
  );
};
