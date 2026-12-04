import React, { useState } from "react";
import {
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  ClipboardList,
  Download,
  FolderPlus,
  History,
  Send,
  ShieldAlert,
} from "lucide-react";
import { formatUtcAndLocal } from "../api";
import type {
  AuditEntry,
  CaseRecord,
  CrewRecord,
  PriorityItem,
} from "../types";

interface Props {
  cases: CaseRecord[];
  crews: CrewRecord[];
  audit: AuditEntry[];
  priorities: PriorityItem[];
  readOnly: boolean;
  onCreateCase: (dmaId: string, notes: string) => Promise<void>;
  onAssign: (
    caseId: string,
    crewId: string,
    note: string,
    overrideReason?: string
  ) => Promise<void>;
  onTransition: (
    caseId: string,
    action: "acknowledge" | "investigate" | "escalate" | "close",
    note: string,
    resolutionCode?: string
  ) => Promise<void>;
}

const STATUS_BADGE: Record<string, string> = {
  new: "bg-slate-100 text-slate-700 border-slate-200",
  assigned: "bg-sky-50 text-sky-700 border-sky-200",
  acknowledged: "bg-blue-50 text-blue-700 border-blue-200",
  investigating: "bg-amber-50 text-amber-800 border-amber-200",
  escalated: "bg-rose-50 text-rose-700 border-rose-200",
  closed: "bg-emerald-50 text-emerald-700 border-emerald-200",
};

const WORKFLOW_STEPS = [
  "new",
  "assigned",
  "acknowledged",
  "investigating",
  "closed",
] as const;

function CaseProgressStepper({ status }: { status: CaseRecord["status"] }) {
  const isEscalated = status === "escalated";
  const activeIdx = isEscalated
    ? 3
    : WORKFLOW_STEPS.indexOf(status as (typeof WORKFLOW_STEPS)[number]);

  return (
    <div className="flex items-center gap-1 pt-1">
      {WORKFLOW_STEPS.map((step, idx) => {
        const done = idx <= activeIdx;
        const label =
          isEscalated && idx === 3
            ? "escalated"
            : step.replace("acknowledged", "ack");
        const barColor =
          isEscalated && idx === 3
            ? "bg-rose-500"
            : done
            ? status === "closed"
              ? "bg-emerald-500"
              : "bg-sky-600"
            : "bg-slate-200";
        return (
          <div key={step} className="flex flex-1 flex-col gap-1">
            <div className={`h-1.5 rounded-full transition-all ${barColor}`} />
            <span
              className={`text-center font-mono text-[9px] uppercase ${
                isEscalated && idx === 3
                  ? "font-bold text-rose-700"
                  : done
                  ? "font-semibold text-slate-700"
                  : "text-slate-400"
              }`}
            >
              {label}
            </span>
          </div>
        );
      })}
    </div>
  );
}

