import React, { useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import type { CriticalSite, ReportCluster } from "../types";

interface Props {
  geoDmas: any;
  criticalSites: CriticalSite[];
  clusters: ReportCluster[];
  selectedDmaId: string | null;
  onSelectDma: (dmaId: string) => void;
}

function getPolygonColor(props: any): { fill: string; stroke: string } {
  if (props.degraded_mode) {
    return { fill: "#64748b", stroke: "#f59e0b" }; // muted grey fill + amber border when stale/offline
  }
  if (props.pattern === "billing_artifact") {
    return { fill: "#6366f1", stroke: "#a5b4fc" };
  }
  if (props.pattern === "report_driven_unverified") {
    return { fill: "#eab308", stroke: "#fde047" };
  }
  const score = Number(props.priority_score ?? 0);
  if (score >= 55) return { fill: "#ef4444", stroke: "#fca5a5" };
  if (score >= 35) return { fill: "#f97316", stroke: "#fdba74" };
  if (score >= 18) return { fill: "#06b6d4", stroke: "#67e8f9" };
  return { fill: "#10b981", stroke: "#6ee7b7" };
}

export const DmaMap: React.FC<Props> = ({
  geoDmas,
  criticalSites,
  clusters,
  selectedDmaId,
  onSelectDma,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerGroupRef = useRef<L.LayerGroup | null>(null);
  const fittedRef = useRef(false);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = L.map(containerRef.current, {
      center: [23.78, 90.39],
      zoom: 12,
      zoomControl: true,
      attributionControl: false,
    });

    // Dark CartoDB basemap with graceful fallback to dark canvas when offline.
    L.tileLayer("https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png", {
      maxZoom: 18,
      subdomains: "abcd",
    }).addTo(map);

    layerGroupRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
      layerGroupRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    const group = layerGroupRef.current;
    if (!map || !group) return;
    group.clearLayers();

    const bounds = L.latLngBounds([]);

    // 1. DMA Polygons
    const features = geoDmas?.features ?? [];
    for (const feat of features) {
      if (!feat.geometry) continue;
      const p = feat.properties ?? {};
      const { fill, stroke } = getPolygonColor(p);
      const isSelected = p.dma_id === selectedDmaId;

      const geoLayer = L.geoJSON(feat, {
        style: {
          color: isSelected ? "#38bdf8" : stroke,
          weight: isSelected ? 3.5 : p.degraded_mode ? 2.5 : 2,
          dashArray: p.is_synthetic_geometry ? "6 4" : undefined,
          fillColor: fill,
          fillOpacity: p.degraded_mode ? 0.35 : 0.48,
        },
      });

      geoLayer.bindTooltip(
        `<div style="font-size:12px;line-height:1.4">
          <strong>#${p.rank ?? "?"} ${p.dma_id}</strong> — ${p.name}<br/>
          Score: <b>${Number(p.priority_score ?? 0).toFixed(1)}</b> · Conf: <b>${Math.round(Number(p.confidence ?? 0) * 100)}%</b><br/>
          Pattern: <code>${p.pattern}</code><br/>
          Feed: <b>${p.feed_state}</b>${p.is_synthetic_geometry ? " · <em>synthetic polygon</em>" : ""}
        </div>`,
        { sticky: true }
      );

      geoLayer.on("click", () => onSelectDma(p.dma_id));
      geoLayer.addTo(group);

      const b = geoLayer.getBounds();
      if (b.isValid()) bounds.extend(b);

      // Rank badge at centroid
      if (p.centroid_lat && p.centroid_lon) {
        const icon = L.divIcon({
          className: "dma-rank-pin",
          html: `<div style="background:${isSelected ? "#0284c7" : "#0f172a"};color:#f8fafc;border:1.5px solid ${stroke};border-radius:9999px;padding:1px 6px;font-size:10px;font-weight:700;font-family:monospace;white-space:nowrap;box-shadow:0 2px 6px rgba(0,0,0,0.6)">#${p.rank ?? "-"} ${p.zone_code}</div>`,
          iconSize: [50, 20],
          iconAnchor: [25, 10],
        });
        L.marker([p.centroid_lat, p.centroid_lon], { icon })
          .on("click", () => onSelectDma(p.dma_id))
          .addTo(group);
      }
    }

    // 2. Critical Sites (hospitals, clinics, schools)
    for (const s of criticalSites) {
      const color =
        s.site_type === "hospital"
          ? "#f43f5e"
          : s.site_type === "clinic"
          ? "#fb7185"
          : "#38bdf8";
      const symbol =
        s.site_type === "hospital" ? "H" : s.site_type === "clinic" ? "+" : "S";

      const siteIcon = L.divIcon({
        className: "site-pin",
        html: `<div style="background:${color};color:#0f172a;width:18px;height:18px;border-radius:4px;display:flex;align-items:center;justify-content:center;font-weight:800;font-size:11px;border:1.5px solid #fff;box-shadow:0 2px 6px rgba(0,0,0,0.65)">${symbol}</div>`,
        iconSize: [18, 18],
        iconAnchor: [9, 9],
      });
      L.marker([s.lat, s.lon], { icon: siteIcon })
        .bindPopup(
          `<div style="font-size:12px">
            <strong>${s.name}</strong><br/>
            Type: <span style="text-transform:capitalize">${s.site_type}</span><br/>
            DMA: <code>${s.dma_id}</code>
          </div>`
        )
        .addTo(group);
      bounds.extend([s.lat, s.lon]);
    }

    // 3. Clustered Citizen Report Markers
    for (const cl of clusters) {
      if (cl.lat == null || cl.lon == null) continue;
      const radius = Math.min(20, 8 + cl.raw_count * 1.5);
      const marker = L.circleMarker([cl.lat, cl.lon], {
        radius,
        color: "#fde047",
        weight: 2,
        fillColor: "#facc15",
        fillOpacity: 0.72,
      });
      marker.bindPopup(
        `<div style="font-size:12px;max-width:240px">
          <strong>Report Cluster ${cl.cluster_id}</strong> (${cl.raw_count} raw → 1 cluster)<br/>
          DMA: <code>${cl.dma_id ?? "Needs Review"}</code><br/>
          Intents: <code>${cl.intents.join(", ")}</code><br/>
          Geo conf: ${Math.round(cl.mean_geo_confidence * 100)}%<br/>
          <em style="color:#cbd5e1">"${cl.sample_text}"</em>
        </div>`
      );
      if (cl.dma_id) {
        marker.on("click", () => onSelectDma(cl.dma_id!));
      }
      marker.addTo(group);
      bounds.extend([cl.lat, cl.lon]);
    }

    if (!fittedRef.current && bounds.isValid()) {
      map.fitBounds(bounds.pad(0.12));
      fittedRef.current = true;
    }
  }, [geoDmas, criticalSites, clusters, selectedDmaId, onSelectDma]);

  return (
    <div className="relative flex h-[590px] flex-col overflow-hidden rounded-xl border border-slate-800 bg-[#111827]">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 bg-slate-900/90 px-3.5 py-2.5 text-xs">
        <span className="font-semibold text-slate-200">
          Interactive DMA Geo Map
        </span>
        <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-400">
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-sm bg-red-500" /> High Risk
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-sm bg-yellow-400" /> Reports / Unverified
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-sm border border-amber-400 bg-slate-500" /> Stale/Offline
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-sm bg-indigo-500" /> Billing Artifact
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="inline-block h-3 w-3 rounded bg-rose-500 text-center text-[9px] font-bold text-slate-950">H</span> Hospital/Clinic/School
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-full bg-yellow-300 ring-1 ring-yellow-500" /> Report Cluster
          </span>
        </div>
      </div>
      <div ref={containerRef} className="z-10 flex-1" />
      <div className="border-t border-slate-800 bg-slate-950/80 px-3 py-1 text-[10px] text-slate-400">
        Solid border = surveyed starter GeoJSON polygon (DMA-GUL-014, DMA-MDP-007) · Dashed border = synthetic centroid geometry · Click any DMA to inspect evidence &amp; Bangla alert
      </div>
    </div>
  );
};
