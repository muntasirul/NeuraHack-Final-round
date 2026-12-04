from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import tempfile
from typing import Any

from fastapi import APIRouter, File, Form, Header, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import PlainTextResponse

from app.api.models import (
    CaseAssignRequest,
    CaseCloseRequest,
    CaseCreateRequest,
    CaseTransitionRequest,
    ChaosDbRequest,
    ChaosModelServiceRequest,
    ChaosRoleRequest,
    CitizenReportCreateRequest,
    MetricsIngestRequest,
    NlpPreviewRequest,
)
from app.cases.service import (
    CaseError,
    append_audit,
    assign_case,
    create_case,
    export_audit_csv,
    get_audit_log,
    get_case,
    list_cases,
    transition_case,
)
from app.config import MAPTILER_API_KEY, MODEL_VERSION, POLICY_VERSION, ROOT_DIR
from app.db import bump_state_version, get_as_of
from app.history.backfill import diurnal_profile
from app.ingest import quarantine
from app.ingest.loaders import _insert_clean_row, ingest_metrics_file, load_csv
from app.ingest.validators import validate_row
from app.intelligence.base import parse_utc
from app.intelligence.citizen_nlp import (
    analyze_reports,
    detect_language,
    preview_report_nlp,
)
from app.intelligence.series import daily_series
from app.observability.logging import get_recent_logs
from app.observability.metrics import (
    get_summary,
    record_ingest_rejection,
    render_prometheus,
)
from app.observability.redact import redact_text
from app.runtime import AppRuntime, DatabaseUnavailableError

router = APIRouter(prefix="/api/v1")


def _rt(request: Request) -> AppRuntime:
    return request.app.state.runtime


def _actor(x_operator: str | None) -> str:
    return (x_operator or "coordinator").strip() or "coordinator"


# --- Priorities ---


@router.get("/priorities")
def api_get_priorities(request: Request) -> Any:
    rt = _rt(request)
    try:
        fast_bytes = rt.get_priorities_bytes()
        if fast_bytes is not None:
            return Response(content=fast_bytes, media_type="application/json")
        return rt.get_priorities()
    except DatabaseUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/priorities/{dma_id}")
def api_get_priority_detail(request: Request, dma_id: str) -> dict[str, Any]:
    rt = _rt(request)
    try:
        ranked = rt.get_priorities()
    except DatabaseUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    item = next((it for it in ranked["items"] if it["dma_id"] == dma_id), None)
    if item is None:
        raise HTTPException(status_code=404, detail=f"DMA not found: {dma_id}")

    if ranked.get("degraded_read_only"):
        return {
            "policy_version": ranked["policy_version"],
            "model_version": ranked["model_version"],
            "as_of": ranked["as_of"],
            "degraded_read_only": True,
            "item": item,
            "series": [],
            "diurnal_profile": [],
            "staleness_marker": {
                "feed_state": item["roles"].get("hydraulic", {}).get("features", {}).get("feed_state"),
                "lag_minutes": item["roles"].get("hydraulic", {}).get("features", {}).get("lag_minutes"),
                "last_live_at": item["roles"].get("hydraulic", {}).get("features", {}).get("last_live_at"),
                "overlay_ts": item.get("overlay_ts"),
                "overlay_flags": item.get("overlay_flags", []),
            },
            "cases": [],
        }

    with rt.lock:
        as_of = get_as_of(rt.conn)
        bundle = daily_series(rt.conn, dma_id, as_of)
        series_points = [p.to_dict() for p in bundle.daily[-35:]]
        if bundle.current is not None and bundle.current.is_point_in_time:
            series_points.append(bundle.current.to_dict())

        diurnal: list[float] = []
        if bundle.current is not None and bundle.current.inflow_kl is not None:
            diurnal = diurnal_profile(
                bundle.current.inflow_kl, bundle.current.night_flow_kl_h
            )

        dma_cases = list_cases(rt.conn, dma_id=dma_id)

    h_feat = item["roles"].get("hydraulic", {}).get("features", {})
    return {
        "policy_version": ranked["policy_version"],
        "model_version": ranked["model_version"],
        "as_of": ranked["as_of"],
        "degraded_read_only": False,
        "item": item,
        "series": series_points,
        "baseline_night_flow_kl_h": item["roles"]
        .get("temporal", {})
        .get("features", {})
        .get("baseline_night_flow_kl_h"),
        "diurnal_profile": diurnal,
        "staleness_marker": {
            "feed_state": h_feat.get("feed_state", "no_sensor"),
            "lag_minutes": h_feat.get("lag_minutes"),
            "last_live_at": h_feat.get("last_live_at"),
            "observation_ts": item.get("observation_ts"),
            "overlay_ts": item.get("overlay_ts"),
            "overlay_flags": item.get("overlay_flags", []),
        },
        "cases": dma_cases,
    }


