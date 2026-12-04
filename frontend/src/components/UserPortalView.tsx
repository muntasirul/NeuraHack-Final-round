import React, { useEffect, useMemo, useRef, useState } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Crosshair,
  Droplets,
  Languages,
  Map as MapIcon,
  MapPin,
  MessageSquarePlus,
  Send,
  Sparkles,
  UserCheck,
} from "lucide-react";
import { api, formatUtcAndLocal } from "../api";
import type {
  CriticalSite,
  LandmarkRecord,
  PriorityItem,
  RecentReportItem,
  UserReportSubmissionResponse,
} from "../types";

interface Props {
  operator: string;
  items: PriorityItem[];
  geoDmas: any;
  landmarks: LandmarkRecord[];
  criticalSites: CriticalSite[];
  recentReports: RecentReportItem[];
  readOnly: boolean;
  onSubmitReport: (payload: {
    text: string;
    channel: string;
    landmark: string | null;
    dma_id_hint: string | null;
    lat: number | null;
    lon: number | null;
  }) => Promise<UserReportSubmissionResponse>;
  onInspectInController: (dmaId?: string | null) => void;
}

type IssueKey = "leak_burst" | "no_water" | "low_pressure" | "waterlogging";
type TemplateLang = "bn" | "banglish" | "en";

const ISSUE_OPTIONS: { key: IssueKey; label: string; bn: string }[] = [
  { key: "leak_burst", label: "Pipe Leak / Burst", bn: "পাইপ ফাটা / লিক" },
  { key: "no_water", label: "No Water", bn: "পানি নেই" },
  { key: "low_pressure", label: "Low Pressure", bn: "পানির চাপ কম" },
  { key: "waterlogging", label: "Waterlogging", bn: "জলাবদ্ধতা" },
];

const DMA_BN_LABEL: Record<string, string> = {
  "DMA-MDP-007": "মিরপুর-১০ (ব্লক এ)",
  "DMA-GUL-014": "মোহাম্মদপুর বেড়িবাঁধ",
  "DMA-DHN-003": "ধানমন্ডি ২৭ নম্বর রোড",
  "DMA-JTR-002": "যাত্রাবাড়ী কদমতলী",
  "DMA-UTT-011": "উত্তরা সেক্টর ৭",
  "DMA-MDP-019": "মিরপুর-১২ (পল্লবী)",
  "DMA-BRD-005": "জনসন রোড",
  "DMA-MOT-012": "মতিঝিল বাণিজ্যিক এলাকা",
};

function buildDynamicComplaint(
  issue: IssueKey,
  lang: TemplateLang,
  dmaId: string,
  dmaName: string,
  landmark: string
): string {
  const placeEn = landmark || dmaName || "our area";
  const placeBn =
    (dmaId && DMA_BN_LABEL[dmaId]) || landmark || dmaName || "আমাদের এলাকায়";

  if (lang === "bn") {
    switch (issue) {
      case "leak_burst":
        return `${placeBn} এলাকায় মেইন পাইপ ফেটে পরিষ্কার পানি নষ্ট হচ্ছে`;
      case "no_water":
        return `${placeBn} এলাকায় সকাল থেকে কলে এক ফোঁটাও পানি নেই`;
      case "low_pressure":
        return `${placeBn} এলাকায় পানির চাপ খুব কম, কলে পানি ধীরে পড়ছে`;
      case "waterlogging":
        return `বৃষ্টির পর ${placeBn} রাস্তায় ড্রেন বন্ধ হয়ে জলাবদ্ধতা হয়েছে`;
    }
  }
  if (lang === "banglish") {
    switch (issue) {
      case "leak_burst":
        return `${placeEn} e main pipe fete porishkar pani noshto hocche`;
      case "no_water":
        return `${placeEn} e shokal theke bashay kono pani nei, line dry`;
      case "low_pressure":
        return `${placeEn} e panir chap khub kom, shower e matro trickle`;
      case "waterlogging":
        return `${placeEn} rastay drain block hoye jolaboddhota hoyeche`;
    }
  }
  switch (issue) {
    case "leak_burst":
      return `Main WASA pipe burst near ${placeEn}, clean water gushing onto the street`;
    case "no_water":
      return `No water supply since morning near ${placeEn}, taps are completely dry`;
    case "low_pressure":
      return `Very low water pressure near ${placeEn}, barely a thin trickle`;
    case "waterlogging":
      return `Street waterlogging near ${placeEn} due to blocked stormwater drain`;
  }
}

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

