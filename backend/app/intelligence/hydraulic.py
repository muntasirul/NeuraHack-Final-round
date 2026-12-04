from __future__ import annotations

import json
import sqlite3
import time
from typing import Any

from app.config import DEFAULT_AS_OF
from app.intelligence.base import (
    RoleOutput,
    clip01,
    hours_between,
    minutes_between,
    parse_utc,
)
from app.intelligence.series import daily_series

_SEVERITY_WEIGHTS = {
    "low": 0.30,
    "medium": 0.60,
    "high": 1.00,
}

_WO_TYPE_WEIGHTS = {
    "suspected_leak": 1.00,
    "pressure_survey": 0.60,
    "meter_audit": 0.30,
    "illegal_connection_review": 0.20,
}


def run_hydraulic(
    conn: sqlite3.Connection,
    as_of: str,
) -> dict[str, RoleOutput]:
    """Role 2: Hydraulic & asset stress scorer (pressure events, WO backlog, SLA, freshness)."""
    t0 = time.perf_counter()
    as_of_dt = parse_utc(as_of)
    elapsed_since_default_h = hours_between(DEFAULT_AS_OF, as_of)

    dma_ids = [
        str(r["dma_id"])
        for r in conn.execute("SELECT dma_id FROM dma_master ORDER BY dma_id").fetchall()
    ]

    # Pre-fetch pressure events, work orders, sensor status, and overlays.
    pe_rows = conn.execute("SELECT * FROM pressure_events").fetchall()
    wo_rows = conn.execute("SELECT * FROM work_orders").fetchall()
    sensor_rows = conn.execute("SELECT * FROM sensor_status").fetchall()
    overlay_rows = conn.execute(
        "SELECT dma_id, overlay_ts, data_quality_flags FROM dma_quality_overlay ORDER BY overlay_ts DESC, id DESC"
    ).fetchall()

    # Track latest leak_repaired closure timestamp per DMA so pre-repair events don't stay stuck open.
    latest_repair_by_dma: dict[str, str] = {}
    for r in wo_rows:
        dma_id = str(r["dma_id"])
        if (
            str(r["status"]) == "closed"
            and str(r["resolution_code"] or "") == "leak_repaired"
            and r["closed_at"] is not None
            and parse_utc(str(r["closed_at"])) <= as_of_dt
        ):
            closed_ts = str(r["closed_at"])
            prev = latest_repair_by_dma.get(dma_id)
            if prev is None or parse_utc(closed_ts) > parse_utc(prev):
                latest_repair_by_dma[dma_id] = closed_ts

    pe_by_dma: dict[str, list[sqlite3.Row]] = {d: [] for d in dma_ids}
    for r in pe_rows:
        dma_id = str(r["dma_id"])
        if dma_id not in pe_by_dma:
            continue
        ts_start = str(r["ts_start"])
        if parse_utc(ts_start) > as_of_dt:
            continue
        repair_ts = latest_repair_by_dma.get(dma_id)
        if repair_ts is not None and parse_utc(ts_start) < parse_utc(repair_ts):
            continue
        ts_end = r["ts_end"]
        if ts_end is None:
            pe_by_dma[dma_id].append(r)
        else:
            age_end_h = hours_between(str(ts_end), as_of)
            if age_end_h <= 72.0:
                pe_by_dma[dma_id].append(r)

    wo_by_dma: dict[str, list[sqlite3.Row]] = {d: [] for d in dma_ids}
    for r in wo_rows:
        dma_id = str(r["dma_id"])
        if dma_id not in wo_by_dma:
            continue
        if parse_utc(str(r["opened_at"])) > as_of_dt:
            continue
        # Consider WO open if status != 'closed' (or closed_at is after as_of).
        status = str(r["status"])
        closed_at = r["closed_at"]
        if status == "closed" and (closed_at is None or parse_utc(str(closed_at)) <= as_of_dt):
            continue
        wo_by_dma[dma_id].append(r)

    sensor_by_dma: dict[str, list[sqlite3.Row]] = {d: [] for d in dma_ids}
    for r in sensor_rows:
        dma_id = str(r["dma_id"])
        if dma_id in sensor_by_dma:
            sensor_by_dma[dma_id].append(r)

    overlay_by_dma: dict[str, tuple[str, list[str]]] = {}
    for r in overlay_rows:
        dma_id = str(r["dma_id"])
        if dma_id in overlay_by_dma:
            continue
        if parse_utc(str(r["overlay_ts"])) <= as_of_dt:
            overlay_by_dma[dma_id] = (
                str(r["overlay_ts"]),
                json.loads(str(r["data_quality_flags"])),
            )

    outputs: dict[str, RoleOutput] = {}

    for dma_id in dma_ids:
        t_dma = time.perf_counter()
        events = pe_by_dma[dma_id]
        open_wos = wo_by_dma[dma_id]
        sensors = sensor_by_dma[dma_id]
        ov_ts, ov_flags = overlay_by_dma.get(dma_id, (None, []))

        # 1. Pressure event stress.
        pressure_sum = 0.0
        ongoing_events = 0
        min_pressure_kpa: float | None = None
        for ev in events:
            sev_w = _SEVERITY_WEIGHTS.get(str(ev["severity"]), 0.3)
            if ev["ts_end"] is None:
                sev_w *= 1.2
                ongoing_events += 1
            else:
                hours_ago = max(0.0, hours_between(str(ev["ts_end"]), as_of))
                if hours_ago > 24.0:
                    sev_w *= 0.60
                elif hours_ago > 12.0:
                    sev_w *= 0.75
            pressure_sum += sev_w
            pkpa = float(ev["pressure_kpa"])
            if min_pressure_kpa is None or pkpa < min_pressure_kpa:
                min_pressure_kpa = pkpa
        pressure_score = clip01(pressure_sum)

        # Pressure vs demand residual support.
        bundle = daily_series(conn, dma_id, as_of)
        pressure_demand_residual = False
        if events and bundle.current is not None and bundle.baseline:
            base_al_vals = [
                p.apparent_loss_kl for p in bundle.baseline if p.apparent_loss_kl is not None
            ]
            cur_al = bundle.current.apparent_loss_kl
            if base_al_vals and cur_al is not None:
                base_al = sorted(base_al_vals)[len(base_al_vals) // 2]
                if cur_al - base_al > 15.0:
                    pressure_demand_residual = True

        # 2. Open work-order backlog and SLA pressure.
        wo_backlog_sum = 0.0
        max_sla_pressure = 0.0
        max_wo_age_days = 0.0
        primary_wo: dict[str, Any] | None = None
        best_wo_weight = -1.0

        for wo in open_wos:
            age_days = max(0.0, hours_between(str(wo["opened_at"]), as_of) / 24.0)
            wo_type = str(wo["type"])
            type_w = _WO_TYPE_WEIGHTS.get(wo_type, 0.3)
            age_norm = clip01(age_days / 14.0)
            wo_contrib = type_w * (0.40 + 0.60 * age_norm)
            wo_backlog_sum += wo_contrib

            raw_sla = wo["sla_hours_remaining"]
            if raw_sla is not None:
                sla_now = float(raw_sla) - elapsed_since_default_h
                sla_p = clip01(1.0 - sla_now / 72.0)
            else:
                sla_now = None
                sla_p = 0.0

            if sla_p > max_sla_pressure:
                max_sla_pressure = sla_p
            if age_days > max_wo_age_days:
                max_wo_age_days = age_days

            if wo_contrib > best_wo_weight:
                best_wo_weight = wo_contrib
                primary_wo = {
                    "wo_id": str(wo["wo_id"]),
                    "type": wo_type,
                    "status": str(wo["status"]),
                    "age_days": round(age_days, 1),
                    "sla_hours_now": round(sla_now, 1) if sla_now is not None else None,
                    "assignee_role": wo["assignee_role"],
                }

        wo_backlog_score = clip01(wo_backlog_sum)

        # 3. Sensor freshness / staleness state.
        feed_state = "no_sensor"
        lag_minutes: float | None = None
        last_live_at: str | None = None
        sensor_id: str | None = None

        if sensors:
            # Worst feed status across DMA sensors takes precedence: offline > stale > live.
            rank_order = {"offline": 3, "stale": 2, "live": 1}
            worst = max(
                sensors,
                key=lambda s: rank_order.get(str(s["feed_status"]), 0),
            )
            feed_state = str(worst["feed_status"])
            last_live_at = str(worst["last_live_at"])
            sensor_id = str(worst["sensor_id"])
            lag_minutes = round(max(0.0, minutes_between(last_live_at, as_of)), 1)

        if "stale" in ov_flags and feed_state in {"live", "no_sensor"}:
            feed_state = "stale"

        confidence = 0.90
        if feed_state == "live" and (pressure_demand_residual or ongoing_events > 0):
            confidence = 0.94
        status = "ok"
        flags: list[str] = []

        if feed_state == "stale":
            confidence *= 0.55
            status = "degraded"
            flags.append("pressure_feed_stale")
        elif feed_state == "offline":
            confidence *= 0.35
            status = "degraded"
            flags.append("pressure_feed_offline")
        elif feed_state == "no_sensor":
            confidence *= 0.88
            flags.append("no_pressure_sensor")

        if ongoing_events > 0:
            flags.append("ongoing_pressure_event")
        if pressure_demand_residual:
            flags.append("pressure_demand_residual_leak_support")

        score = clip01(
            0.40 * pressure_score + 0.35 * wo_backlog_score + 0.25 * max_sla_pressure
        )

        evidence: list[dict[str, Any]] = []
        if events:
            ev0 = events[0]
            state_txt = "ongoing" if ev0["ts_end"] is None else "recent"
            evidence.append(
                {
                    "text": f"{len(events)} pressure event(s) in 72h ({ev0['event_id']} {ev0['severity']}, {ev0['pressure_kpa']} kPa, {state_txt})",
                    "field": "hydraulic.features.pressure_event_count",
                    "value": len(events),
                }
            )
        if primary_wo is not None:
            evidence.append(
                {
                    "text": f"{primary_wo['wo_id']} ({primary_wo['type']}) open {int(round(primary_wo['age_days']))}d (SLA {primary_wo['sla_hours_now']}h)",
                    "field": "hydraulic.features.primary_wo",
                    "value": primary_wo["wo_id"],
                }
            )
        if feed_state in {"stale", "offline"} and lag_minutes is not None:
            evidence.append(
                {
                    "text": f"Pressure sensor {sensor_id} is {feed_state} (lag {int(round(lag_minutes))} min, last live {last_live_at})",
                    "field": "hydraulic.features.lag_minutes",
                    "value": lag_minutes,
                }
            )

        features: dict[str, Any] = {
            "pressure_score": round(pressure_score, 4),
            "pressure_event_count": len(events),
            "ongoing_pressure_events": ongoing_events,
            "min_pressure_kpa": min_pressure_kpa,
            "pressure_demand_residual": pressure_demand_residual,
            "wo_backlog_score": round(wo_backlog_score, 4),
            "open_wo_count": len(open_wos),
            "max_wo_age_days": round(max_wo_age_days, 2),
            "sla_pressure": round(max_sla_pressure, 4),
            "primary_wo": primary_wo,
            "feed_state": feed_state,
            "sensor_id": sensor_id,
            "lag_minutes": lag_minutes,
            "last_live_at": last_live_at,
            "overlay_ts": ov_ts,
            "overlay_flags": ov_flags,
        }

        outputs[dma_id] = RoleOutput(
            role="hydraulic",
            dma_id=dma_id,
            score=score,
            confidence=clip01(confidence),
            status=status,
            latency_ms=(time.perf_counter() - t_dma) * 1000.0,
            features=features,
            evidence=evidence,
            flags=flags,
        )

    _ = t0
    return outputs