# --- Geo, Critical Sites, Crews, Report Clusters ---


@router.get("/geo/dmas")
def api_get_geo_dmas(request: Request) -> dict[str, Any]:
    rt = _rt(request)
    ranked = rt.get_priorities()
    by_dma = {it["dma_id"]: it for it in ranked["items"]}

    if ranked.get("degraded_read_only"):
        return {
            "type": "FeatureCollection",
            "degraded_read_only": True,
            "features": [],
        }

    with rt.lock:
        rows = rt.conn.execute(
            """
            SELECT m.dma_id, m.name, m.zone_code, m.centroid_lat, m.centroid_lon,
                   m.population_est, m.pipe_km_est, b.geometry, b.is_synthetic
            FROM dma_master m
            LEFT JOIN dma_boundaries b ON m.dma_id = b.dma_id
            ORDER BY m.dma_id
            """
        ).fetchall()

    features: list[dict[str, Any]] = []
    for r in rows:
        dma_id = str(r["dma_id"])
        it = by_dma.get(dma_id, {})
        h_feat = (it.get("roles") or {}).get("hydraulic", {}).get("features", {})
        features.append(
            {
                "type": "Feature",
                "geometry": json.loads(str(r["geometry"])) if r["geometry"] else None,
                "properties": {
                    "dma_id": dma_id,
                    "name": str(r["name"]),
                    "zone_code": str(r["zone_code"]),
                    "centroid_lat": float(r["centroid_lat"]),
                    "centroid_lon": float(r["centroid_lon"]),
                    "population_est": r["population_est"],
                    "pipe_km_est": r["pipe_km_est"],
                    "is_synthetic_geometry": bool(r["is_synthetic"]),
                    "rank": it.get("rank"),
                    "priority_score": it.get("priority_score", 0.0),
                    "confidence": it.get("confidence", 0.0),
                    "pattern": it.get("pattern", "normal_monitoring"),
                    "degraded_mode": it.get("degraded_mode", False),
                    "review_required": it.get("review_required", False),
                    "feed_state": h_feat.get("feed_state", "no_sensor"),
                    "safe_next_step": it.get("safe_next_step"),
                },
            }
        )

    return {
        "type": "FeatureCollection",
        "as_of": ranked["as_of"],
        "degraded_read_only": False,
        "map_config": {
            "provider": "maptiler" if MAPTILER_API_KEY else "osm_esri",
            "maptiler_api_key": MAPTILER_API_KEY or None,
        },
        "features": features,
    }


@router.get("/critical-sites")
def api_get_critical_sites(request: Request) -> dict[str, Any]:
    rt = _rt(request)
    if rt.db_fail:
        return {"degraded_read_only": True, "sites": []}
    with rt.lock:
        rows = rt.conn.execute(
            "SELECT * FROM critical_sites ORDER BY site_id"
        ).fetchall()
    return {"degraded_read_only": False, "sites": [dict(r) for r in rows]}


@router.get("/landmarks")
def api_get_landmarks(request: Request) -> dict[str, Any]:
    rt = _rt(request)
    if rt.db_fail:
        return {"degraded_read_only": True, "landmarks": []}
    with rt.lock:
        rows = rt.conn.execute(
            """
            SELECT l.landmark_id, l.landmark, l.aliases, l.dma_id, l.lat, l.lon,
                   m.name AS dma_name, m.zone_code
            FROM landmark_gazetteer l
            JOIN dma_master m ON m.dma_id = l.dma_id
            ORDER BY l.landmark_id
            """
        ).fetchall()
    landmarks = [
        {
            "landmark_id": str(r["landmark_id"]),
            "landmark": str(r["landmark"]),
            "aliases": json.loads(str(r["aliases"])),
            "dma_id": str(r["dma_id"]),
            "dma_name": str(r["dma_name"]),
            "zone_code": str(r["zone_code"]),
            "lat": float(r["lat"]),
            "lon": float(r["lon"]),
        }
        for r in rows
    ]
    return {"degraded_read_only": False, "landmarks": landmarks}