function haversineKm(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const toRad = (v: number) => (v * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLon = toRad(lon2 - lon1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
  return 6371 * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

export const UserPortalView: React.FC<Props> = ({
  operator,
  items,
  geoDmas,
  landmarks,
  criticalSites,
  recentReports,
  readOnly,
  onSubmitReport,
  onInspectInController,
}) => {
  const [selectedIssue, setSelectedIssue] = useState<IssueKey | null>(null);
  const [templateLang, setTemplateLang] = useState<TemplateLang>("bn");
  const [text, setText] = useState("");
  const [isCustomText, setIsCustomText] = useState(false);
  const [dmaHint, setDmaHint] = useState("");
  const [landmark, setLandmark] = useState("");
  const [pinCoords, setPinCoords] = useState<{ lat: number; lon: number } | null>(
    null
  );
  const [showMapPicker, setShowMapPicker] = useState(false);
  const [channel, setChannel] = useState("app");
  const [submitting, setSubmitting] = useState(false);
  const [previewing, setPreviewing] = useState(false);
  const [preview, setPreview] = useState<any>(null);
  const [lastSubmitted, setLastSubmitted] =
    useState<UserReportSubmissionResponse | null>(null);
  const [reportFilter, setReportFilter] = useState<"mine" | "all">("mine");

  // Mini Leaflet Location Picker refs.
  const mapElRef = useRef<HTMLDivElement | null>(null);
  const mapInstRef = useRef<L.Map | null>(null);
  const pinMarkerRef = useRef<L.Marker | null>(null);

  const dmaById = useMemo(() => {
    const map: Record<
      string,
      { dma_id: string; dma_name: string; lat: number; lon: number }
    > = {};
    for (const f of geoDmas?.features ?? []) {
      const p = f.properties ?? {};
      if (p.dma_id) {
        map[p.dma_id] = {
          dma_id: p.dma_id,
          dma_name: p.name ?? p.dma_id,
          lat: Number(p.centroid_lat ?? 23.78),
          lon: Number(p.centroid_lon ?? 90.39),
        };
      }
    }
    for (const it of items) {
      if (!map[it.dma_id]) {
        map[it.dma_id] = {
          dma_id: it.dma_id,
          dma_name: it.dma_name,
          lat: 23.78,
          lon: 90.39,
        };
      }
    }
    return map;
  }, [geoDmas, items]);

  const dmaLandmarks = useMemo(() => {
    const list: { label: string; lat: number; lon: number; dma_id: string }[] =
      [];
    for (const lm of landmarks) {
      if (!dmaHint || lm.dma_id === dmaHint) {
        list.push({
          label: lm.landmark,
          lat: lm.lat,
          lon: lm.lon,
          dma_id: lm.dma_id,
        });
      }
    }
    for (const site of criticalSites) {
      if (dmaHint && site.dma_id === dmaHint) {
        list.push({
          label: site.name,
          lat: site.lat,
          lon: site.lon,
          dma_id: site.dma_id,
        });
      }
    }
    return list;
  }, [landmarks, criticalSites, dmaHint]);

  const syncTemplateIfActive = (
    nextIssue: IssueKey | null,
    nextLang: TemplateLang,
    nextDmaId: string,
    nextLandmark: string,
    force = false
  ) => {
    if (!nextIssue) return;
    if (isCustomText && !force) return;
    const dmaName = nextDmaId ? dmaById[nextDmaId]?.dma_name ?? nextDmaId : "";
    setText(
      buildDynamicComplaint(nextIssue, nextLang, nextDmaId, dmaName, nextLandmark)
    );
    setIsCustomText(false);
  };

  const handleSelectDma = (nextDmaId: string) => {
    setDmaHint(nextDmaId);
    setPreview(null);
    if (!nextDmaId) {
      setPinCoords(null);
      setLandmark("");
      syncTemplateIfActive(selectedIssue, templateLang, "", "");
      return;
    }
    const matchingLm = landmarks.find((l) => l.dma_id === nextDmaId);
    const nextLm = matchingLm?.landmark ?? dmaById[nextDmaId]?.dma_name ?? "";
    setLandmark(nextLm);
    if (matchingLm) {
      setPinCoords({ lat: matchingLm.lat, lon: matchingLm.lon });
    } else if (dmaById[nextDmaId]) {
      setPinCoords({ lat: dmaById[nextDmaId].lat, lon: dmaById[nextDmaId].lon });
    }
    syncTemplateIfActive(selectedIssue, templateLang, nextDmaId, nextLm);
  };

  const handleSelectLandmarkChip = (chip: {
    label: string;
    lat: number;
    lon: number;
    dma_id: string;
  }) => {
    setDmaHint(chip.dma_id);
    setLandmark(chip.label);
    setPinCoords({ lat: chip.lat, lon: chip.lon });
    setPreview(null);
    syncTemplateIfActive(selectedIssue, templateLang, chip.dma_id, chip.label);
  };

  const handleSelectIssue = (issue: IssueKey) => {
    setSelectedIssue(issue);
    setPreview(null);
    const activeDma = dmaHint || items[0]?.dma_id || "DMA-MDP-007";
    let activeLm = landmark;
    if (!dmaHint) {
      setDmaHint(activeDma);
      const lm = landmarks.find((l) => l.dma_id === activeDma);
      activeLm = lm?.landmark ?? dmaById[activeDma]?.dma_name ?? "";
      setLandmark(activeLm);
      if (lm) setPinCoords({ lat: lm.lat, lon: lm.lon });
    }
    syncTemplateIfActive(issue, templateLang, activeDma, activeLm, true);
  };

  const handleSelectTemplateLang = (lang: TemplateLang) => {
    setTemplateLang(lang);
    if (selectedIssue) {
      syncTemplateIfActive(selectedIssue, lang, dmaHint, landmark, true);
    }
  };

  // Interactive Leaflet Dhaka Pin Picker lifecycle.
  useEffect(() => {
    if (!showMapPicker || !mapElRef.current) return;
    if (mapInstRef.current) {
      mapInstRef.current.invalidateSize();
      return;
    }
    const center: [number, number] = pinCoords
      ? [pinCoords.lat, pinCoords.lon]
      : [23.78, 90.39];

    const map = L.map(mapElRef.current, {
      center,
      zoom: 12,
      zoomControl: true,
      attributionControl: false,
    });

    const maptilerKey: string = (
      geoDmas?.map_config?.maptiler_api_key ||
      (import.meta as any).env?.VITE_MAPTILER_KEY ||
      ""
    ).trim();

    if (maptilerKey) {
      L.tileLayer(
        `https://api.maptiler.com/maps/streets-v2/{z}/{x}/{y}@2x.png?key=${encodeURIComponent(
          maptilerKey
        )}`,
        { maxZoom: 19, tileSize: 512, zoomOffset: -1 }
      ).addTo(map);
    } else {
      L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 19,
      }).addTo(map);
    }

    // Draw DMA zones lightly so citizens can click right inside their neighborhood.
    for (const feat of geoDmas?.features ?? []) {
      if (!feat.geometry) continue;
      const p = feat.properties ?? {};
      L.geoJSON(feat, {
        style: {
          color: "#0284c7",
          weight: 1.5,
          fillColor: "#38bdf8",
          fillOpacity: 0.14,
        },
      })
        .bindTooltip(`${p.name} (${p.dma_id})`, { sticky: true })
        .addTo(map);
    }

    map.on("click", (e: L.LeafletMouseEvent) => {
      const { lat, lng } = e.latlng;
      const rounded = {
        lat: Number(lat.toFixed(5)),
        lon: Number(lng.toFixed(5)),
      };
      setPinCoords(rounded);

      // Auto-resolve nearest DMA & landmark from clicked coordinates.
      let bestDma = "";
      let bestDist = Infinity;
      for (const d of Object.values(dmaById)) {
        const dist = haversineKm(rounded.lat, rounded.lon, d.lat, d.lon);
        if (dist < bestDist) {
          bestDist = dist;
          bestDma = d.dma_id;
        }
      }
      if (bestDma) {
        setDmaHint(bestDma);
        const lm = landmarks.find((l) => l.dma_id === bestDma);
        const nextLm = lm?.landmark ?? dmaById[bestDma]?.dma_name ?? "";
        setLandmark(nextLm);
        setPreview(null);
        setSelectedIssue((curIssue) => {
          if (curIssue) {
            const dmaName = dmaById[bestDma]?.dma_name ?? bestDma;
            setText(
              buildDynamicComplaint(
                curIssue,
                templateLang,
                bestDma,
                dmaName,
                nextLm
              )
            );
            setIsCustomText(false);
          }
          return curIssue;
        });
      }
    });

    mapInstRef.current = map;
    return () => {
      map.remove();
      mapInstRef.current = null;
      pinMarkerRef.current = null;
    };
  }, [showMapPicker, geoDmas, dmaById, landmarks, templateLang]);

  // Keep pin marker synced when user selects a DMA or clicks the map.
  useEffect(() => {
    const map = mapInstRef.current;
    if (!map || !pinCoords) return;
    if (pinMarkerRef.current) {
      pinMarkerRef.current.setLatLng([pinCoords.lat, pinCoords.lon]);
    } else {
      const pinIcon = L.divIcon({
        className: "user-pin",
        html: `<div style="background:#059669;color:#fff;width:24px;height:24px;border-radius:9999px;display:flex;align-items:center;justify-content:center;font-weight:800;font-size:12px;border:2.5px solid #fff;box-shadow:0 3px 10px rgba(5,150,105,0.45)">●</div>`,
        iconSize: [24, 24],
        iconAnchor: [12, 12],
      });
      pinMarkerRef.current = L.marker([pinCoords.lat, pinCoords.lon], {
        icon: pinIcon,
      }).addTo(map);
    }
    map.panTo([pinCoords.lat, pinCoords.lon], { animate: true });
  }, [pinCoords, showMapPicker]);

  const handleAiPreview = async () => {
    const trimmed = text.trim();
    if (trimmed.length < 3) return;
    setPreviewing(true);
    try {
      const res = await api.previewNlp(trimmed, {
        landmark: landmark.trim() || undefined,
        dma_id_hint: dmaHint || undefined,
        lat: pinCoords?.lat ?? null,
        lon: pinCoords?.lon ?? null,
      });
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
        lat: pinCoords?.lat ?? null,
        lon: pinCoords?.lon ?? null,
      });
      setLastSubmitted(res);
      setPreview(res.nlp);
      setText("");
      setIsCustomText(false);
      setSelectedIssue(null);
    } finally {
      setSubmitting(false);
    }
  };

  const userPortalReports = recentReports.filter(
    (r) => r.source === "user_portal" || r.submitted_by === operator
  );
  const displayedReports =
    reportFilter === "mine" ? userPortalReports : recentReports;

  const activeAdvisories = items
    .filter((it) => it.priority_score >= 20)
    .slice(0, 4);

  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
      {/* Left Column: Dynamic Location-Aware Citizen Complaint Form */}
      <div className="space-y-4 lg:col-span-5">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="mb-3 flex items-start justify-between gap-2">
            <div>
              <h2 className="flex items-center gap-2 text-sm font-bold text-slate-900">
                <MessageSquarePlus className="h-4 w-4 text-emerald-600" />
                Report a Water Problem
              </h2>
              <p className="mt-0.5 text-xs text-slate-500">
                Pick your location &amp; problem — saved live to SQLite DB and
                routed directly to the Controller Panel.
              </p>
            </div>
            <span className="shrink-0 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 font-mono text-[10px] font-semibold text-emerald-800">
              {operator}
            </span>
          </div>

          <form onSubmit={handleSubmit} className="space-y-3.5 text-xs">
            {/* Step 1: Dynamic Location Selection (Area/DMA + Interactive Dhaka Map Picker) */}
            <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3 space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-600">
                  <MapPin className="h-3.5 w-3.5 text-sky-600" />
                  1. Select Your Location
                </span>
                <button
                  type="button"
                  onClick={() => setShowMapPicker((v) => !v)}
                  className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[10.5px] font-semibold transition ${
                    showMapPicker
                      ? "border-sky-400 bg-sky-600 text-white"
                      : "border-sky-200 bg-white text-sky-700 hover:bg-sky-50"
                  }`}
                >
                  <MapIcon className="h-3 w-3" />
                  {showMapPicker ? "Hide Map Picker" : "Pin on Dhaka Map"}
                </button>
              </div>

              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-slate-700">
                    Area / DMA
                  </label>
                  <select
                    aria-label="Area / DMA"
                    value={dmaHint}
                    onChange={(e) => handleSelectDma(e.target.value)}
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
                    Nearby Landmark
                  </label>
                  <input
                    type="text"
                    aria-label="Nearby Landmark"
                    value={landmark}
                    onChange={(e) => {
                      const val = e.target.value;
                      setLandmark(val);
                      syncTemplateIfActive(selectedIssue, templateLang, dmaHint, val);
                    }}
                    placeholder="Pick chip below or type landmark"
                    className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800 placeholder:text-slate-400 focus:border-sky-500 focus:outline-none"
                  />
                </div>
              </div>

              {/* Dynamic Per-DMA Landmark Chips from SQLite Gazetteer & Critical Sites */}
              {dmaLandmarks.length > 0 && (
                <div className="flex flex-wrap items-center gap-1">
                  <span className="text-[10px] font-medium text-slate-500">
                    Quick Landmarks:
                  </span>
                  {dmaLandmarks.slice(0, 8).map((chip, idx) => (
                    <button
                      key={`${chip.dma_id}-${chip.label}-${idx}`}
                      type="button"
                      onClick={() => handleSelectLandmarkChip(chip)}
                      className={`rounded-full border px-2 py-0.5 text-[10px] font-medium transition ${
                        landmark === chip.label && dmaHint === chip.dma_id
                          ? "border-emerald-400 bg-emerald-50 font-semibold text-emerald-800"
                          : "border-slate-200 bg-white text-slate-600 hover:border-sky-300 hover:text-sky-800"
                      }`}
                    >
                      {chip.label}
                    </button>
                  ))}
                </div>
              )}

              {pinCoords && (
                <div className="flex items-center justify-between rounded-md border border-emerald-200 bg-emerald-50/70 px-2.5 py-1 font-mono text-[10px] text-emerald-800">
                  <span className="inline-flex items-center gap-1">
                    <Crosshair className="h-3 w-3" />
                    Pinned: {pinCoords.lat.toFixed(4)}, {pinCoords.lon.toFixed(4)}
                  </span>
                  <button
                    type="button"
                    onClick={() => setPinCoords(null)}
                    className="text-[10px] font-semibold text-slate-500 hover:text-slate-800"
                  >
                    Clear pin
                  </button>
                </div>
              )}

              {/* Interactive Mini Dhaka Map Picker */}
              {showMapPicker && (
                <div className="overflow-hidden rounded-lg border border-slate-300 bg-white">
                  <div
                    ref={mapElRef}
                    className="h-48 w-full cursor-crosshair"
                  />
                  <div className="border-t border-slate-200 bg-slate-50 px-2.5 py-1 text-[10px] text-slate-500">
                    Click anywhere on Dhaka to drop a pin — auto-selects nearest
                    DMA &amp; landmark.
                  </div>
                </div>
              )}
            </div>

            {/* Step 2: Dynamic Problem Selector + Template Language */}
            <div>
              <div className="mb-1.5 flex items-center justify-between gap-2">
                <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
                  2. Quick Issue Templates (Adapts to Location)
                </span>
                <div className="inline-flex rounded-md border border-slate-200 bg-slate-100 p-0.5 text-[10px] font-semibold">
                  {(
                    [
                      { id: "bn", label: "বাংলা" },
                      { id: "banglish", label: "Banglish" },
                      { id: "en", label: "EN" },
                    ] as { id: TemplateLang; label: string }[]
                  ).map((l) => (
                    <button
                      key={l.id}
                      type="button"
                      onClick={() => handleSelectTemplateLang(l.id)}
                      className={`rounded px-1.5 py-0.5 transition ${
                        templateLang === l.id
                          ? "bg-white text-sky-700 shadow-sm"
                          : "text-slate-600 hover:text-slate-900"
                      }`}
                    >
                      {l.label}
                    </button>
                  ))}
                </div>
              </div>
              <div className="grid grid-cols-2 gap-1.5">
                {ISSUE_OPTIONS.map((opt) => {
                  const active = selectedIssue === opt.key;
                  return (
                    <button
                      key={opt.key}
                      type="button"
                      onClick={() => handleSelectIssue(opt.key)}
                      className={`rounded-lg border px-2.5 py-1.5 text-left text-[11px] transition ${
                        active
                          ? "border-sky-500 bg-sky-50 ring-1 ring-sky-200"
                          : "border-slate-200 bg-slate-50 hover:border-sky-300 hover:bg-sky-50/50"
                      }`}
                    >
                      <div className="font-semibold text-slate-800">
                        {opt.label}
                      </div>
                      <div className="font-bengali text-[10px] text-slate-500">
                        {opt.bn}
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>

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
                onChange={(e) => {
                  setText(e.target.value);
                  setIsCustomText(true);
                }}
                placeholder="Select a location & template above, or type freely in বাংলা, Banglish, or English..."
                className="font-bengali w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs text-slate-900 placeholder:text-slate-400 focus:border-sky-500 focus:outline-none focus:ring-1 focus:ring-sky-500"
              />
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
                {submitting ? "Saving to DB..." : "Submit Water Complaint"}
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
                Saved to SQLite DB —{" "}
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
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="flex items-center gap-1.5 text-xs font-bold text-slate-900">
                <UserCheck className="h-4 w-4 text-sky-600" />
                Submitted Water Complaints &amp; Control-Room Status
              </h3>
              <p className="text-[11px] text-slate-500">
                Persisted in SQLite `citizen_reports` · synced live with Dhaka
                WASA Control Room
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
              No citizen portal complaints submitted yet. Pick your location and
              problem on the left to submit one directly to the Controller Panel.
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
                    <span className="inline-flex flex-wrap items-center gap-1">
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
                      {r.lat != null && r.lon != null && (
                        <span className="font-mono text-[9.5px] text-slate-400">
                          ({r.lat.toFixed(4)}, {r.lon.toFixed(4)})
                        </span>
                      )}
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
