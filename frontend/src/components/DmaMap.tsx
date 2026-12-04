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
    return { fill: "#94a3b8", stroke: "#d97706" };
  }
  if (props.pattern === "billing_artifact") {
    return { fill: "#6366f1", stroke: "#4338ca" };
  }
  if (props.pattern === "report_driven_unverified") {
    return { fill: "#facc15", stroke: "#ca8a04" };
  }
  const score = Number(props.priority_score ?? 0);
  if (score >= 55) return { fill: "#ef4444", stroke: "#b91c1c" };
  if (score >= 35) return { fill: "#f97316", stroke: "#c2410c" };
  if (score >= 18) return { fill: "#0284c7", stroke: "#0369a1" };
  return { fill: "#10b981", stroke: "#047857" };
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

    // Crisp light CartoDB Positron basemap with light hydro-grid fallback when offline.
    L.tileLayer(
      "https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png",
      {
        maxZoom: 18,
        subdomains: "abcd",
      }
    ).addTo(map);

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

    const features = geoDmas?.features ?? [];
    for (const feat of features) {
      if (!feat.geometry) continue;
      const p = feat.properties ?? {};
      const { fill, stroke } = getPolygonColor(p);
      const isSelected = p.dma_id === selectedDmaId;

      const geoLayer = L.geoJSON(feat, {
        style: {
          color: isSelected ? "#0284c7" : stroke,
          weight: isSelected ? 3.5 : p.degraded_mode ? 2.5 : 2,
          dashArray: p.is_synthetic_geometry ? "6 4" : undefined,
          fillColor: fill,
          fillOpacity: p.degraded_mode ? 0.28 : 0.35,
        },
      });

      geoLayer.bindTooltip(
        `<div style="font-size:12px;line-height:1.45;color:#0f172a">
          <strong>#${p.rank ?? "?"} ${p.dma_id}</strong> — ${p.name}<br/>
          Score: <b>${Number(p.priority_score ?? 0).toFixed(1)}</b> · Conf: <b>${Math.round(
            Number(p.confidence ?? 0) * 100
          )}%</b><br/>
          Pattern: <code>${p.pattern}</code><br/>
          Feed: <b>${p.feed_state}</b>${
            p.is_synthetic_geometry ? " · <em>synthetic geometry</em>" : ""
          }
        </div>`,
        { sticky: true }
      );

      geoLayer.on("click", () => onSelectDma(p.dma_id));
      geoLayer.addTo(group);

      const b = geoLayer.getBounds();
      if (b.isValid()) bounds.extend(b);

      if (p.centroid_lat && p.centroid_lon) {
        const icon = L.divIcon({
          className: "dma-rank-pin",
          html: `<div style="background:${
            isSelected ? "#0284c7" : "#ffffff"
          };color:${
            isSelected ? "#ffffff" : "#0f172a"
          };border:1.5px solid ${stroke};border-radius:9999px;padding:1px 7px;font-size:10px;font-weight:700;font-family:monospace;white-space:nowrap;box-shadow:0 2px 6px rgba(15,23,42,0.18)">#${
            p.rank ?? "-"
          } ${p.zone_code}</div>`,
          iconSize: [54, 20],
          iconAnchor: [27, 10],
        });
        L.marker([p.centroid_lat, p.centroid_lon], { icon })
          .on("click", () => onSelectDma(p.dma_id))
          .addTo(group);
      }
    }

    for (const s of criticalSites) {
      const color =
        s.site_type === "hospital"
          ? "#e11d48"
          : s.site_type === "clinic"
          ? "#f43f5e"
          : "#0284c7";
      const symbol =
        s.site_type === "hospital" ? "H" : s.site_type === "clinic" ? "+" : "S";

      const siteIcon = L.divIcon({
        className: "site-pin",
        html: `<div style="background:${color};color:#ffffff;width:20px;height:20px;border-radius:5px;display:flex;align-items:center;justify-content:center;font-weight:800;font-size:11px;border:2px solid #ffffff;box-shadow:0 2px 6px rgba(15,23,42,0.3)">${symbol}</div>`,
        iconSize: [20, 20],
        iconAnchor: [10, 10],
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

    for (const cl of clusters) {
      if (cl.lat == null || cl.lon == null) continue;
      const radius = Math.min(20, 8 + cl.raw_count * 1.5);
      const marker = L.circleMarker([cl.lat, cl.lon], {
        radius,
        color: "#ca8a04",
        weight: 2,
        fillColor: "#fde047",
        fillOpacity: 0.78,
      });
      marker.bindPopup(
        `<div style="font-size:12px;max-width:240px">
          <strong>Report Cluster ${cl.cluster_id}</strong> (${cl.raw_count} raw → 1 cluster)<br/>
          DMA: <code>${cl.dma_id ?? "Needs Review"}</code><br/>
          Intents: <code>${cl.intents.join(", ")}</code><br/>
          Geo conf: ${Math.round(cl.mean_geo_confidence * 100)}%<br/>
          <em style="color:#475569">"${cl.sample_text}"</em>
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
    <div className="relative flex h-[620px] flex-col overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-50/90 px-4 py-2.5 text-xs">
        <span className="font-bold text-slate-900">
          Interactive Dhaka DMA Geo Map
        </span>
        <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-600">
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-sm bg-red-500" /> High Risk
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-sm bg-yellow-400" /> Report Flood
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-sm border border-amber-600 bg-slate-400" /> Stale/Offline
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-sm bg-indigo-500" /> Billing
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="inline-block h-3.5 w-3.5 rounded bg-rose-600 text-center text-[9px] font-bold text-white">H</span> Critical Site
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-full border border-yellow-600 bg-yellow-300" /> Cluster
          </span>
        </div>
      </div>
      <div ref={containerRef} className="z-10 flex-1" />
      <div className="border-t border-slate-200 bg-slate-50 px-4 py-1.5 text-[11px] text-slate-500">
        Solid border = surveyed starter GeoJSON polygon (DMA-GUL-014, DMA-MDP-007) · Dashed border = synthetic centroid polygon · Click any DMA to inspect evidence on the right
      </div>
    </div>
  );
};