@router.get("/crews")
def api_get_crews(request: Request) -> dict[str, Any]:
    rt = _rt(request)
    if rt.db_fail:
        snap = rt.get_priorities()
        snap_crews = [
            {
                "crew_id": c.get("crew_id", "UNKNOWN"),
                "crew_name": c.get("crew_name", c.get("crew_id", "Crew")),
                "crew_type": c.get("crew_type", "field"),
                "status": c.get("status", "available"),
                "available_now": bool(c.get("available_now", True)),
                "remaining_capacity": int(c.get("remaining_capacity", 0)),
                "max_jobs_per_shift": int(
                    c.get("max_jobs_per_shift", c.get("remaining_capacity", 2))
                ),
            }
            for c in snap.get("available_crews", [])
        ]
        return {
            "as_of": snap.get("as_of"),
            "degraded_read_only": True,
            "crews": snap_crews,
        }

    with rt.lock:
        as_of = get_as_of(rt.conn)
        as_of_dt = parse_utc(as_of)
        rows = rt.conn.execute("SELECT * FROM crews ORDER BY crew_id").fetchall()
        active_counts = {
            str(r["owner_crew_id"]): int(r["cnt"])
            for r in rt.conn.execute(
                """
                SELECT owner_crew_id, COUNT(*) AS cnt
                FROM cases
                WHERE owner_crew_id IS NOT NULL AND status != 'closed'
                GROUP BY owner_crew_id
                """
            ).fetchall()
        }

    crews: list[dict[str, Any]] = []
    for r in rows:
        cid = str(r["crew_id"])
        in_shift = (
            parse_utc(str(r["shift_start"]))
            <= as_of_dt
            <= parse_utc(str(r["shift_end"]))
        )
        assigned = active_counts.get(cid, 0)
        max_jobs = int(r["max_jobs_per_shift"])
        is_avail_now = str(r["status"]) == "available" and in_shift
        crews.append(
            {
                **dict(r),
                "in_shift": in_shift,
                "available_now": is_avail_now and assigned < max_jobs,
                "active_cases": assigned,
                "remaining_capacity": max(0, max_jobs - assigned) if is_avail_now else 0,
            }
        )

    return {"as_of": as_of, "degraded_read_only": False, "crews": crews}


@router.get("/reports/clusters")
def api_get_report_clusters(request: Request) -> dict[str, Any]:
    rt = _rt(request)
    if rt.db_fail:
        return {"degraded_read_only": True, "reports": [], "clusters": []}
    with rt.lock:
        as_of = get_as_of(rt.conn)
        analysis = analyze_reports(rt.conn, as_of, lookback_hours=72.0)
    analysis["degraded_read_only"] = False
    return analysis


