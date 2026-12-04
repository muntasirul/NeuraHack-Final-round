import React from "react";
import {
  Activity,
  Cpu,
  Database,
  Droplets,
  FileWarning,
  Layers,
  Map as MapIcon,
  MessageSquarePlus,
  Play,
  RotateCcw,
  Shield,
  ShieldAlert,
  User,
  UserCheck,
} from "lucide-react";
import {
  ACTIVE_OPERATORS,
  type ChaosState,
  type PanelMode,
  type PrioritiesResponse,
  type ScenarioState,
} from "../types";

export type NavTab = "queue" | "map" | "cases" | "observability";

interface Props {
  panelMode: PanelMode;
  onPanelModeChange: (mode: PanelMode) => void;
  activeTab: NavTab;
  onTabChange: (tab: NavTab) => void;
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
  userReportCount: number;
}

const SCENARIO_BUTTONS: {
  id: string;
  label: string;
  highlight?: boolean;
  danger?: boolean;
}[] = [
  { id: "reset", label: "Baseline" },
  { id: "bc", label: "B + C", highlight: true },
  { id: "a", label: "A: Billing" },
  { id: "b", label: "B: Flood" },
  { id: "c", label: "C: Stale" },
  { id: "d", label: "D: Heat" },
  { id: "e", label: "E: Close" },
  { id: "invalid", label: "Invalid", danger: true },
];

const QUANT_ROLES = [
  { id: "temporal", label: "Temporal" },
  { id: "hydraulic", label: "Hydraulic" },
  { id: "citizen_nlp", label: "NLP" },
  { id: "impact_ranker", label: "Impact" },
];

