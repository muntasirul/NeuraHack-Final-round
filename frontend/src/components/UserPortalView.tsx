import React, { useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Droplets,
  Languages,
  MapPin,
  MessageSquarePlus,
  Send,
  Sparkles,
  UserCheck,
} from "lucide-react";
import { api, formatUtcAndLocal } from "../api";
import type {
  PriorityItem,
  RecentReportItem,
  UserReportSubmissionResponse,
} from "../types";

interface Props {
  operator: string;
  items: PriorityItem[];
  recentReports: RecentReportItem[];
  readOnly: boolean;
  onSubmitReport: (payload: {
    text: string;
    channel: string;
    landmark: string | null;
    dma_id_hint: string | null;
  }) => Promise<UserReportSubmissionResponse>;
  onInspectInController: (dmaId?: string | null) => void;
}

const ISSUE_PRESETS: { label: string; bn: string; sample: string; landmark: string }[] = [
  {
    label: "Pipe Leak / Burst",
    bn: "পাইপ ফাটা",
    sample: "মিরপুর ১০ গোলচত্বরের কাছে মেইন পাইপ ফেটে পরিষ্কার পানি নষ্ট হচ্ছে",
    landmark: "Mirpur 10 Circle",
  },
  {
    label: "No Water",
    bn: "পানি নেই",
    sample: "ধানমন্ডি ২৭-এ সকাল থেকে কলে এক ফোঁটা পানি নেই",
    landmark: "Dhanmondi 27",
  },
  {
    label: "Low Pressure",
    bn: "চাপ কম",
    sample: "beribadh road e panir chap khub kom, shower e matro trickle",
    landmark: "Mohammadpur Beribadh",
  },
  {
    label: "Waterlogging",
    bn: "জলাবদ্ধতা",
    sample: "বৃষ্টির পর যাত্রাবাড়ী কদমতলী রাস্তায় ড্রেন বন্ধ হয়ে জলাবদ্ধতা হয়েছে",
    landmark: "Jatrabari Kadamtali",
  },
];

const INTENT_BADGE: Record<string, string> = {
  leak_burst: "bg-rose-50 text-rose-700 ring-1 ring-rose-200",
  no_water: "bg-amber-50 text-amber-800 ring-1 ring-amber-200",
  low_pressure: "bg-sky-50 text-sky-700 ring-1 ring-sky-200",
  waterlogging: "bg-indigo-50 text-indigo-700 ring-1 ring-indigo-200",
  general: "bg-slate-100 text-slate-600 ring-1 ring-slate-200",
};

const CASE_STATUS_BADGE: Record<string, string> = {
  new: "bg-sky-50 text-sky-700 ring-1 ring-sky-200",
  assigned: "bg-amber-50 text-amber-800 ring-1 ring-amber-200",
  acknowledged: "bg-indigo-50 text-indigo-700 ring-1 ring-indigo-200",
  investigating: "bg-orange-50 text-orange-800 ring-1 ring-orange-200",
  escalated: "bg-rose-50 text-rose-700 ring-1 ring-rose-200",
  closed: "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200",
};