@router.post("/reports", status_code=201)
def api_submit_citizen_report(
    request: Request,
    body: CitizenReportCreateRequest,
    x_operator: str | None = Header(default=None, alias="X-Operator"),
) -> dict[str, Any]:
    rt = _rt(request)
    actor = _actor(x_operator)
    ingested_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    with rt.lock:
        try:
            rt.require_db_writable()
        except DatabaseUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

        known_dmas = {
            str(r["dma_id"])
            for r in rt.conn.execute("SELECT dma_id FROM dma_master").fetchall()
        }
        as_of = get_as_of(rt.conn)

        # Generate sequential RPT-USR-XXXX identifier.
        existing = rt.conn.execute(
            "SELECT report_id FROM citizen_reports WHERE report_id LIKE 'RPT-USR-%'"
        ).fetchall()
        max_num = 0
        for row in existing:
            tail = str(row["report_id"]).removeprefix("RPT-USR-")
            if tail.isdigit():
                max_num = max(max_num, int(tail))
        report_id = f"RPT-USR-{max_num + 1:04d}"

        safe_text = redact_text(body.text.strip())
        safe_landmark = (
            redact_text(body.landmark.strip())
            if body.landmark and body.landmark.strip()
            else None
        )
        dma_hint = (
            body.dma_id_hint.strip()
            if body.dma_id_hint and body.dma_id_hint.strip()
            else None
        )

        det_lang = detect_language(safe_text)
        schema_lang = body.language or (
            "bn" if det_lang == "bn" else ("mixed" if det_lang == "banglish" else "en")
        )

        # Resolve fallback lat/lon from selected DMA centroid when user picks a DMA without dropping a map pin.
        lat_val = body.lat
        lon_val = body.lon
        if (lat_val is None or lon_val is None) and dma_hint and dma_hint in known_dmas:
            dma_row = rt.conn.execute(
                "SELECT centroid_lat, centroid_lon FROM dma_master WHERE dma_id = ?",
                (dma_hint,),
            ).fetchone()
            if dma_row:
                lat_val = float(dma_row["centroid_lat"])
                lon_val = float(dma_row["centroid_lon"])

        raw_row = {
            "report_id": report_id,
            "ts": as_of,
            "channel": body.channel,
            "text": safe_text,
            "language": schema_lang,
            "landmark": safe_landmark,
            "dma_id_hint": dma_hint,
            "lat": lat_val,
            "lon": lon_val,
            "duplicate_of": None,
        }
        clean, reasons, _warnings = validate_row(
            "citizen_reports", raw_row, known_dmas=known_dmas
        )
        if reasons or clean is None:
            record_ingest_rejection("citizen_reports", 1)
            quarantine.record(
                rt.conn,
                source_file="api:user_portal",
                row_number=1,
                entity="citizen_reports",
                reasons=reasons,
                raw=raw_row,
                ingested_at=ingested_at,
            )
            rt.conn.commit()
            raise HTTPException(
                status_code=422,
                detail=f"Invalid citizen report: {', '.join(reasons)}",
            )

        _insert_clean_row(
            rt.conn,
            "citizen_reports",
            clean,
            source="user_portal",
            ingested_at=ingested_at,
        )

        nlp = preview_report_nlp(
            rt.conn,
            text=safe_text,
            landmark=safe_landmark,
            dma_id_hint=dma_hint,
            lat=lat_val,
            lon=lon_val,
        )

        append_audit(
            rt.conn,
            actor=actor,
            entity_type="citizen_report",
            entity_id=report_id,
            action="submit_report",
            before=None,
            after={
                **clean,
                "source": "user_portal",
                "resolved_dma_id": nlp["location"].get("resolved_dma_id"),
                "intents": nlp["intents"],
            },
            note=f"Citizen complaint submitted via {clean['channel']}",
            sim_ts=as_of,
        )
        rt.conn.commit()
        bump_state_version(rt.conn)
        rt.invalidate_cache()

    ranked = rt.get_priorities()
    resolved_dma = nlp["location"].get("resolved_dma_id")
    dma_item = (
        next((it for it in ranked["items"] if it["dma_id"] == resolved_dma), None)
        if resolved_dma
        else None
    )

    return {
        "report_id": report_id,
        "submitted_by": actor,
        "ts": as_of,
        "ingested_at": ingested_at,
        "channel": clean["channel"],
        "text": clean["text"],
        "landmark": clean.get("landmark"),
        "dma_id_hint": clean.get("dma_id_hint"),
        "source": "user_portal",
        "nlp": nlp,
        "dma_summary": (
            {
                "dma_id": dma_item["dma_id"],
                "dma_name": dma_item["dma_name"],
                "rank": dma_item["rank"],
                "priority_score": dma_item["priority_score"],
                "confidence": dma_item["confidence"],
                "pattern": dma_item["pattern"],
                "safe_next_step": dma_item["safe_next_step"],
                "bangla_alert": dma_item["explanation"]["bangla_alert"],
            }
            if dma_item
            else None
        ),
    }