export const Sidebar: React.FC<Props> = ({
  panelMode,
  onPanelModeChange,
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
  userReportCount,
}) => {
  const applied = new Set(scenarioState?.applied_scenarios ?? []);
  const disabledRoles = chaos?.disabled_roles ?? [];

  const navItems: {
    id: NavTab;
    label: string;
    icon: React.ReactNode;
    badge?: number;
  }[] = [
    {
      id: "queue",
      label: "Priority Queue",
      icon: <Layers className="h-4 w-4" />,
    },
    {
      id: "map",
      label: "Geo DMA Map",
      icon: <MapIcon className="h-4 w-4" />,
    },
    {
      id: "cases",
      label: "Cases & Audit",
      icon: <UserCheck className="h-4 w-4" />,
      badge: openCaseCount,
    },
    {
      id: "observability",
      label: "Observability",
      icon: <Activity className="h-4 w-4" />,
    },
  ];

  return (
    <aside className="flex w-full shrink-0 flex-col justify-between gap-5 border-b border-slate-200 bg-white p-4 lg:sticky lg:top-0 lg:h-screen lg:w-64 lg:overflow-y-auto lg:border-b-0 lg:border-r">
      <div className="space-y-5">
        {/* Brand */}
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-sky-600 text-white shadow-sm shadow-sky-600/30">
            <Droplets className="h-5 w-5" />
          </div>
          <div className="min-w-0">
            <div className="truncate text-sm font-bold tracking-tight text-slate-900">
              Dhaka NRW
            </div>
            <div className="text-[11px] font-medium text-slate-500">
              {panelMode === "user"
                ? "Citizen Water Portal"
                : "Utility Command Center"}
            </div>
          </div>
        </div>

        {/* Panel Mode Switcher (Controller <-> Citizen User Portal) */}
        <div className="rounded-xl border border-slate-200 bg-slate-100/80 p-1">
          <div className="grid grid-cols-2 gap-1 text-[11px] font-semibold">
            <button
              type="button"
              onClick={() => onPanelModeChange("controller")}
              className={`inline-flex items-center justify-center gap-1.5 rounded-lg py-1.5 transition ${
                panelMode === "controller"
                  ? "bg-white text-sky-700 shadow-sm ring-1 ring-slate-200"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <Shield className="h-3.5 w-3.5" />
              Controller
            </button>
            <button
              type="button"
              onClick={() => onPanelModeChange("user")}
              className={`inline-flex items-center justify-center gap-1.5 rounded-lg py-1.5 transition ${
                panelMode === "user"
                  ? "bg-white text-emerald-700 shadow-sm ring-1 ring-slate-200"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <User className="h-3.5 w-3.5" />
              User Panel
            </button>
          </div>
        </div>

        {panelMode === "user" ? (
          <div className="space-y-3">
            <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 p-3 text-xs text-emerald-950">
              <div className="flex items-center gap-1.5 font-bold text-emerald-800">
                <MessageSquarePlus className="h-4 w-4" />
                Citizen Complaint Desk
              </div>
              <p className="mt-1 text-[11px] leading-relaxed text-emerald-900/90">
                Report no-water, low pressure, pipe bursts, or waterlogging in{" "}
                <strong>বাংলা</strong>, Banglish, or English. Reports enter the
                Controller Command Center in real time.
              </p>
              <div className="mt-2.5 flex items-center justify-between rounded-lg border border-emerald-200 bg-white px-2.5 py-1.5 font-mono text-[11px]">
                <span className="text-slate-500">Submitted Reports</span>
                <span className="font-bold text-emerald-700 tabular-nums">
                  {userReportCount}
                </span>
              </div>
            </div>

            <button
              type="button"
              onClick={() => onPanelModeChange("controller")}
              className="flex w-full items-center justify-center gap-1.5 rounded-lg border border-sky-200 bg-sky-50 px-3 py-2 text-xs font-semibold text-sky-700 transition hover:bg-sky-100"
            >
              <Shield className="h-3.5 w-3.5" />
              Switch to Controller Panel
            </button>
          </div>
        ) : (
          <>
            {/* Version Pills */}
            <div className="flex flex-wrap gap-1.5">
              <span className="rounded-md border border-slate-200 bg-slate-50 px-1.5 py-0.5 font-mono text-[10px] text-sky-700">
                {priorities?.policy_version ?? "fusion-policy-1.0.0"}
              </span>
              <span className="rounded-md border border-slate-200 bg-slate-50 px-1.5 py-0.5 font-mono text-[10px] text-emerald-700">
                {priorities?.model_version ?? "roles-1.0.0"}
              </span>
            </div>

            {/* Primary Navigation */}
            <nav aria-label="Primary navigation" className="space-y-1">
              {navItems.map((item) => {
                const active = activeTab === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => onTabChange(item.id)}
                    className={`flex w-full items-center justify-between rounded-lg px-3 py-2 text-xs font-medium transition ${
                      active
                        ? "bg-sky-50 font-semibold text-sky-700 ring-1 ring-inset ring-sky-200"
                        : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                    }`}
                  >
                    <span className="flex items-center gap-2.5">
                      <span className={active ? "text-sky-600" : "text-slate-400"}>
                        {item.icon}
                      </span>
                      {item.label}
                    </span>
                    {item.badge != null && item.badge > 0 && (
                      <span className="tabular-nums rounded-full bg-sky-100 px-2 py-0.5 font-mono text-[10px] font-bold text-sky-700">
                        {item.badge}
                      </span>
                    )}
                  </button>
                );
              })}
            </nav>

            {/* Scenario Replay Controls */}
            <div className="space-y-2 border-t border-slate-100 pt-4">
              <div className="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-400">
                <Play className="h-3 w-3 text-sky-600" />
                Scenario Replay
              </div>
              <div className="grid grid-cols-2 gap-1.5">
                {SCENARIO_BUTTONS.map((btn) => {
                  const isApplied = applied.has(btn.id);
                  const cls =
                    btn.id === "reset"
                      ? "border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100"
                      : btn.highlight
                      ? "border-sky-300 bg-sky-50 font-semibold text-sky-800 hover:bg-sky-100"
                      : btn.danger
                      ? "border-rose-200 bg-rose-50/70 text-rose-700 hover:bg-rose-100"
                      : isApplied
                      ? "border-emerald-300 bg-emerald-50 font-semibold text-emerald-800"
                      : "border-slate-200 bg-white text-slate-600 hover:border-slate-300 hover:bg-slate-50 hover:text-slate-900";

                  return (
                    <button
                      key={btn.id}
                      type="button"
                      disabled={busy}
                      onClick={() => onReplay(btn.id)}
                      className={`inline-flex items-center justify-center gap-1 rounded-lg border px-2 py-1.5 text-[11px] font-medium transition disabled:cursor-not-allowed disabled:opacity-50 ${cls}`}
                    >
                      {btn.id === "reset" && <RotateCcw className="h-3 w-3" />}
                      {btn.id === "invalid" && <FileWarning className="h-3 w-3" />}
                      {btn.label}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Fault Injection / Resilience Controls */}
            <div className="space-y-2.5 rounded-xl border border-slate-200 bg-slate-50/80 p-3">
              <div className="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-amber-700">
                <ShieldAlert className="h-3.5 w-3.5 text-amber-600" />
                Fault Injection
              </div>

              <button
                type="button"
                disabled={busy}
                onClick={onToggleModelDown}
                className="flex w-full items-center justify-between text-xs text-slate-700 transition hover:text-slate-900 disabled:opacity-50"
              >
                <span className="inline-flex items-center gap-1.5 font-medium">
                  <Cpu className="h-3.5 w-3.5 text-slate-400" />
                  Model Fallback
                </span>
                <span
                  className={`inline-flex h-5 w-9 items-center rounded-full p-0.5 transition ${
                    chaos?.model_service_down ? "bg-amber-500" : "bg-slate-300"
                  }`}
                >
                  <span
                    className={`h-4 w-4 rounded-full bg-white shadow transition-transform ${
                      chaos?.model_service_down ? "translate-x-4" : "translate-x-0"
                    }`}
                  />
                </span>
              </button>

              <button
                type="button"
                disabled={busy}
                onClick={onToggleDbFail}
                className="flex w-full items-center justify-between text-xs text-slate-700 transition hover:text-slate-900 disabled:opacity-50"
              >
                <span className="inline-flex items-center gap-1.5 font-medium">
                  <Database className="h-3.5 w-3.5 text-slate-400" />
                  DB Snapshot Mode
                </span>
                <span
                  className={`inline-flex h-5 w-9 items-center rounded-full p-0.5 transition ${
                    chaos?.db_fail ? "bg-rose-500" : "bg-slate-300"
                  }`}
                >
                  <span
                    className={`h-4 w-4 rounded-full bg-white shadow transition-transform ${
                      chaos?.db_fail ? "translate-x-4" : "translate-x-0"
                    }`}
                  />
                </span>
              </button>

              <div className="border-t border-slate-200 pt-2">
                <div className="mb-1.5 text-[10px] font-semibold text-slate-500">
                  Disable Role (Ablation)
                </div>
                <div className="grid grid-cols-2 gap-1">
                  {QUANT_ROLES.map((r) => {
                    const isOff = disabledRoles.includes(r.id);
                    return (
                      <button
                        key={r.id}
                        type="button"
                        disabled={busy}
                        onClick={() => onToggleRole(r.id)}
                        className={`rounded-md border px-1.5 py-1 text-[10px] font-medium transition ${
                          isOff
                            ? "border-purple-300 bg-purple-100 font-semibold text-purple-800"
                            : "border-slate-200 bg-white text-slate-600 hover:bg-slate-100"
                        }`}
                      >
                        {r.label} {isOff ? "OFF" : ""}
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>
          </>
        )}
      </div>

      {/* Operator Selector Footer */}
      <div className="border-t border-slate-100 pt-3">
        <label className="block text-[10px] font-bold uppercase tracking-wider text-slate-400">
          Active Operator (Audit Actor)
        </label>
        <select
          aria-label="Active operator"
          value={operator}
          onChange={(e) => onOperatorChange(e.target.value)}
          className="mt-1.5 w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 font-mono text-xs text-slate-800 focus:border-sky-500 focus:bg-white focus:outline-none"
        >
          {ACTIVE_OPERATORS.map((act) => (
            <option key={act.id} value={act.id}>
              {act.label}
            </option>
          ))}
        </select>
      </div>
    </aside>
  );
};
