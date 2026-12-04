import React, { useState } from "react";
import {
  CheckCircle2,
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
  new: "bg-slate-700 text-slate-200",
  assigned: "bg-cyan-500/25 text-cyan-200 ring-1 ring-cyan-500/40",
  acknowledged: "bg-blue-500/25 text-blue-200 ring-1 ring-blue-500/40",
  investigating: "bg-amber-500/25 text-amber-200 ring-1 ring-amber-500/40",
  escalated: "bg-rose-500/25 text-rose-200 ring-1 ring-rose-500/40",
  closed: "bg-emerald-500/20 text-emerald-200 ring-1 ring-emerald-500/40",
};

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
      {/* Left: Human-in-the-Loop Case Management */}
      <div className="space-y-4 xl:col-span-7">
        {/* Open New Case Form */}
        <form
          onSubmit={handleCreate}
          className="rounded-xl border border-slate-800 bg-slate-900/60 p-4"
        >
          <div className="mb-2.5 flex items-center gap-2 text-xs font-semibold text-white">
            <FolderPlus className="h-4 w-4 text-cyan-400" />
            Open Human-Owned Investigation Case
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={newDma}
              onChange={(e) => setNewDma(e.target.value)}
              className="rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1.5 font-mono text-xs text-slate-100"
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
              className="min-w-[200px] flex-1 rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 placeholder:text-slate-500"
            />
            <button
              type="submit"
              disabled={readOnly}
              className="inline-flex items-center gap-1.5 rounded-md bg-cyan-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-40"
            >
              <FolderPlus className="h-3.5 w-3.5" />
              Create Case
            </button>
          </div>
        </form>

        {/* Cases List */}
        <div className="overflow-hidden rounded-xl border border-slate-800 bg-slate-900/60">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 bg-slate-900/90 px-4 py-2.5">
            <div className="flex items-center gap-2 text-sm font-semibold text-white">
              <ClipboardList className="h-4 w-4 text-cyan-400" />
              Active &amp; Historical Cases ({filteredCases.length})
            </div>
            <div className="flex gap-1 text-[11px]">
              {["all", "new", "assigned", "acknowledged", "investigating", "escalated", "closed"].map(
                (st) => (
                  <button
                    key={st}
                    onClick={() => setStatusFilter(st)}
                    className={`rounded px-2 py-0.5 capitalize ${
                      statusFilter === st
                        ? "bg-cyan-500/25 text-cyan-200"
                        : "text-slate-400 hover:bg-slate-800"
                    }`}
                  >
                    {st}
                  </button>
                )
              )}
            </div>
          </div>

          {filteredCases.length === 0 ? (
            <div className="p-6 text-center text-xs text-slate-400">
              No cases yet. Click <strong>Open Case</strong> on any DMA (e.g., DMA-GUL-014) or use the form above to start a human-owned workflow.
            </div>
          ) : (
            <div className="divide-y divide-slate-800">
              {filteredCases.map((c) => {
                const selectedCrew = crewPick[c.case_id] ?? "CREW-N1";
                const note = noteInput[c.case_id] ?? "";
                const overrideReason = overrideInput[c.case_id] ?? "";
                const code = resCode[c.case_id] ?? "leak_repaired";

                return (
                  <div key={c.case_id} className="space-y-3 p-4 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-sm font-bold text-white">
                          {c.case_id}
                        </span>
                        <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-cyan-300">
                          {c.dma_id}
                        </span>
                        {c.wo_id && (
                          <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-slate-300">
                            WO: {c.wo_id}
                          </span>
                        )}
                        <span
                          className={`rounded px-2 py-0.5 text-[10px] font-semibold uppercase ${
                            STATUS_BADGE[c.status] ?? STATUS_BADGE.new
                          }`}
                        >
                          {c.status}
                        </span>
                      </div>
                      <span className="font-mono text-[10px] text-slate-400">
                        Sim TS: {formatUtcAndLocal(c.sim_ts)}
                      </span>
                    </div>

                    <div className="grid grid-cols-2 gap-2 rounded-lg bg-slate-950/70 p-2.5 text-[11px] sm:grid-cols-4">
                      <div>
                        <span className="text-slate-500">Owner Crew</span>
                        <div className="font-mono text-slate-200">
                          {c.owner_crew_id ?? "Unassigned"}
                        </div>
                      </div>
                      <div>
                        <span className="text-slate-500">Assignee Role</span>
                        <div className="font-mono text-slate-200">
                          {c.assignee_role ?? "—"}
                        </div>
                      </div>
                      <div>
                        <span className="text-slate-500">Pattern</span>
                        <div className="truncate font-mono text-slate-200">
                          {c.pattern ?? "—"}
                        </div>
                      </div>
                      <div>
                        <span className="text-slate-500">Resolution</span>
                        <div className="font-mono text-emerald-300">
                          {c.resolution_code ?? "—"}
                        </div>
                      </div>
                    </div>

                    {c.notes && (
                      <div className="text-[11px] text-slate-300">
                        <strong>Notes:</strong> {c.notes}
                      </div>
                    )}

                    {/* Workflow Action Controls */}
                    {c.status !== "closed" && (
                      <div className="space-y-2 rounded-lg border border-slate-800 bg-slate-950/50 p-3">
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
                          className="w-full rounded border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs text-slate-100 placeholder:text-slate-500"
                        />

                        {(c.status === "new" || c.status === "escalated") && (
                          <div className="flex flex-wrap items-center gap-2">
                            <select
                              value={selectedCrew}
                              onChange={(e) =>
                                setCrewPick((prev) => ({
                                  ...prev,
                                  [c.case_id]: e.target.value,
                                }))
                              }
                              className="rounded border border-slate-700 bg-slate-900 px-2 py-1 font-mono text-xs text-slate-100"
                            >
                              {crews.map((cr) => (
                                <option key={cr.crew_id} value={cr.crew_id}>
                                  {cr.crew_id} ({cr.crew_type}) —{" "}
                                  {cr.available_now
                                    ? `${cr.remaining_capacity} free`
                                    : cr.status}
                                </option>
                              ))}
                            </select>
                            <input
                              type="text"
                              placeholder="Override reason (only if crew busy/off-shift)"
                              value={overrideReason}
                              onChange={(e) =>
                                setOverrideInput((prev) => ({
                                  ...prev,
                                  [c.case_id]: e.target.value,
                                }))
                              }
                              className="min-w-[180px] flex-1 rounded border border-slate-700 bg-slate-900 px-2 py-1 text-[11px] text-slate-200 placeholder:text-slate-500"
                            />
                            <button
                              disabled={readOnly}
                              onClick={() =>
                                onAssign(
                                  c.case_id,
                                  selectedCrew,
                                  note,
                                  overrideReason || undefined
                                )
                              }
                              className="inline-flex items-center gap-1 rounded bg-cyan-500 px-2.5 py-1 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-40"
                            >
                              <Send className="h-3 w-3" />
                              Assign Crew
                            </button>
                          </div>
                        )}

                        {c.status !== "new" && (
                          <div className="flex flex-wrap items-center gap-2">
                            {c.status === "assigned" && (
                              <button
                                disabled={readOnly}
                                onClick={() => onTransition(c.case_id, "acknowledge", note)}
                                className="rounded bg-blue-500/25 px-2.5 py-1 font-medium text-blue-200 ring-1 ring-blue-500/40 hover:bg-blue-500/35 disabled:opacity-40"
                              >
                                Acknowledge
                              </button>
                            )}
                            {(c.status === "assigned" ||
                              c.status === "acknowledged" ||
                              c.status === "escalated") && (
                              <button
                                disabled={readOnly}
                                onClick={() => onTransition(c.case_id, "investigate", note)}
                                className="rounded bg-amber-500/25 px-2.5 py-1 font-medium text-amber-200 ring-1 ring-amber-500/40 hover:bg-amber-500/35 disabled:opacity-40"
                              >
                                Investigate
                              </button>
                            )}
                            {c.status !== "escalated" && (
                              <button
                                disabled={readOnly}
                                onClick={() => onTransition(c.case_id, "escalate", note)}
                                className="inline-flex items-center gap-1 rounded bg-rose-500/25 px-2.5 py-1 font-medium text-rose-200 ring-1 ring-rose-500/40 hover:bg-rose-500/35 disabled:opacity-40"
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
                                className="rounded border border-slate-700 bg-slate-900 px-2 py-1 font-mono text-[11px] text-slate-200"
                              >
                                <option value="leak_repaired">leak_repaired</option>
                                <option value="false_positive_billing">false_positive_billing</option>
                                <option value="false_positive_demand">false_positive_demand</option>
                                <option value="sensor_recalibrated">sensor_recalibrated</option>
                                <option value="no_leak_found">no_leak_found</option>
                              </select>
                              <button
                                disabled={readOnly}
                                onClick={() =>
                                  onTransition(c.case_id, "close", note, code)
                                }
                                className="inline-flex items-center gap-1 rounded bg-emerald-500 px-2.5 py-1 font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-40"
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

      {/* Right: Immutable Audit Timeline & Export */}
      <div className="xl:col-span-5">
        <div className="overflow-hidden rounded-xl border border-slate-800 bg-slate-900/60">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 bg-slate-900/90 px-4 py-2.5">
            <div className="flex items-center gap-2 text-sm font-semibold text-white">
              <History className="h-4 w-4 text-emerald-400" />
              Immutable Audit Log ({audit.length})
            </div>
            <div className="flex items-center gap-1.5">
              <a
                href="/api/v1/audit/export?format=json"
                download="audit_log.json"
                className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2 py-1 text-[11px] text-slate-200 hover:bg-slate-700"
              >
                <Download className="h-3 w-3" />
                JSON
              </a>
              <a
                href="/api/v1/audit/export?format=csv"
                download="audit_log.csv"
                className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2 py-1 text-[11px] text-slate-200 hover:bg-slate-700"
              >
                <Download className="h-3 w-3" />
                CSV
              </a>
            </div>
          </div>

          <div className="max-h-[680px] divide-y divide-slate-800/80 overflow-y-auto">
            {audit.length === 0 ? (
              <div className="p-6 text-center text-xs text-slate-400">
                No audit entries yet. Create or transition a case, or replay Scenario E to record immutable audit history.
              </div>
            ) : (
              audit.map((entry) => (
                <div key={entry.id} className="p-3 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5">
                      <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-cyan-300">
                        {entry.action}
                      </span>
                      <span className="font-mono font-semibold text-white">
                        {entry.entity_id}
                      </span>
                      <span className="text-[10px] text-slate-400">
                        ({entry.entity_type})
                      </span>
                    </div>
                    <span className="font-mono text-[10px] text-slate-400">
                      by {entry.actor}
                    </span>
                  </div>
                  {entry.note && (
                    <p className="mt-1 text-[11px] text-slate-300">{entry.note}</p>
                  )}
                  <div className="mt-1 font-mono text-[10px] text-slate-500">
                    Recorded: {entry.ts} · Sim: {entry.sim_ts ?? "—"}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
