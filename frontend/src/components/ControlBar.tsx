import React, { useState } from "react";
import {
  Activity,
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  Clock,
  Cpu,
  Database,
  Droplets,
  FileWarning,
  Layers,
  Play,
  RotateCcw,
  ShieldAlert,
  SlidersHorizontal,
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
  { id: "a", label: "A: Billing" },
  { id: "b", label: "B: Report Flood" },
  { id: "c", label: "C: Stale Pressure" },
  { id: "bc", label: "B + C Combined", highlight: true },
  { id: "d", label: "D: Heat + Leak" },
  { id: "e", label: "E: Closure" },
  { id: "invalid", label: "Invalid Ingest", danger: true },
];

const QUANT_ROLES = [
  { id: "temporal", label: "Temporal" },
  { id: "hydraulic", label: "Hydraulic" },
  { id: "citizen_nlp", label: "Citizen NLP" },
  { id: "impact_ranker", label: "Impact" },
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
  const [controlsOpen, setControlsOpen] = useState(true);

  const applied = new Set(scenarioState?.applied_scenarios ?? []);
  const degradedDmas = priorities?.degraded_dmas ?? [];
  const disabledRoles = chaos?.disabled_roles ?? [];
  const activeFaults =
    (chaos?.model_service_down ? 1 : 0) +
    (chaos?.db_fail ? 1 : 0) +
    disabledRoles.length;

  return (
    <header className="sticky top-0 z-30 border-b border-slate-800 bg-[#0B1120]/95 backdrop-blur-md">
      {/* Row 1: Brand + Segmented Navigation + Operator + Toolbar Toggle */}
      <div className="mx-auto flex max-w-[1680px] flex-wrap items-center justify-between gap-3 px-4 py-2.5">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-cyan-500/15 ring-1 ring-cyan-400/40">
            <Droplets className="h-5 w-5 text-cyan-400" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-sm font-bold tracking-tight text-white sm:text-base">
                Water Loss &amp; Leak Command Platform
              </h1>
              <span className="rounded bg-[#111827] px-1.5 py-0.5 font-mono text-[10px] text-cyan-300 ring-1 ring-slate-800">
                {priorities?.policy_version ?? "fusion-policy-1.0.0"}
              </span>
              <span className="hidden rounded bg-[#111827] px-1.5 py-0.5 font-mono text-[10px] text-emerald-300 ring-1 ring-slate-800 md:inline">
                {priorities?.model_version ?? "roles-1.0.0"}
              </span>
            </div>
            <div className="mt-0.5 flex flex-wrap items-center gap-3 text-[11px] text-slate-400">
              <span className="inline-flex items-center gap-1 tabular-nums">
                <Clock className="h-3 w-3 text-cyan-400" />
                Sim Clock:{" "}
                <strong className="font-mono text-slate-200">
                  {formatUtcAndLocal(priorities?.as_of)}
                </strong>
              </span>
              {scenarioState && scenarioState.applied_scenarios.length > 0 && (
                <span className="hidden items-center gap-1 sm:inline-flex">
                  <span className="h-1.5 w-1.5 rounded-full bg-amber-400" />
                  Replayed:{" "}
                  <span className="font-mono font-semibold text-amber-300">
                    {scenarioState.applied_scenarios
                      .map((s) => s.toUpperCase())
                      .join(", ")}
                  </span>
                </span>
              )}
            </div>
          </div>
        </div>

        {/* Segmented Tab Switcher */}
        <nav
          aria-label="Primary views"
          className="flex items-center gap-1 rounded-lg bg-[#111827] p-1 ring-1 ring-slate-800"
        >
          <button
            onClick={() => onTabChange("command")}
            className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition ${
              activeTab === "command"
                ? "bg-cyan-500/20 text-cyan-200 ring-1 ring-cyan-400/40"
                : "text-slate-400 hover:bg-slate-800/60 hover:text-slate-200"
            }`}
          >
            <Layers className="h-3.5 w-3.5" />
            Command Center
          </button>
          <button
            onClick={() => onTabChange("cases")}
            className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition ${
              activeTab === "cases"
                ? "bg-cyan-500/20 text-cyan-200 ring-1 ring-cyan-400/40"
                : "text-slate-400 hover:bg-slate-800/60 hover:text-slate-200"
            }`}
          >
            <UserCheck className="h-3.5 w-3.5" />
            Cases &amp; Audit
            {openCaseCount > 0 && (
              <span className="tabular-nums rounded-full bg-cyan-500/25 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-cyan-200">
                {openCaseCount}
              </span>
            )}
          </button>
          <button
            onClick={() => onTabChange("observability")}
            className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition ${
              activeTab === "observability"
                ? "bg-cyan-500/20 text-cyan-200 ring-1 ring-cyan-400/40"
                : "text-slate-400 hover:bg-slate-800/60 hover:text-slate-200"
            }`}
          >
            <Activity className="h-3.5 w-3.5" />
            Observability &amp; Load
          </button>
        </nav>

        {/* Operator Selector + Simulation Bar Toggle */}
        <div className="flex items-center gap-2 text-xs">
          <div className="flex items-center gap-1.5">
            <span className="hidden text-slate-400 sm:inline">Operator:</span>
            <select
              aria-label="Active operator"
              value={operator}
              onChange={(e) => onOperatorChange(e.target.value)}
              className="rounded-md border border-slate-700 bg-[#111827] px-2.5 py-1.5 font-mono text-xs text-slate-200 transition focus:border-cyan-400 focus:outline-none"
            >
              <option value="coord_rahim">coord_rahim (Control Room)</option>
              <option value="lead_karim">lead_karim (Night Crew Lead)</option>
              <option value="nrw_analyst_sadia">nrw_analyst_sadia (NRW Analyst)</option>
            </select>
          </div>

          <button
            type="button"
            onClick={() => setControlsOpen((v) => !v)}
            className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-[#111827] px-2.5 py-1.5 text-[11px] font-medium text-slate-300 transition hover:border-slate-600 hover:text-white"
            title="Toggle Scenario Replay & Fault Injection Toolbar"
          >
            <SlidersHorizontal className="h-3.5 w-3.5 text-cyan-400" />
            <span className="hidden lg:inline">Simulation</span>
            {activeFaults > 0 && (
              <span className="tabular-nums rounded-full bg-amber-500/25 px-1.5 font-mono text-[10px] text-amber-200">
                {activeFaults}
              </span>
            )}
            {controlsOpen ? (
              <ChevronUp className="h-3.5 w-3.5 text-slate-400" />
            ) : (
              <ChevronDown className="h-3.5 w-3.5 text-slate-400" />
            )}
          </button>
        </div>
      </div>

      {/* Row 2: Collapsible Scenario Replay & Fault Injection Toolbar */}
      {controlsOpen && (
        <div className="border-t border-slate-800/80 bg-[#111827]/85">
          <div className="mx-auto flex max-w-[1680px] flex-wrap items-center justify-between gap-2.5 px-4 py-2">
            {/* Grouped Scenario Replay Controls */}
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="mr-1 inline-flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                <Play className="h-3 w-3 text-cyan-400" />
                Scenarios
              </span>
              {SCENARIO_BUTTONS.map((btn) => {
                const isApplied = applied.has(btn.id);
                const style =
                  btn.id === "reset"
                    ? "border-slate-700 bg-slate-800/90 text-slate-200 hover:border-slate-500 hover:bg-slate-700"
                    : btn.highlight
                    ? "border-cyan-500/60 bg-cyan-500/15 text-cyan-100 hover:bg-cyan-500/25 shadow-sm shadow-cyan-500/10"
                    : btn.danger
                    ? "border-rose-500/40 bg-rose-500/10 text-rose-200 hover:bg-rose-500/20"
                    : isApplied
                    ? "border-emerald-500/60 bg-emerald-500/20 text-emerald-100"
                    : "border-slate-700/90 bg-slate-900/80 text-slate-300 hover:border-slate-500 hover:text-white";

                return (
                  <button
                    key={btn.id}
                    disabled={busy}
                    onClick={() => onReplay(btn.id)}
                    className={`inline-flex items-center gap-1 rounded-md border px-2.5 py-1 text-[11px] font-medium transition disabled:cursor-not-allowed disabled:opacity-50 ${style}`}
                  >
                    {btn.id === "reset" && <RotateCcw className="h-3 w-3" />}
                    {btn.id === "invalid" && <FileWarning className="h-3 w-3" />}
                    {btn.label}
                  </button>
                );
              })}
            </div>

            {/* Visually Separated Fault Injection / Chaos Controls */}
            <div className="flex flex-wrap items-center gap-1.5 border-l-0 border-slate-700/80 pl-0 xl:border-l xl:pl-3">
              <span className="mr-1 inline-flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-amber-400">
                <ShieldAlert className="h-3 w-3" />
                Fault Injection
              </span>

              <button
                disabled={busy}
                onClick={onToggleModelDown}
                className={`inline-flex items-center gap-1 rounded-md border px-2.5 py-1 text-[11px] font-medium transition ${
                  chaos?.model_service_down
                    ? "border-amber-400 bg-amber-500/25 text-amber-100"
                    : "border-slate-700 bg-slate-900/80 text-slate-300 hover:border-amber-500/50"
                }`}
              >
                <Cpu className="h-3 w-3" />
                {chaos?.model_service_down
                  ? "Fallback Active"
                  : "Kill Model → Fallback"}
              </button>

              <div className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-900/90 px-2 py-0.5 text-[11px]">
                <span className="text-[10px] text-slate-400">Disable Role:</span>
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
                          : "text-slate-300 hover:bg-slate-800 hover:text-white"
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
                className={`inline-flex items-center gap-1 rounded-md border px-2.5 py-1 text-[11px] font-medium transition ${
                  chaos?.db_fail
                    ? "border-rose-400 bg-rose-500/30 text-rose-100"
                    : "border-slate-700 bg-slate-900/80 text-slate-300 hover:border-rose-500/50"
                }`}
              >
                <Database className="h-3 w-3" />
                {chaos?.db_fail ? "DB Snapshot Mode" : "Simulate DB Failure"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Contextual Resilience Banners (Shown Only When Active) */}
      {(priorities?.degraded_read_only ||
        priorities?.fallback_active ||
        degradedDmas.length > 0 ||
        disabledRoles.length > 0) && (
        <div className="border-t border-slate-800 bg-[#0B1120] px-4 py-2">
          <div className="mx-auto flex max-w-[1680px] flex-wrap items-center gap-2 text-xs">
            {priorities?.degraded_read_only && (
              <div className="flex items-center gap-1.5 rounded-md bg-rose-500/20 px-3 py-1 text-rose-100 ring-1 ring-rose-500/50">
                <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-rose-300" />
                <strong>DB READ-ONLY SNAPSHOT:</strong> Serving cached last-good rankings; write actions are paused (HTTP 503).
              </div>
            )}
            {priorities?.fallback_active && (
              <div className="flex items-center gap-1.5 rounded-md bg-amber-500/20 px-3 py-1 text-amber-100 ring-1 ring-amber-500/50">
                <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-300" />
                <strong>FALLBACK RANKER ACTIVE:</strong> Deterministic rules active, confidence capped ≤ 50%, manual review required.
              </div>
            )}
            {degradedDmas.length > 0 && (
              <div className="flex items-center gap-1.5 rounded-md bg-amber-500/15 px-3 py-1 text-amber-100 ring-1 ring-amber-400/40">
                <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-300" />
                <strong>DEGRADED TELEMETRY:</strong> Stale/offline pressure feeds on{" "}
                <span className="font-mono font-semibold">{degradedDmas.join(", ")}</span> — last known readings preserved, confidence capped.
              </div>
            )}
            {disabledRoles.length > 0 && (
              <div className="flex items-center gap-1.5 rounded-md bg-purple-500/20 px-3 py-1 text-purple-100 ring-1 ring-purple-400/50">
                <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-purple-300" />
                <strong>INTELLIGENCE ROLE GAP:</strong>{" "}
                <span className="font-mono font-semibold">{disabledRoles.join(", ")}</span> disabled — weights re-normalized across live roles.
              </div>
            )}
          </div>
        </div>
      )}
    </header>
  );
};