export const CasesView: React.FC<Props> = ({
  cases,
  crews,
  audit,
  priorities,
  readOnly,
  onCreateCase,
  onAssign,
  onTransition,
}) => {
  const [newDma, setNewDma] = useState("DMA-GUL-014");
  const [newNotes, setNewNotes] = useState("");
  const [crewPick, setCrewPick] = useState<Record<string, string>>({});
  const [noteInput, setNoteInput] = useState<Record<string, string>>({});
  const [overrideInput, setOverrideInput] = useState<Record<string, string>>({});
  const [resCode, setResCode] = useState<Record<string, string>>({});
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [expandedAudit, setExpandedAudit] = useState<Record<number, boolean>>({});

  const filteredCases =
    statusFilter === "all"
      ? cases
      : cases.filter((c) => c.status === statusFilter);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    await onCreateCase(newDma, newNotes);
    setNewNotes("");
  };

  return (
    <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
      {/* Left 60%: Cases Workspace */}
      <div className="space-y-4 xl:col-span-7">
        <form
          onSubmit={handleCreate}
          className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
        >
          <div className="mb-2.5 flex items-center gap-2 text-xs font-bold text-slate-900">
            <FolderPlus className="h-4 w-4 text-sky-600" />
            Open Human-Owned Investigation Case
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={newDma}
              onChange={(e) => setNewDma(e.target.value)}
              className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-2 font-mono text-xs text-slate-800 focus:border-sky-500 focus:bg-white focus:outline-none"
            >
              {priorities.map((p) => (
                <option key={p.dma_id} value={p.dma_id}>
                  #{p.rank} {p.dma_id} — {p.dma_name} ({p.pattern})
                </option>
              ))}
            </select>
            <input
              type="text"
              placeholder="Initial coordinator note (optional)"
              value={newNotes}
              onChange={(e) => setNewNotes(e.target.value)}
              className="min-w-[200px] flex-1 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-900 placeholder:text-slate-400 focus:border-sky-500 focus:bg-white focus:outline-none"
            />
            <button
              type="submit"
              disabled={readOnly}
              title={readOnly ? "Read-only snapshot mode active" : "Create case"}
              className="inline-flex items-center gap-1.5 rounded-lg bg-sky-600 px-3.5 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-sky-700 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <FolderPlus className="h-3.5 w-3.5" />
              Create Case
            </button>
          </div>
        </form>

        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-50/80 px-4 py-3">
            <div className="flex items-center gap-2 text-sm font-bold text-slate-900">
              <ClipboardList className="h-4 w-4 text-sky-600" />
              Active &amp; Historical Cases ({filteredCases.length})
            </div>
            <div className="flex flex-wrap gap-1 text-[11px]">
              {[
                "all",
                "new",
                "assigned",
                "acknowledged",
                "investigating",
                "escalated",
                "closed",
              ].map((st) => (
                <button
                  key={st}
                  onClick={() => setStatusFilter(st)}
                  className={`rounded-md px-2 py-0.5 capitalize transition ${
                    statusFilter === st
                      ? "bg-sky-50 font-semibold text-sky-700 ring-1 ring-sky-200"
                      : "text-slate-500 hover:bg-slate-100 hover:text-slate-800"
                  }`}
                >
                  {st}
                </button>
              ))}
            </div>
          </div>

          {filteredCases.length === 0 ? (
            <div className="p-8 text-center text-xs text-slate-500">
              No cases match this filter. Click{" "}
              <strong className="text-slate-800">Open Case</strong> from the
              Priority Queue inspector (e.g.,{" "}
              <code className="text-sky-700">DMA-GUL-014</code>) or create one
              above.
            </div>
          ) : (
            <div className="divide-y divide-slate-100">
              {filteredCases.map((c) => {
                const selectedCrewId = crewPick[c.case_id] ?? "CREW-N1";
                const chosenCrew = crews.find(
                  (cr) => cr.crew_id === selectedCrewId
                );
                const needsOverride = chosenCrew ? !chosenCrew.available_now : false;
                const note = noteInput[c.case_id] ?? "";
                const overrideReason = overrideInput[c.case_id] ?? "";
                const code = resCode[c.case_id] ?? "leak_repaired";

                return (
                  <div key={c.case_id} className="space-y-3 p-4 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-sm font-bold text-slate-900">
                          {c.case_id}
                        </span>
                        <span className="rounded-md bg-sky-50 px-2 py-0.5 font-mono font-semibold text-sky-800 ring-1 ring-sky-200">
                          {c.dma_id}
                        </span>
                        {c.wo_id && (
                          <span className="rounded-md bg-slate-100 px-2 py-0.5 font-mono text-slate-700">
                            WO: {c.wo_id}
                          </span>
                        )}
                        <span
                          className={`rounded-full border px-2 py-0.5 text-[10px] font-bold uppercase ${
                            STATUS_BADGE[c.status] ?? STATUS_BADGE.new
                          }`}
                        >
                          {c.status}
                        </span>
                      </div>
                      <span className="font-mono text-[10px] tabular-nums text-slate-500">
                        Sim TS: {formatUtcAndLocal(c.sim_ts)}
                      </span>
                    </div>

                    <CaseProgressStepper status={c.status} />

                    <div className="grid grid-cols-2 gap-2 rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-[11px] sm:grid-cols-4">
                      <div>
                        <span className="text-[10px] uppercase text-slate-400">
                          Owner Crew
                        </span>
                        <div className="mt-0.5 font-mono font-semibold text-slate-800">
                          {c.owner_crew_id ?? "Unassigned"}
                        </div>
                      </div>
                      <div>
                        <span className="text-[10px] uppercase text-slate-400">
                          Assignee Role
                        </span>
                        <div className="mt-0.5 font-mono text-slate-700">
                          {c.assignee_role ?? "—"}
                        </div>
                      </div>
                      <div>
                        <span className="text-[10px] uppercase text-slate-400">
                          Pattern
                        </span>
                        <div className="mt-0.5 truncate font-mono text-slate-700">
                          {c.pattern ?? "—"}
                        </div>
                      </div>
                      <div>
                        <span className="text-[10px] uppercase text-slate-400">
                          Resolution
                        </span>
                        <div className="mt-0.5 font-mono font-semibold text-emerald-700">
                          {c.resolution_code ?? "—"}
                        </div>
                      </div>
                    </div>

                    {c.notes && (
                      <div className="text-[11px] text-slate-600">
                        <strong className="text-slate-800">Notes:</strong>{" "}
                        {c.notes}
                      </div>
                    )}

                    {c.status !== "closed" && (
                      <div className="space-y-2.5 rounded-lg border border-slate-200 bg-slate-50/70 p-3">
                        <input
                          type="text"
                          placeholder="Action note (recorded in immutable audit log)"
                          value={note}
                          onChange={(e) =>
                            setNoteInput((prev) => ({
                              ...prev,
                              [c.case_id]: e.target.value,
                            }))
                          }
                          className="w-full rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-900 placeholder:text-slate-400 focus:border-sky-500 focus:outline-none"
                        />

                        {(c.status === "new" || c.status === "escalated") && (
                          <div className="space-y-2">
                            <div className="flex flex-wrap items-center gap-2">
                              <select
                                value={selectedCrewId}
                                onChange={(e) =>
                                  setCrewPick((prev) => ({
                                    ...prev,
                                    [c.case_id]: e.target.value,
                                  }))
                                }
                                className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 font-mono text-xs text-slate-800"
                              >
                                {crews.map((cr) => (
                                  <option key={cr.crew_id} value={cr.crew_id}>
                                    {cr.crew_id} ({cr.crew_type}) —{" "}
                                    {cr.available_now
                                      ? `${cr.remaining_capacity} free`
                                      : `${cr.status} (override required)`}
                                  </option>
                                ))}
                              </select>
                              <button
                                disabled={readOnly}
                                onClick={() =>
                                  onAssign(
                                    c.case_id,
                                    selectedCrewId,
                                    note,
                                    needsOverride && overrideReason
                                      ? overrideReason
                                      : undefined
                                  )
                                }
                                className="inline-flex items-center gap-1.5 rounded-md bg-sky-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-sky-700 disabled:cursor-not-allowed disabled:opacity-40"
                              >
                                <Send className="h-3 w-3" />
                                Assign Crew
                              </button>
                            </div>

                            {needsOverride && (
                              <div className="rounded-md border border-amber-300 bg-amber-50 p-2.5">
                                <div className="mb-1 text-[10px] font-semibold text-amber-900">
                                  Crew {selectedCrewId} is{" "}
                                  {(chosenCrew?.status ?? "unavailable").replace("_", " ")} / at
                                  capacity. Provide a reason for manual override:
                                </div>
                                <input
                                  type="text"
                                  placeholder="Required manual override reason..."
                                  value={overrideReason}
                                  onChange={(e) =>
                                    setOverrideInput((prev) => ({
                                      ...prev,
                                      [c.case_id]: e.target.value,
                                    }))
                                  }
                                  className="w-full rounded border border-amber-300 bg-white px-2 py-1 text-[11px] text-slate-900 placeholder:text-slate-400"
                                />
                              </div>
                            )}
                          </div>
                        )}

                        {c.status !== "new" && (
                          <div className="flex flex-wrap items-center gap-2 pt-1">
                            {c.status === "assigned" && (
                              <button
                                disabled={readOnly}
                                onClick={() =>
                                  onTransition(c.case_id, "acknowledge", note)
                                }
                                className="rounded-md border border-blue-200 bg-blue-50 px-2.5 py-1.5 font-semibold text-blue-700 transition hover:bg-blue-100 disabled:opacity-40"
                              >
                                Acknowledge
                              </button>
                            )}
                            {(c.status === "assigned" ||
                              c.status === "acknowledged" ||
                              c.status === "escalated") && (
                              <button
                                disabled={readOnly}
                                onClick={() =>
                                  onTransition(c.case_id, "investigate", note)
                                }
                                className="rounded-md border border-amber-200 bg-amber-50 px-2.5 py-1.5 font-semibold text-amber-800 transition hover:bg-amber-100 disabled:opacity-40"
                              >
                                Investigate
                              </button>
                            )}
                            {c.status !== "escalated" && (
                              <button
                                disabled={readOnly}
                                onClick={() =>
                                  onTransition(c.case_id, "escalate", note)
                                }
                                className="inline-flex items-center gap-1 rounded-md border border-rose-200 bg-rose-50 px-2.5 py-1.5 font-semibold text-rose-700 transition hover:bg-rose-100 disabled:opacity-40"
                              >
                                <ShieldAlert className="h-3 w-3" />
                                Escalate
                              </button>
                            )}

                            <div className="ml-auto flex flex-wrap items-center gap-1.5">
                              <select
                                value={code}
                                onChange={(e) =>
                                  setResCode((prev) => ({
                                    ...prev,
                                    [c.case_id]: e.target.value,
                                  }))
                                }
                                className="rounded-md border border-slate-200 bg-white px-2 py-1.5 font-mono text-[11px] text-slate-700"
                              >
                                <option value="leak_repaired">
                                  leak_repaired
                                </option>
                                <option value="false_positive_billing">
                                  false_positive_billing
                                </option>
                                <option value="false_positive_demand">
                                  false_positive_demand
                                </option>
                                <option value="sensor_recalibrated">
                                  sensor_recalibrated
                                </option>
                                <option value="no_leak_found">
                                  no_leak_found
                                </option>
                              </select>
                              <button
                                disabled={readOnly}
                                onClick={() =>
                                  onTransition(c.case_id, "close", note, code)
                                }
                                className="inline-flex items-center gap-1 rounded-md bg-emerald-600 px-3 py-1.5 font-semibold text-white transition hover:bg-emerald-700 disabled:opacity-40"
                              >
                                <CheckCircle2 className="h-3 w-3" />
                                Close Case
                              </button>
                            </div>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Right 40%: Immutable Audit Log */}
      <div className="xl:col-span-5">
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-50/80 px-4 py-3">
            <div className="flex items-center gap-2 text-sm font-bold text-slate-900">
              <History className="h-4 w-4 text-emerald-600" />
              Immutable Audit Log ({audit.length})
            </div>
            <div className="flex items-center gap-1.5">
              <a
                href="/api/v1/audit/export?format=json"
                download="audit_log.json"
                className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
              >
                <Download className="h-3 w-3" />
                JSON
              </a>
              <a
                href="/api/v1/audit/export?format=csv"
                download="audit_log.csv"
                className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
              >
                <Download className="h-3 w-3" />
                CSV
              </a>
            </div>
          </div>

          <div className="max-h-[700px] divide-y divide-slate-100 overflow-y-auto">
            {audit.length === 0 ? (
              <div className="p-8 text-center text-xs text-slate-500">
                No audit entries yet. Create or transition a case, or replay
                Scenario E to view append-only history.
              </div>
            ) : (
              audit.map((entry) => {
                const isOpen = Boolean(expandedAudit[entry.id]);
                return (
                  <div key={entry.id} className="p-3.5 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="rounded bg-sky-50 px-1.5 py-0.5 font-mono text-[10px] font-bold text-sky-700 ring-1 ring-sky-200">
                          {entry.action}
                        </span>
                        <span className="font-mono font-bold text-slate-900">
                          {entry.entity_id}
                        </span>
                        <span className="text-[10px] text-slate-400">
                          ({entry.entity_type})
                        </span>
                      </div>
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-600">
                        {entry.actor}
                      </span>
                    </div>

                    {entry.note && (
                      <p className="mt-1 text-[11px] text-slate-600">
                        {entry.note}
                      </p>
                    )}

                    <div className="mt-1.5 flex items-center justify-between gap-2 font-mono text-[10px] tabular-nums text-slate-400">
                      <span>
                        Rec: {entry.ts.slice(11, 19)}Z · Sim:{" "}
                        {entry.sim_ts ?? "—"}
                      </span>
                      {(entry.before || entry.after) && (
                        <button
                          type="button"
                          onClick={() =>
                            setExpandedAudit((prev) => ({
                              ...prev,
                              [entry.id]: !isOpen,
                            }))
                          }
                          className="inline-flex items-center gap-0.5 font-semibold text-sky-700 hover:text-sky-900"
                        >
                          {isOpen ? (
                            <ChevronDown className="h-3 w-3" />
                          ) : (
                            <ChevronRight className="h-3 w-3" />
                          )}
                          Diff JSON
                        </button>
                      )}
                    </div>

                    {isOpen && (
                      <div className="mt-2 grid grid-cols-1 gap-2 rounded-lg border border-slate-200 bg-slate-50 p-2.5 font-mono text-[10px]">
                        {entry.before && (
                          <div>
                            <div className="mb-0.5 font-semibold text-rose-700">
                              Before:
                            </div>
                            <pre className="max-h-28 overflow-auto whitespace-pre-wrap text-slate-600">
                              {JSON.stringify(entry.before, null, 2)}
                            </pre>
                          </div>
                        )}
                        {entry.after && (
                          <div>
                            <div className="mb-0.5 font-semibold text-emerald-700">
                              After:
                            </div>
                            <pre className="max-h-28 overflow-auto whitespace-pre-wrap text-slate-800">
                              {JSON.stringify(entry.after, null, 2)}
                            </pre>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