@router.get("/reports/recent")
def api_get_recent_reports(
    request: Request,
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    rt = _rt(request)
    if rt.db_fail:
        return {"degraded_read_only": True, "as_of": None, "reports": []}

    ranked = rt.get_priorities()
    by_dma = {it["dma_id"]: it for it in ranked["items"]}

    with rt.lock:
        as_of = get_as_of(rt.conn)
        analysis = analyze_reports(rt.conn, as_of, lookback_hours=720.0)
        analyzed_by_id = {r["report_id"]: r for r in analysis["reports"]}

        rows = rt.conn.execute(
            """
            SELECT * FROM citizen_reports
            ORDER BY CASE WHEN source = 'user_portal' THEN 0 ELSE 1 END,
                     ingested_at DESC,
                     ts DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

        audit_actors = {
            str(r["entity_id"]): str(r["actor"])
            for r in rt.conn.execute(
                """
                SELECT entity_id, actor FROM audit_log
                WHERE entity_type = 'citizen_report' AND action = 'submit_report'
                """
            ).fetchall()
        }
        cases_by_dma: dict[str, dict[str, Any]] = {}
        for c in list_cases(rt.conn):
            # Keep most recent case per DMA (list_cases is ordered newest first).
            cases_by_dma.setdefault(str(c["dma_id"]), c)

    items: list[dict[str, Any]] = []
    for r in rows:
        rid = str(r["report_id"])
        an = analyzed_by_id.get(rid, {})
        resolved_dma = an.get("resolved_dma_id") or r["dma_id_hint"]
        dma_it = by_dma.get(resolved_dma) if resolved_dma else None
        linked_case = cases_by_dma.get(resolved_dma) if resolved_dma else None
        items.append(
            {
                "report_id": rid,
                "ts": str(r["ts"]),
                "ingested_at": str(r["ingested_at"]),
                "channel": str(r["channel"]),
                "text": str(r["text"]),
                "landmark": r["landmark"],
                "lat": float(r["lat"]) if r["lat"] is not None else None,
                "lon": float(r["lon"]) if r["lon"] is not None else None,
                "source": str(r["source"]),
                "submitted_by": audit_actors.get(rid),
                "detected_language": an.get("detected_language") or str(r["language_tag"]),
                "intents": an.get("intents") or ["general"],
                "resolved_dma_id": resolved_dma,
                "dma_name": dma_it["dma_name"] if dma_it else None,
                "geo_confidence": an.get("geo_confidence"),
                "needs_review": bool(an.get("needs_review", False)),
                "dma_rank": dma_it["rank"] if dma_it else None,
                "dma_pattern": dma_it["pattern"] if dma_it else None,
                "bangla_alert": (
                    dma_it["explanation"]["bangla_alert"] if dma_it else None
                ),
                "linked_case": (
                    {
                        "case_id": linked_case["case_id"],
                        "status": linked_case["status"],
                        "owner_crew_id": linked_case.get("owner_crew_id"),
                        "updated_at": linked_case.get("updated_at"),
                    }
                    if linked_case
                    else None
                ),
            }
        )

    return {
        "degraded_read_only": False,
        "as_of": as_of,
        "reports": items,
    }


# --- Ingest & Quarantine ---


@router.post("/ingest/metrics")
def api_ingest_metrics(
    request: Request, body: MetricsIngestRequest
) -> dict[str, Any]:
    rt = _rt(request)
    with rt.lock:
        try:
            rt.require_db_writable()
        except DatabaseUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

        known = {
            str(r["dma_id"])
            for r in rt.conn.execute("SELECT dma_id FROM dma_master").fetchall()
        }
        accepted = 0
        rejected = 0
        reasons_by_row: dict[int, list[str]] = {}
        ingested_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        source = (body.source or "api").strip() or "api"

        for idx, raw in enumerate(body.rows, start=1):
            clean, reasons, _ = validate_row("dma_metrics", raw, known_dmas=known)
            if clean is None:
                rejected += 1
                reasons_by_row[idx] = reasons
                quarantine.record(
                    rt.conn,
                    source_file=f"api:{source}",
                    row_number=idx,
                    entity="dma_metrics",
                    reasons=reasons,
                    raw=dict(raw),
                    ingested_at=ingested_at,
                )
                continue
            try:
                _insert_clean_row(
                    rt.conn,
                    entity="dma_metrics",
                    clean=clean,
                    source=source,
                    ingested_at=ingested_at,
                    is_synthetic=0,
                )
                accepted += 1
            except sqlite3.IntegrityError:
                if source == "loadtest":
                    # Load-test synthetic rows use upsert semantics so repeated calls stay clean.
                    rt.conn.execute(
                        """
                        UPDATE dma_metrics
                        SET metered_consumption_kl = ?, night_flow_kl_h = ?, inflow_kl = ?,
                            data_quality_flags = ?, ingested_at = ?
                        WHERE dma_id = ? AND ts = ? AND source = 'loadtest'
                        """,
                        (
                            clean["metered_consumption_kl"],
                            clean["night_flow_kl_h"],
                            clean.get("inflow_kl"),
                            json.dumps(clean["data_quality_flags"]),
                            ingested_at,
                            clean["dma_id"],
                            clean["ts"],
                        ),
                    )
                    accepted += 1
                else:
                    dup_reason = [f"duplicate_key:{clean['dma_id']}:{clean['ts']}"]
                    rejected += 1
                    reasons_by_row[idx] = dup_reason
                    quarantine.record(
                        rt.conn,
                        source_file=f"api:{source}",
                        row_number=idx,
                        entity="dma_metrics",
                        reasons=dup_reason,
                        raw=dict(raw),
                        ingested_at=ingested_at,
                    )

        rt.conn.commit()
        if rejected > 0:
            record_ingest_rejection("dma_metrics", rejected)
        if accepted > 0 and source != "loadtest":
            bump_state_version(rt.conn)
            rt.invalidate_cache()

        return {
            "accepted": accepted,
            "rejected": rejected,
            "source": source,
            "reasons_by_row": reasons_by_row,
        }


@router.post("/ingest/file")
async def api_ingest_file(
    request: Request,
    file: UploadFile = File(...),
    entity: str = Form("dma_metrics"),
    source: str = Form("api"),
) -> dict[str, Any]:
    rt = _rt(request)
    content = await file.read()

    with rt.lock:
        try:
            rt.require_db_writable()
        except DatabaseUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

        with tempfile.NamedTemporaryFile(
            mode="wb", suffix=".csv", delete=False
        ) as tmp:
            tmp.write(content)
            tmp_path = Path(tmp.name)

        try:
            if entity == "dma_metrics":
                res = ingest_metrics_file(rt.conn, tmp_path, source=source)
            else:
                known = {
                    str(r["dma_id"])
                    for r in rt.conn.execute("SELECT dma_id FROM dma_master").fetchall()
                }
                res = load_csv(
                    rt.conn, tmp_path, entity=entity, source=source, known_dmas=known
                )
        finally:
            if tmp_path.exists():
                tmp_path.unlink()

        if res["rejected"] > 0:
            record_ingest_rejection(entity, int(res["rejected"]))
        if res["accepted"] > 0 and source != "loadtest":
            bump_state_version(rt.conn)
            rt.invalidate_cache()

        return {
            "filename": file.filename,
            "entity": entity,
            "source": source,
            **res,
        }


@router.get("/ingest/quarantine")
def api_get_quarantine(
    request: Request, limit: int = Query(100, ge=1, le=500)
) -> dict[str, Any]:
    rt = _rt(request)
    if rt.db_fail:
        return {"degraded_read_only": True, "count": 0, "items": []}
    with rt.lock:
        rows = rt.conn.execute(
            "SELECT * FROM quarantine ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        total = int(rt.conn.execute("SELECT COUNT(*) FROM quarantine").fetchone()[0])

    items = [
        {
            "id": int(r["id"]),
            "ingested_at": str(r["ingested_at"]),
            "source_file": str(r["source_file"]),
            "row_number": int(r["row_number"]),
            "entity": str(r["entity"]),
            "reasons": json.loads(str(r["reasons"])),
            "raw_redacted": json.loads(str(r["raw_redacted"])),
        }
        for r in rows
    ]
    return {"degraded_read_only": False, "count": total, "items": items}


# --- Cases & Audit ---


@router.post("/cases", status_code=201)
def api_create_case(
    request: Request,
    body: CaseCreateRequest,
    x_operator: str | None = Header(default=None, alias="X-Operator"),
) -> dict[str, Any]:
    rt = _rt(request)
    with rt.lock:
        try:
            rt.require_db_writable()
            return create_case(
                rt.conn,
                dma_id=body.dma_id,
                actor=_actor(x_operator),
                wo_id=body.wo_id,
                pattern=body.pattern,
                next_step=body.next_step,
                rank_at_open=body.rank_at_open,
                notes=body.notes,
            )
        except DatabaseUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except CaseError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("/cases")
def api_list_cases(
    request: Request,
    status: str | None = Query(default=None),
    dma_id: str | None = Query(default=None),
) -> dict[str, Any]:
    rt = _rt(request)
    if rt.db_fail:
        return {"degraded_read_only": True, "cases": []}
    with rt.lock:
        return {
            "degraded_read_only": False,
            "cases": list_cases(rt.conn, status=status, dma_id=dma_id),
        }


@router.get("/cases/{case_id}")
def api_get_case(request: Request, case_id: str) -> dict[str, Any]:
    rt = _rt(request)
    if rt.db_fail:
        raise HTTPException(status_code=503, detail="DB unavailable in read-only mode")
    with rt.lock:
        try:
            c = get_case(rt.conn, case_id)
            audit = get_audit_log(rt.conn, entity_id=case_id, limit=100)
            return {"case": c, "audit": audit}
        except CaseError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/cases/{case_id}/assign")
def api_assign_case(
    request: Request,
    case_id: str,
    body: CaseAssignRequest,
    x_operator: str | None = Header(default=None, alias="X-Operator"),
) -> dict[str, Any]:
    rt = _rt(request)
    with rt.lock:
        try:
            rt.require_db_writable()
            res = assign_case(
                rt.conn,
                case_id=case_id,
                crew_id=body.crew_id,
                actor=_actor(x_operator),
                note=body.note,
                override_reason=body.override_reason,
            )
            rt.invalidate_cache()
            return res
        except DatabaseUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except CaseError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/cases/{case_id}/acknowledge")
def api_acknowledge_case(
    request: Request,
    case_id: str,
    body: CaseTransitionRequest,
    x_operator: str | None = Header(default=None, alias="X-Operator"),
) -> dict[str, Any]:
    return _do_transition(request, case_id, "acknowledge", body.note, None, x_operator)


@router.post("/cases/{case_id}/investigate")
def api_investigate_case(
    request: Request,
    case_id: str,
    body: CaseTransitionRequest,
    x_operator: str | None = Header(default=None, alias="X-Operator"),
) -> dict[str, Any]:
    return _do_transition(request, case_id, "investigate", body.note, None, x_operator)


@router.post("/cases/{case_id}/escalate")
def api_escalate_case(
    request: Request,
    case_id: str,
    body: CaseTransitionRequest,
    x_operator: str | None = Header(default=None, alias="X-Operator"),
) -> dict[str, Any]:
    return _do_transition(request, case_id, "escalate", body.note, None, x_operator)


@router.post("/cases/{case_id}/close")
def api_close_case(
    request: Request,
    case_id: str,
    body: CaseCloseRequest,
    x_operator: str | None = Header(default=None, alias="X-Operator"),
) -> dict[str, Any]:
    return _do_transition(
        request, case_id, "close", body.note, body.resolution_code, x_operator
    )


def _do_transition(
    request: Request,
    case_id: str,
    action: str,
    note: str | None,
    resolution_code: str | None,
    x_operator: str | None,
) -> dict[str, Any]:
    rt = _rt(request)
    with rt.lock:
        try:
            rt.require_db_writable()
            res = transition_case(
                rt.conn,
                case_id=case_id,
                action=action,
                actor=_actor(x_operator),
                note=note,
                resolution_code=resolution_code,
            )
            rt.invalidate_cache()
            return res
        except DatabaseUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except CaseError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("/audit")
def api_get_audit(
    request: Request,
    entity_id: str | None = Query(default=None),
    limit: int = Query(200, ge=1, le=1000),
) -> dict[str, Any]:
    rt = _rt(request)
    if rt.db_fail:
        return {"degraded_read_only": True, "entries": []}
    with rt.lock:
        entries = get_audit_log(rt.conn, entity_id=entity_id, limit=limit)
    return {"degraded_read_only": False, "entries": entries}


@router.get("/audit/export")
def api_export_audit(
    request: Request,
    format: str = Query("json", pattern="^(json|csv)$"),
) -> Response:
    rt = _rt(request)
    if rt.db_fail:
        raise HTTPException(status_code=503, detail="DB unavailable for audit export")
    with rt.lock:
        if format == "csv":
            csv_text = export_audit_csv(rt.conn)
            return Response(
                content=csv_text,
                media_type="text/csv; charset=utf-8",
                headers={"Content-Disposition": 'attachment; filename="audit_log.csv"'},
            )
        entries = list(reversed(get_audit_log(rt.conn, limit=5000)))
        return Response(
            content=json.dumps(entries, indent=2, ensure_ascii=False),
            media_type="application/json; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="audit_log.json"'},
        )


# --- Scenarios ---


@router.post("/scenarios/{name}/replay")
def api_replay_scenario(
    request: Request,
    name: str,
    x_operator: str | None = Header(default=None, alias="X-Operator"),
) -> dict[str, Any]:
    rt = _rt(request)
    try:
        return rt.run_scenario(name, actor=_actor(x_operator))
    except DatabaseUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/scenarios/state")
def api_scenario_state(request: Request) -> dict[str, Any]:
    return _rt(request).scenario_state()


# --- Chaos / Fault Injection ---


@router.get("/chaos")
def api_get_chaos(request: Request) -> dict[str, Any]:
    return _rt(request).get_chaos_state()


@router.post("/chaos/model-service")
def api_chaos_model_service(
    request: Request, body: ChaosModelServiceRequest
) -> dict[str, Any]:
    return _rt(request).set_model_service_down(body.down)


@router.post("/chaos/role")
def api_chaos_role(request: Request, body: ChaosRoleRequest) -> dict[str, Any]:
    try:
        return _rt(request).set_role_disabled(body.role, body.disabled)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/chaos/db")
def api_chaos_db(request: Request, body: ChaosDbRequest) -> dict[str, Any]:
    return _rt(request).set_db_fail(body.fail)


# --- Observability, Health, Metrics, Load Test ---


@router.get("/health")
def api_health(request: Request) -> dict[str, Any]:
    rt = _rt(request)
    chaos = rt.get_chaos_state()
    db_ok = not chaos["db_fail"]
    if db_ok:
        try:
            with rt.lock:
                rt.conn.execute("SELECT 1").fetchone()
        except Exception:
            db_ok = False

    sc_state = rt.scenario_state()
    disabled = set(chaos["disabled_roles"])
    roles_health = {
        r: ("down" if r in disabled else "ok")
        for r in ("temporal", "hydraulic", "citizen_nlp", "impact_ranker", "explainer")
    }
    if chaos["model_service_down"]:
        roles_health["impact_ranker"] = "fallback"

    overall = "ok"
    if (
        not db_ok
        or chaos["model_service_down"]
        or bool(disabled)
        or sc_state.get("global_ingest_status") != "ok"
    ):
        overall = "degraded"

    return {
        "status": overall,
        "policy_version": POLICY_VERSION,
        "model_version": MODEL_VERSION,
        "as_of": sc_state.get("as_of"),
        "components": {
            "db": "ok" if db_ok else "down_snapshot_fallback",
            "model_service": "fallback" if chaos["model_service_down"] else "ok",
            "ingest": sc_state.get("global_ingest_status", "ok"),
            "cache": "warm" if rt._last_good_snapshot is not None else "cold",
            "roles": roles_health,
        },
    }


@router.get("/metrics")
def api_metrics() -> Response:
    payload, content_type = render_prometheus()
    return PlainTextResponse(content=payload.decode("utf-8"), media_type=content_type)


@router.get("/observability/logs")
def api_observability_logs(limit: int = Query(100, ge=1, le=200)) -> dict[str, Any]:
    return {"logs": get_recent_logs(limit=limit)}


@router.get("/observability/summary")
def api_observability_summary(request: Request) -> dict[str, Any]:
    rt = _rt(request)
    summary = get_summary()
    q_count = 0
    if not rt.db_fail:
        with rt.lock:
            q_count = int(rt.conn.execute("SELECT COUNT(*) FROM quarantine").fetchone()[0])
    summary["quarantine_rows"] = q_count
    summary["chaos"] = rt.get_chaos_state()
    summary["scenario_state"] = rt.scenario_state()
    return summary


@router.get("/loadtest/latest")
def api_loadtest_latest() -> dict[str, Any]:
    report_path = ROOT_DIR / "docs" / "load_test_results.json"
    if not report_path.exists():
        return {"available": False, "message": "Load test has not been run yet."}
    return {"available": True, **json.loads(report_path.read_text(encoding="utf-8"))}


@router.get("/validation/latest")
def api_validation_latest() -> dict[str, Any]:
    report_path = ROOT_DIR / "docs" / "validation_results.json"
    if not report_path.exists():
        return {"available": False, "message": "Validation report has not been generated yet."}
    return {"available": True, **json.loads(report_path.read_text(encoding="utf-8"))}


@router.post("/nlp/preview")
def api_nlp_preview(request: Request, body: NlpPreviewRequest) -> dict[str, Any]:
    rt = _rt(request)
    if rt.db_fail:
        raise HTTPException(status_code=503, detail="DB unavailable in read-only mode")
    with rt.lock:
        return preview_report_nlp(
            rt.conn,
            text=body.text,
            landmark=body.landmark,
            dma_id_hint=body.dma_id_hint,
            lat=body.lat,
            lon=body.lon,
        )
