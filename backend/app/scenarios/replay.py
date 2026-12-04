from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any

from app.cases.service import append_audit, get_case
from app.config import BACKFILL_DAYS, BACKFILL_SEED, DATA_PACK_DIR, DEFAULT_AS_OF
from app.db import (
    bump_state_version,
    get_as_of,
    get_state,
    set_as_of,
    set_state,
)
from app.history.backfill import backfill
from app.ingest.loaders import ingest_metrics_file, load_baseline, load_csv
from app.ingest.scenario_files import (
    parse_pressure_feed_status,
    parse_work_order_update,
)
from app.intelligence.base import parse_utc
from app.observability.logging import get_logger
from app.observability.metrics import record_case_transition, record_ingest_rejection

_LOGGER = get_logger("app.scenarios.replay")


def _advance_as_of(conn: sqlite3.Connection, candidate_ts: str) -> str:
    current = get_as_of(conn)
    if parse_utc(candidate_ts) > parse_utc(current):
        set_as_of(conn, candidate_ts)
        return candidate_ts
    return current


def _record_applied(conn: sqlite3.Connection, name: str) -> list[str]:
    applied = json.loads(get_state(conn, "applied_scenarios", "[]"))
    if name not in applied:
        applied.append(name)
        set_state(conn, "applied_scenarios", json.dumps(applied))
    return applied


def _known_dmas(conn: sqlite3.Connection) -> set[str]:
    return {
        str(r["dma_id"])
        for r in conn.execute("SELECT dma_id FROM dma_master").fetchall()
    }


def _apply_a(conn: sqlite3.Connection, pack_dir: Path) -> dict[str, Any]:
    conn.execute("DELETE FROM dma_metrics WHERE source = 'scenario_a'")
    conn.commit()
    ov_path = pack_dir / "scenarios" / "scenario_a_billing_spike" / "dma_metrics_overlay.csv"
    res = ingest_metrics_file(conn, ov_path, source="scenario_a")
    as_of = _advance_as_of(conn, "2025-12-02T00:00:00Z")
    applied = _record_applied(conn, "a")
    return {
        "scenario": "a",
        "description": "Billing-cycle consumption spike on DMA-JTR-002",
        "ingest": res,
        "as_of": as_of,
        "applied_scenarios": applied,
    }


def _apply_b(conn: sqlite3.Connection, pack_dir: Path) -> dict[str, Any]:
    conn.execute("DELETE FROM citizen_reports WHERE source = 'scenario_b'")
    conn.execute("DELETE FROM dma_metrics WHERE source = 'scenario_b'")
    conn.commit()
    b_dir = pack_dir / "scenarios" / "scenario_b_report_flood"
    known = _known_dmas(conn)
    rep_res = load_csv(
        conn,
        b_dir / "citizen_reports_burst.csv",
        entity="citizen_reports",
        source="scenario_b",
        known_dmas=known,
    )
    met_res = ingest_metrics_file(conn, b_dir / "dma_metrics_overlay.csv", source="scenario_b")
    as_of = _advance_as_of(conn, "2025-12-01T18:00:00Z")
    applied = _record_applied(conn, "b")
    return {
        "scenario": "b",
        "description": "Duplicate citizen report flood with flat SCADA on DMA-DHN-003",
        "reports_ingest": rep_res,
        "metrics_ingest": met_res,
        "as_of": as_of,
        "applied_scenarios": applied,
    }


def _apply_c(conn: sqlite3.Connection, pack_dir: Path) -> dict[str, Any]:
    known = _known_dmas(conn)
    c_path = (
        pack_dir / "scenarios" / "scenario_c_stale_pressure" / "pressure_feed_status.json"
    )
    parsed = parse_pressure_feed_status(c_path, known_dmas=known)
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    set_state(conn, "global_ingest_status", parsed["global_ingest_status"])
    for s in parsed["sensors"]:
        conn.execute(
            """
            INSERT OR REPLACE INTO sensor_status(
                sensor_id, dma_id, feed_status, last_live_at, updated_at, source
            ) VALUES (?, ?, ?, ?, ?, 'scenario_c')
            """,
            (
                s["sensor_id"],
                s["dma_id"],
                s["feed_status"],
                s["last_live_at"],
                now_utc,
            ),
        )

    conn.execute("DELETE FROM dma_quality_overlay WHERE source = 'scenario_c'")
    newest_ts = DEFAULT_AS_OF
    for ov in parsed["dma_metric_overlay"]:
        conn.execute(
            """
            INSERT INTO dma_quality_overlay(
                dma_id, overlay_ts, data_quality_flags, source, ingested_at
            ) VALUES (?, ?, ?, 'scenario_c', ?)
            """,
            (
                ov["dma_id"],
                ov["ts"],
                json.dumps(ov["data_quality_flags"]),
                now_utc,
            ),
        )
        if parse_utc(ov["ts"]) > parse_utc(newest_ts):
            newest_ts = ov["ts"]
    conn.commit()

    as_of = _advance_as_of(conn, newest_ts)
    applied = _record_applied(conn, "c")
    return {
        "scenario": "c",
        "description": "Stale/offline pressure feeds (DMA-GUL-014 stale, DMA-MDP-007 offline, DMA-DHN-003 live)",
        "global_ingest_status": parsed["global_ingest_status"],
        "sensors_updated": len(parsed["sensors"]),
        "overlays_applied": len(parsed["dma_metric_overlay"]),
        "as_of": as_of,
        "applied_scenarios": applied,
    }


