from __future__ import annotations

import csv
from pathlib import Path
import sqlite3

from app.ingest.scenario_files import (
    parse_metric_overlay,
    parse_pressure_feed_status,
    parse_work_order_update,
)
from app.ingest.validators import validate_row


def test_scenario_a_overlay(conn: sqlite3.Connection, data_pack: Path) -> None:
    known = {r["dma_id"] for r in conn.execute("SELECT dma_id FROM dma_master").fetchall()}
    rows, rejects = parse_metric_overlay(
        data_pack / "scenarios" / "scenario_a_billing_spike" / "dma_metrics_overlay.csv",
        known_dmas=known,
    )
    assert rejects == []
    assert len(rows) == 1
    assert rows[0]["dma_id"] == "DMA-JTR-002"
    assert rows[0]["data_quality_flags"] == ["billing_batch"]
    assert "ground_truth_tag" not in rows[0]


def test_scenario_b_overlay_and_burst(conn: sqlite3.Connection, data_pack: Path) -> None:
    known = {r["dma_id"] for r in conn.execute("SELECT dma_id FROM dma_master").fetchall()}
    b_dir = data_pack / "scenarios" / "scenario_b_report_flood"

    rows, rejects = parse_metric_overlay(b_dir / "dma_metrics_overlay.csv", known_dmas=known)
    assert rejects == []
    assert len(rows) == 1
    assert rows[0]["is_point_in_time"] is True

    with (b_dir / "citizen_reports_burst.csv").open(
        "r", encoding="utf-8-sig", newline=""
    ) as fh:
        burst_rows = list(csv.DictReader(fh))
    assert len(burst_rows) == 10
    for raw in burst_rows:
        clean, reasons, _ = validate_row("citizen_reports", raw, known_dmas=known)
        assert reasons == []
        assert clean is not None


def test_scenario_c_pressure_feed_status(
    conn: sqlite3.Connection, data_pack: Path
) -> None:
    known = {r["dma_id"] for r in conn.execute("SELECT dma_id FROM dma_master").fetchall()}
    parsed = parse_pressure_feed_status(
        data_pack / "scenarios" / "scenario_c_stale_pressure" / "pressure_feed_status.json",
        known_dmas=known,
    )
    sensors = {s["dma_id"]: s for s in parsed["sensors"]}
    assert sensors["DMA-GUL-014"]["feed_status"] == "stale"
    assert sensors["DMA-GUL-014"]["last_live_at"] == "2025-12-01T14:32:00Z"
    assert sensors["DMA-MDP-007"]["feed_status"] == "offline"
    assert sensors["DMA-MDP-007"]["last_live_at"] == "2025-12-01T10:05:00Z"
    assert sensors["DMA-DHN-003"]["feed_status"] == "live"

    for ov in parsed["dma_metric_overlay"]:
        assert set(ov.keys()) == {"dma_id", "ts", "data_quality_flags"}


def test_scenario_d_overlay(conn: sqlite3.Connection, data_pack: Path) -> None:
    known = {r["dma_id"] for r in conn.execute("SELECT dma_id FROM dma_master").fetchall()}
    rows, rejects = parse_metric_overlay(
        data_pack / "scenarios" / "scenario_d_combined_stress" / "dma_metrics_overlay.csv",
        known_dmas=known,
    )
    assert rejects == []
    assert len(rows) == 2


def test_scenario_e_files(conn: sqlite3.Connection, data_pack: Path) -> None:
    known = {r["dma_id"] for r in conn.execute("SELECT dma_id FROM dma_master").fetchall()}
    e_dir = data_pack / "scenarios" / "scenario_e_case_closure"

    upd = parse_work_order_update(e_dir / "work_order_update.json")
    assert upd["wo_id"] == "WO-8831"
    assert upd["status"] == "closed"

    rows, rejects = parse_metric_overlay(e_dir / "dma_metrics_normalize.csv", known_dmas=known)
    assert rejects == []
    assert len(rows) == 1