export const UserPortalView: React.FC<Props> = ({
  operator,
  items,
  recentReports,
  readOnly,
  onSubmitReport,
  onInspectInController,
}) => {
  const [text, setText] = useState("");
  const [dmaHint, setDmaHint] = useState("");
  const [landmark, setLandmark] = useState("");
  const [channel, setChannel] = useState("app");
  const [submitting, setSubmitting] = useState(false);
  const [previewing, setPreviewing] = useState(false);
  const [preview, setPreview] = useState<any>(null);
  const [lastSubmitted, setLastSubmitted] =
    useState<UserReportSubmissionResponse | null>(null);
  const [reportFilter, setReportFilter] = useState<"mine" | "all">("mine");

  const handleApplyPreset = (preset: (typeof ISSUE_PRESETS)[number]) => {
    setText(preset.sample);
    setLandmark(preset.landmark);
    setDmaHint("");
    setPreview(null);
  };

  const handleAiPreview = async () => {
    const trimmed = text.trim();
    if (trimmed.length < 3) return;
    setPreviewing(true);
    try {
      const res = await api.previewNlp(trimmed, landmark.trim() || undefined);
      setPreview(res);
    } catch {
      setPreview(null);
    } finally {
      setPreviewing(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = text.trim();
    if (trimmed.length < 3 || readOnly) return;
    setSubmitting(true);
    try {
      const res = await onSubmitReport({
        text: trimmed,
        channel,
        landmark: landmark.trim() || null,
        dma_id_hint: dmaHint || null,
      });
      setLastSubmitted(res);
      setPreview(res.nlp);
      setText("");
      setLandmark("");
      setDmaHint("");
    } finally {
      setSubmitting(false);
    }
  };

  const userPortalReports = recentReports.filter(
    (r) => r.source === "user_portal" || r.submitted_by === operator
  );
  const displayedReports =
    reportFilter === "mine" && userPortalReports.length > 0
      ? userPortalReports
      : reportFilter === "mine"
      ? []
      : recentReports;

  const activeAdvisories = items.filter((it) => it.priority_score >= 20).slice(0, 4);

  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
      {/* Left Column: Citizen Water Complaint Form */}
      <div className="space-y-4 lg:col-span-5">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="mb-3 flex items-start justify-between gap-2">
            <div>
              <h2 className="flex items-center gap-2 text-sm font-bold text-slate-900">
                <MessageSquarePlus className="h-4 w-4 text-emerald-600" />
                Report a Water Problem
              </h2>
              <p className="mt-0.5 text-xs text-slate-500">
                Submit in <strong className="font-bengali">বাংলা</strong>, Banglish,
                or English — routed live to Dhaka WASA Control Room.
              </p>
            </div>
            <span className="shrink-0 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 font-mono text-[10px] font-semibold text-emerald-800">
              {operator}
            </span>
          </div>

          {/* Quick Issue Presets */}
          <div className="mb-3">
            <div className="mb-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-400">
              Quick Issue Templates
            </div>
            <div className="grid grid-cols-2 gap-1.5">
              {ISSUE_PRESETS.map((p) => (
                <button
                  key={p.label}
                  type="button"
                  onClick={() => handleApplyPreset(p)}
                  className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-left text-[11px] transition hover:border-sky-300 hover:bg-sky-50"
                >
                  <div className="font-semibold text-slate-800">{p.label}</div>
                  <div className="font-bengali text-[10px] text-slate-500">
                    {p.bn}
                  </div>
                </button>
              ))}
            </div>
          </div>

          <form onSubmit={handleSubmit} className="space-y-3 text-xs">
            <div>
              <label className="mb-1 block text-[11px] font-semibold text-slate-700">
                Describe Your Water Problem *
              </label>
              <textarea
                rows={3}
                required
                minLength={3}
                maxLength={2000}
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder="উদাহরণ: মিরপুর ১০ এ সকাল থেকে পানি নেই / Pipe burst near Beribadh road..."
                className="font-bengali w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs text-slate-900 placeholder:text-slate-400 focus:border-sky-500 focus:outline-none focus:ring-1 focus:ring-sky-500"
              />
            </div>

            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-[11px] font-semibold text-slate-700">
                  Area / DMA (Optional)
                </label>
                <select
                  value={dmaHint}
                  onChange={(e) => setDmaHint(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800 focus:border-sky-500 focus:outline-none"
                >
                  <option value="">Auto-detect from message</option>
                  {items.map((it) => (
                    <option key={it.dma_id} value={it.dma_id}>
                      {it.dma_name} ({it.dma_id})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="mb-1 block text-[11px] font-semibold text-slate-700">
                  Nearby Landmark (Optional)
                </label>
                <input
                  type="text"
                  value={landmark}
                  onChange={(e) => setLandmark(e.target.value)}
                  placeholder="e.g., Mirpur 10, Beribadh, Rd 27"
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800 placeholder:text-slate-400 focus:border-sky-500 focus:outline-none"
                />
              </div>
            </div>

            <div>
              <label className="mb-1 block text-[11px] font-semibold text-slate-700">
                Reporting Channel
              </label>
              <div className="grid grid-cols-4 gap-1.5">
                {[
                  { id: "app", label: "Mobile App" },
                  { id: "call_center", label: "Call Center" },
                  { id: "ward_booth", label: "Ward Booth" },
                  { id: "social", label: "Social" },
                ].map((ch) => (
                  <button
                    key={ch.id}
                    type="button"
                    onClick={() => setChannel(ch.id)}
                    className={`rounded-lg border px-2 py-1.5 text-[11px] font-medium transition ${
                      channel === ch.id
                        ? "border-sky-500 bg-sky-50 font-semibold text-sky-800"
                        : "border-slate-200 bg-slate-50 text-slate-600 hover:bg-slate-100"
                    }`}
                  >
                    {ch.label}
                  </button>
                ))}
              </div>
            </div>

            {readOnly && (
              <div className="flex items-center gap-1.5 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-[11px] text-rose-800">
                <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                Complaint submission is paused while DB Snapshot Mode is active.
              </div>
            )}

            <div className="flex flex-wrap items-center gap-2 pt-1">
              <button
                type="button"
                disabled={readOnly || previewing || text.trim().length < 3}
                onClick={handleAiPreview}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
              >
                <Sparkles className="h-3.5 w-3.5 text-sky-600" />
                {previewing ? "Checking..." : "AI Pre-Check"}
              </button>
              <button
                type="submit"
                disabled={readOnly || submitting || text.trim().length < 3}
                className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-40"
              >
                <Send className="h-3.5 w-3.5" />
                {submitting ? "Submitting..." : "Submit Water Complaint"}
              </button>
            </div>
          </form>

          {/* Live AI NLP Pre-Check Box */}
          {preview && (
            <div className="mt-3 rounded-xl border border-sky-200 bg-sky-50/70 p-3 text-[11px]">
              <div className="mb-1.5 flex items-center justify-between font-bold text-sky-900">
                <span className="inline-flex items-center gap-1">
                  <Languages className="h-3.5 w-3.5" />
                  Bilingual NLP Classification
                </span>
                <span className="font-mono text-[10px] font-medium text-sky-700">
                  {preview.latency_ms} ms
                </span>
              </div>
              <div className="flex flex-wrap gap-1.5">
                <span className="rounded bg-white px-1.5 py-0.5 font-mono text-[10px] font-semibold uppercase text-sky-800 ring-1 ring-sky-200">
                  lang: {preview.detected_language}
                </span>
                {(preview.intents ?? []).map((it: string) => (
                  <span
                    key={it}
                    className={`rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold ${
                      INTENT_BADGE[it] ?? INTENT_BADGE.general
                    }`}
                  >
                    {it}
                  </span>
                ))}
                <span
                  className={`rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold ${
                    preview.location?.needs_review
                      ? "bg-amber-100 text-amber-800"
                      : "bg-emerald-100 text-emerald-800"
                  }`}
                >
                  DMA: {preview.location?.resolved_dma_id ?? "Needs Review"} (
                  {Math.round((preview.location?.geo_confidence ?? 0) * 100)}%)
                </span>
              </div>
            </div>
          )}
        </div>

        {/* Submission Receipt Card */}
        {lastSubmitted && (
          <div className="rounded-xl border border-emerald-300 bg-emerald-50/85 p-4 shadow-sm">
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-center gap-1.5 text-xs font-bold text-emerald-900">
                <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                Complaint Logged —{" "}
                <span className="font-mono">{lastSubmitted.report_id}</span>
              </div>
              <span className="rounded bg-white px-2 py-0.5 font-mono text-[10px] font-semibold text-emerald-700 ring-1 ring-emerald-200">
                Audit: {lastSubmitted.submitted_by}
              </span>
            </div>
            <p className="font-bengali mt-2 rounded-lg border border-emerald-200 bg-white px-3 py-2 text-xs text-slate-800">
              “{lastSubmitted.text}”
            </p>
            {lastSubmitted.dma_summary && (
              <div className="mt-2.5 space-y-1.5 text-[11px] text-emerald-950">
                <div className="flex flex-wrap items-center gap-2 font-mono text-[10.5px]">
                  <span>
                    Area: <strong>{lastSubmitted.dma_summary.dma_name}</strong> (
                    {lastSubmitted.dma_summary.dma_id})
                  </span>
                  <span>
                    Queue Rank: <strong>#{lastSubmitted.dma_summary.rank}</strong>
                  </span>
                  <span>
                    Score:{" "}
                    <strong>
                      {lastSubmitted.dma_summary.priority_score.toFixed(1)}
                    </strong>
                  </span>
                </div>
                <p className="font-bengali text-[12.5px] leading-relaxed text-emerald-900">
                  {lastSubmitted.dma_summary.bangla_alert}
                </p>
              </div>
            )}
            <button
              type="button"
              onClick={() =>
                onInspectInController(
                  lastSubmitted.nlp?.location?.resolved_dma_id
                )
              }
              className="mt-3 inline-flex items-center gap-1.5 rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-sky-700"
            >
              View Live Impact in Controller Panel
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>
        )}
      </div>

      {/* Right Column: Submitted Complaints Tracker & Area Advisories */}
      <div className="space-y-4 lg:col-span-7">
        {/* Submitted Complaints & Live Case Status */}
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="flex items-center gap-1.5 text-xs font-bold text-slate-900">
                <UserCheck className="h-4 w-4 text-sky-600" />
                Submitted Water Complaints &amp; Control-Room Status
              </h3>
              <p className="text-[11px] text-slate-500">
                Track how your complaints link to active Dhaka WASA field cases
              </p>
            </div>
            <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5 text-[11px] font-medium">
              <button
                type="button"
                onClick={() => setReportFilter("mine")}
                className={`rounded-md px-2.5 py-1 transition ${
                  reportFilter === "mine"
                    ? "bg-white font-semibold text-emerald-700 shadow-sm"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                User Portal ({userPortalReports.length})
              </button>
              <button
                type="button"
                onClick={() => setReportFilter("all")}
                className={`rounded-md px-2.5 py-1 transition ${
                  reportFilter === "all"
                    ? "bg-white font-semibold text-sky-700 shadow-sm"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                All Feed ({recentReports.length})
              </button>
            </div>
          </div>

          {displayedReports.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50 p-6 text-center text-xs text-slate-500">
              No citizen portal complaints submitted yet. Use the form on the left
              to report a water issue in বাংলা, Banglish, or English.
            </div>
          ) : (
            <div className="max-h-[420px] space-y-2.5 overflow-y-auto pr-1">
              {displayedReports.map((r) => (
                <div
                  key={r.report_id}
                  className="rounded-xl border border-slate-200 bg-slate-50/70 p-3 text-xs transition hover:border-slate-300"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="font-mono text-[11px] font-bold text-slate-900">
                        {r.report_id}
                      </span>
                      {r.submitted_by && (
                        <span className="rounded bg-emerald-100 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-emerald-800">
                          {r.submitted_by}
                        </span>
                      )}
                      <span className="rounded bg-white px-1.5 py-0.5 font-mono text-[10px] uppercase text-slate-600 ring-1 ring-slate-200">
                        {r.channel}
                      </span>
                      {r.intents.map((it) => (
                        <span
                          key={it}
                          className={`rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold ${
                            INTENT_BADGE[it] ?? INTENT_BADGE.general
                          }`}
                        >
                          {it}
                        </span>
                      ))}
                    </div>

                    {r.linked_case ? (
                      <span
                        className={`rounded-full px-2 py-0.5 font-mono text-[10px] font-bold uppercase ${
                          CASE_STATUS_BADGE[r.linked_case.status] ??
                          CASE_STATUS_BADGE.new
                        }`}
                      >
                        {r.linked_case.case_id}: {r.linked_case.status}
                        {r.linked_case.owner_crew_id
                          ? ` (${r.linked_case.owner_crew_id})`
                          : ""}
                      </span>
                    ) : (
                      <span className="rounded-full bg-slate-200/80 px-2 py-0.5 font-mono text-[10px] font-medium text-slate-600">
                        Queued in Control Center
                      </span>
                    )}
                  </div>

                  <p className="font-bengali mt-1.5 text-[13px] text-slate-800">
                    {r.text}
                  </p>

                  <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[10.5px] text-slate-500">
                    <span className="inline-flex items-center gap-1">
                      <MapPin className="h-3 w-3 text-sky-600" />
                      {r.resolved_dma_id ? (
                        <>
                          <strong className="text-slate-700">
                            {r.dma_name ?? r.resolved_dma_id}
                          </strong>{" "}
                          <span className="font-mono">({r.resolved_dma_id})</span>
                          {r.dma_rank != null && (
                            <span className="ml-1 rounded bg-sky-50 px-1.5 py-0.5 font-mono text-[10px] text-sky-700">
                              Rank #{r.dma_rank}
                            </span>
                          )}
                        </>
                      ) : (
                        <span className="text-amber-700">
                          Location needs operator review
                        </span>
                      )}
                      {r.landmark && <span>· {r.landmark}</span>}
                    </span>
                    <span className="font-mono tabular-nums">
                      {formatUtcAndLocal(r.ts)}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Public Dhaka Water Advisories */}
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="flex items-center gap-1.5 text-xs font-bold text-slate-900">
              <Droplets className="h-4 w-4 text-sky-600" />
              Live Dhaka Area Water Advisories (বাংলা সতর্কবার্তা)
            </h3>
            <span className="font-mono text-[10px] text-slate-500">
              Public-Safe Grounded Alerts
            </span>
          </div>
          {activeAdvisories.length === 0 ? (
            <div className="rounded-lg border border-emerald-200 bg-emerald-50/70 p-3 text-xs text-emerald-800">
              All monitored Dhaka DMAs are operating normally.
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              {activeAdvisories.map((it) => (
                <div
                  key={it.dma_id}
                  className="rounded-xl border border-slate-200 bg-slate-50/70 p-3 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-slate-900">
                      {it.dma_name}
                    </span>
                    <span className="rounded bg-sky-50 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-sky-700 ring-1 ring-sky-200">
                      {it.dma_id}
                    </span>
                  </div>
                  <p className="font-bengali mt-1.5 text-[12.5px] leading-relaxed text-slate-700">
                    {it.explanation.bangla_alert}
                  </p>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