def _apply_d(conn: sqlite3.Connection, pack_dir: Path) -> dict[str, Any]:
    conn.execute("DELETE FROM dma_metrics WHERE source = 'scenario_d'")
    conn.commit()
    ov_path = pack_dir / "scenarios" / "scenario_d_combined_stress" / "dma_metrics_overlay.csv"
    res = ingest_metrics_file(conn, ov_path, source="scenario_d")
    as_of = _advance_as_of(conn, "2025-12-03T00:00:00Z")
    applied = _record_applied(conn, "d")
    return {
        "scenario": "d",
        "description": "Combined heat demand surge + persistent leak on DMA-MDP-007",
        "ingest": res,
        "as_of": as_of,
        "applied_scenarios": applied,
    }


def _apply_e(
    conn: sqlite3.Connection, pack_dir: Path, actor: str = "scenario_replay"
) -> dict[str, Any]:
    e_dir = pack_dir / "scenarios" / "scenario_e_case_closure"
    upd = parse_work_order_update(e_dir / "work_order_update.json")
    wo_id = upd["wo_id"]
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    wo_before_row = conn.execute(
        "SELECT * FROM work_orders WHERE wo_id = ?", (wo_id,)
    ).fetchone()
    if wo_before_row is None:
        raise ValueError(f"Work order {wo_id} not found for Scenario E merge")
    wo_before = dict(wo_before_row)

    # Merge partial update while preserving unchanged fields (such as assignee_role).
    conn.execute(
        """
        UPDATE work_orders
        SET status = ?,
            closed_at = COALESCE(?, closed_at),
            resolution_code = COALESCE(?, resolution_code),
            notes = COALESCE(?, notes),
            updated_at = ?
        WHERE wo_id = ?
        """,
        (
            upd["status"],
            upd.get("closed_at"),
            upd.get("resolution_code"),
            upd.get("notes"),
            now_utc,
            wo_id,
        ),
    )
    wo_after = dict(
        conn.execute("SELECT * FROM work_orders WHERE wo_id = ?", (wo_id,)).fetchone()
    )
    append_audit(
        conn,
        actor=actor,
        entity_type="work_order",
        entity_id=wo_id,
        action="scenario_e_wo_close",
        before=wo_before,
        after=wo_after,
        note=upd.get("notes") or "Scenario E work order closure",
        sim_ts=upd.get("closed_at") or get_as_of(conn),
    )

    # Close any open operator case(s) linked to this work order (or DMA-GUL-014).
    linked_cases = conn.execute(
        """
        SELECT case_id FROM cases
        WHERE (wo_id = ? OR dma_id = ?) AND status != 'closed'
        """,
        (wo_id, wo_after["dma_id"]),
    ).fetchall()
    closed_cases: list[str] = []
    for row in linked_cases:
        cid = str(row["case_id"])
        before_c = get_case(conn, cid)
        conn.execute(
            """
            UPDATE cases
            SET status = 'closed',
                resolution_code = ?,
                notes = ?,
                updated_at = ?,
                sim_ts = ?
            WHERE case_id = ?
            """,
            (
                upd.get("resolution_code") or "leak_repaired",
                upd.get("notes") or "Closed via Scenario E",
                now_utc,
                upd.get("closed_at") or get_as_of(conn),
                cid,
            ),
        )
        after_c = get_case(conn, cid)
        append_audit(
            conn,
            actor=actor,
            entity_type="case",
            entity_id=cid,
            action="close",
            before=before_c,
            after=after_c,
            note=upd.get("notes") or "Closed via Scenario E work_order_update",
            sim_ts=upd.get("closed_at") or get_as_of(conn),
        )
        record_case_transition("close")
        closed_cases.append(cid)

    conn.execute("DELETE FROM dma_metrics WHERE source = 'scenario_e'")
    conn.commit()
    met_res = ingest_metrics_file(
        conn, e_dir / "dma_metrics_normalize.csv", source="scenario_e"
    )
    as_of = _advance_as_of(conn, "2025-12-02T00:00:00Z")
    applied = _record_applied(conn, "e")
    return {
        "scenario": "e",
        "description": "Work order WO-8831 closed (owner preserved) & DMA-GUL-014 metrics normalized",
        "work_order": wo_after,
        "closed_cases": closed_cases,
        "metrics_ingest": met_res,
        "as_of": as_of,
        "applied_scenarios": applied,
    }


