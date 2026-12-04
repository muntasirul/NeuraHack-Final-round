import React, { useEffect, useRef, useState } from "react";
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

type BasemapStyle = "streets" | "light" | "satellite";

function buildTileLayer(style: BasemapStyle, maptilerKey: string): L.TileLayer {
  if (maptilerKey) {
    const mapId =
      style === "satellite"
        ? "hybrid"
        : style === "light"
        ? "dataviz-light"
        : "streets-v2";
    const ext = style === "satellite" ? "jpg" : "png";
    return L.tileLayer(
      `https://api.maptiler.com/maps/${mapId}/{z}/{x}/{y}@2x.${ext}?key=${encodeURIComponent(
        maptilerKey
      )}`,
      {
        maxZoom: 19,
        tileSize: 512,
        zoomOffset: -1,
      }
    );
  }

  // Verified zero-key Dhaka basemaps (no CartoDB API key watermark).
  if (style === "satellite") {
    return L.tileLayer(
      "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
      { maxZoom: 19 }
    );
  }
  if (style === "light") {
    return L.tileLayer(
      "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
      { maxZoom: 16 }
    );
  }
  return L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
  });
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
  const tileLayerRef = useRef<L.TileLayer | null>(null);
  const layerGroupRef = useRef<L.LayerGroup | null>(null);
  const fittedRef = useRef(false);

  const [basemap, setBasemap] = useState<BasemapStyle>("streets");
  const envKey = (import.meta as any).env?.VITE_MAPTILER_KEY ?? "";
  const maptilerKey: string =
    (geoDmas?.map_config?.maptiler_api_key || envKey || "").trim();

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = L.map(containerRef.current, {
      center: [23.78, 90.39],
      zoom: 12,
      zoomControl: true,
      attributionControl: false,
    });

    tileLayerRef.current = buildTileLayer(basemap, maptilerKey).addTo(map);
    layerGroupRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
      tileLayerRef.current = null;
      layerGroupRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (tileLayerRef.current) {
      map.removeLayer(tileLayerRef.current);
    }
    tileLayerRef.current = buildTileLayer(basemap, maptilerKey).addTo(map);
    tileLayerRef.current.bringToBack();
  }, [basemap, maptilerKey]);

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

    const intentStyle = (
      intents: string[]
    ): { stroke: string; fill: string; code: string; label: string } => {
      if (intents.includes("leak_burst")) {
        return { stroke: "#9f1239", fill: "#e11d48", code: "L", label: "Pipe Leak / Burst" };
      }
      if (intents.includes("no_water")) {
        return { stroke: "#92400e", fill: "#f59e0b", code: "N", label: "No Water" };
      }
      if (intents.includes("low_pressure")) {
        return { stroke: "#075985", fill: "#0284c7", code: "P", label: "Low Pressure" };
      }
      if (intents.includes("waterlogging")) {
        return { stroke: "#3730a3", fill: "#4f46e5", code: "W", label: "Waterlogging" };
      }
      return { stroke: "#a16207", fill: "#eab308", code: "R", label: "General Report" };
    };

    for (const cl of clusters) {
      if (cl.lat == null || cl.lon == null) continue;
      const st = intentStyle(cl.intents ?? []);
      // Draw soft halo circle + crisp elevated issue pin so issues stand out above DMA labels.
      L.circleMarker([cl.lat, cl.lon], {
        radius: Math.min(20, 10 + cl.raw_count * 1.5),
        color: st.stroke,
        weight: 1.5,
        fillColor: st.fill,
        fillOpacity: 0.25,
      }).addTo(group);

      const issueIcon = L.divIcon({
        className: "issue-cluster-pin",
        html: `<div style="background:${st.fill};color:#ffffff;width:22px;height:22px;border-radius:9999px;display:flex;align-items:center;justify-content:center;font-weight:800;font-size:10px;font-family:monospace;border:2px solid #ffffff;box-shadow:0 2px 8px rgba(15,23,42,0.38)">${st.code}</div>`,
        iconSize: [22, 22],
        iconAnchor: [11, 11],
      });

      const marker = L.marker([cl.lat, cl.lon], {
        icon: issueIcon,
        zIndexOffset: 500,
      });
      marker.bindTooltip(
        `<div style="font-size:11px;line-height:1.35;color:#0f172a">
          <strong>${st.label}</strong> · <code>${cl.dma_id ?? "Review"}</code><br/>
          ${cl.landmark ? `<span>${cl.landmark}</span> · ` : ""}${cl.raw_count} report(s)
        </div>`,
        { direction: "top" }
      );
      marker.bindPopup(
        `<div style="font-size:12px;max-width:250px">
          <strong>${st.label} (${cl.cluster_id})</strong> · ${cl.raw_count} raw → 1 cluster<br/>
          DMA: <code>${cl.dma_id ?? "Needs Review"}</code>${
            cl.landmark ? ` · ${cl.landmark}` : ""
          }<br/>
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
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-bold text-slate-900">
            Interactive Dhaka DMA Geo Map
          </span>
          <div className="inline-flex rounded-md border border-slate-200 bg-white p-0.5 text-[11px]">
            {(["streets", "light", "satellite"] as BasemapStyle[]).map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => setBasemap(s)}
                className={`rounded px-2 py-0.5 font-medium capitalize transition ${
                  basemap === s
                    ? "bg-sky-600 text-white"
                    : "text-slate-600 hover:bg-slate-100"
                }`}
              >
                {s}
              </button>
            ))}
          </div>
          <span className="rounded bg-slate-200/70 px-1.5 py-0.5 font-mono text-[10px] text-slate-600">
            {maptilerKey ? "MapTiler" : "OSM / Esri"}
          </span>
        </div>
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
            <span className="h-2.5 w-2.5 rounded-full border border-rose-700 bg-rose-400" /> Leak
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-full border border-amber-700 bg-amber-400" /> No Water
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-full border border-sky-700 bg-sky-400" /> Low Pressure
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-full border border-indigo-700 bg-indigo-400" /> Waterlogging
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