def _apply_invalid(conn: sqlite3.Connection, pack_dir: Path) -> dict[str, Any]:
    inv_path = pack_dir / "samples" / "invalid_ingest.csv"
    res = ingest_metrics_file(conn, inv_path, source="api")
    record_ingest_rejection("dma_metrics", int(res["rejected"]))
    applied = _record_applied(conn, "invalid")
    return {
        "scenario": "invalid",
        "description": "Invalid ingest resilience check (6 malformed rows quarantined)",
        "ingest": res,
        "as_of": get_as_of(conn),
        "applied_scenarios": applied,
    }


def replay_scenario(
    conn: sqlite3.Connection,
    name: str,
    data_pack_dir: Path | str | None = None,
    actor: str = "coordinator",
) -> dict[str, Any]:
    """Apply a named scenario replay (a, b, c, bc, d, e, invalid) and bump state_version."""
    pack_dir = Path(data_pack_dir or DATA_PACK_DIR)
    key = name.strip().lower()

    if key == "a":
        result = _apply_a(conn, pack_dir)
    elif key == "b":
        result = _apply_b(conn, pack_dir)
    elif key == "c":
        result = _apply_c(conn, pack_dir)
    elif key in {"bc", "b+c", "b_c"}:
        res_b = _apply_b(conn, pack_dir)
        res_c = _apply_c(conn, pack_dir)
        applied = _record_applied(conn, "bc")
        result = {
            "scenario": "bc",
            "description": "Combined Scenario B (report flood) + Scenario C (stale/offline pressure)",
            "b": res_b,
            "c": res_c,
            "as_of": get_as_of(conn),
            "applied_scenarios": applied,
        }
    elif key == "d":
        result = _apply_d(conn, pack_dir)
    elif key == "e":
        result = _apply_e(conn, pack_dir, actor=actor)
    elif key == "invalid":
        result = _apply_invalid(conn, pack_dir)
    else:
        raise ValueError(
            f"Unknown scenario '{name}'. Expected one of: reset, a, b, c, bc, d, e, invalid."
        )

    state_ver = bump_state_version(conn)
    result["state_version"] = state_ver
    _LOGGER.info(
        "scenario_replayed",
        extra={
            "event": "scenario_replayed",
            "scenario": key,
            "actor": actor,
            "as_of": result.get("as_of"),
            "state_version": state_ver,
        },
    )
    return result


def get_scenario_state(conn: sqlite3.Connection) -> dict[str, Any]:
    """Return current simulated clock, applied scenarios, global ingest status, and state version."""
    return {
        "as_of": get_as_of(conn),
        "applied_scenarios": json.loads(get_state(conn, "applied_scenarios", "[]")),
        "global_ingest_status": get_state(conn, "global_ingest_status", "ok"),
        "state_version": int(get_state(conn, "state_version", "1")),
    }


def reset_to_baseline(
    conn: sqlite3.Connection,
    data_pack_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Reset all data tables in place and reload baseline + 28-day backfill."""
    pack_dir = Path(data_pack_dir or DATA_PACK_DIR)
    tables = (
        "dma_quality_overlay",
        "sensor_status",
        "citizen_reports",
        "work_orders",
        "pressure_events",
        "critical_sites",
        "crews",
        "landmark_gazetteer",
        "dma_boundaries",
        "cases",
        "audit_log",
        "quarantine",
        "dma_metrics",
        "dma_master",
    )
    conn.execute("PRAGMA foreign_keys = OFF;")
    for tbl in tables:
        conn.execute(f"DELETE FROM {tbl}")
    conn.execute("PRAGMA foreign_keys = ON;")

    set_state(conn, "as_of", DEFAULT_AS_OF)
    set_state(conn, "global_ingest_status", "ok")
    set_state(conn, "applied_scenarios", "[]")
    set_state(conn, "model_service_down", "0")
    set_state(conn, "disabled_roles", "[]")
    set_state(conn, "db_fail", "0")
    conn.commit()

    baseline = load_baseline(conn, pack_dir)
    bf = backfill(conn, days=BACKFILL_DAYS, seed=BACKFILL_SEED)
    state_ver = bump_state_version(conn)

    _LOGGER.info(
        "scenario_reset",
        extra={
            "event": "scenario_reset",
            "as_of": DEFAULT_AS_OF,
            "state_version": state_ver,
        },
    )
    return {
        "scenario": "reset",
        "description": "Reset to baseline Data_Pack + 28-day synthetic backfill",
        "as_of": DEFAULT_AS_OF,
        "applied_scenarios": [],
        "state_version": state_ver,
        "baseline_counts": {
            k: v.get("accepted", v) if isinstance(v, dict) else v
            for k, v in baseline.items()
        },
        "backfill_rows": sum(bf.values()),
    }
