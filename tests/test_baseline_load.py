from __future__ import annotations

import json
import sqlite3


def test_baseline_table_counts(conn: sqlite3.Connection) -> None:
    counts = {
        "dma_master": conn.execute("SELECT COUNT(*) FROM dma_master").fetchone()[0],
        "starter_metrics": conn.execute(
            "SELECT COUNT(*) FROM dma_metrics WHERE source = 'starter'"
        ).fetchone()[0],
        "citizen_reports": conn.execute("SELECT COUNT(*) FROM citizen_reports").fetchone()[0],
        "work_orders": conn.execute("SELECT COUNT(*) FROM work_orders").fetchone()[0],
        "pressure_events": conn.execute("SELECT COUNT(*) FROM pressure_events").fetchone()[0],
        "critical_sites": conn.execute("SELECT COUNT(*) FROM critical_sites").fetchone()[0],
        "crews": conn.execute("SELECT COUNT(*) FROM crews").fetchone()[0],
        "landmark_gazetteer": conn.execute("SELECT COUNT(*) FROM landmark_gazetteer").fetchone()[0],
        "dma_boundaries": conn.execute("SELECT COUNT(*) FROM dma_boundaries").fetchone()[0],
    }
    assert counts == {
        "dma_master": 8,
        "starter_metrics": 17,
        "citizen_reports": 5,
        "work_orders": 4,
        "pressure_events": 3,
        "critical_sites": 5,
        "crews": 5,
        "landmark_gazetteer": 8,
        "dma_boundaries": 8,
    }


def test_boundaries_real_vs_synthetic(conn: sqlite3.Connection) -> None:
    real = conn.execute(
        "SELECT dma_id FROM dma_boundaries WHERE is_synthetic = 0 ORDER BY dma_id"
    ).fetchall()
    assert [r["dma_id"] for r in real] == ["DMA-GUL-014", "DMA-MDP-007"]


def test_quarantine_empty_after_baseline(conn: sqlite3.Connection) -> None:
    q_count = conn.execute("SELECT COUNT(*) FROM quarantine").fetchone()[0]
    assert q_count == 0


def test_work_orders_null_and_roles(conn: sqlite3.Connection) -> None:
    rows = {
        r["wo_id"]: r["assignee_role"]
        for r in conn.execute("SELECT wo_id, assignee_role FROM work_orders").fetchall()
    }
    assert rows["WO-9100"] is None
    assert rows["WO-9155"] is None
    assert rows["WO-8831"] == "crew_lead_night"


def test_pressure_event_ongoing_and_billing_flag(conn: sqlite3.Connection) -> None:
    pe = conn.execute(
        "SELECT ts_end FROM pressure_events WHERE event_id = 'PE-4401'"
    ).fetchone()
    assert pe["ts_end"] is None

    dhn = conn.execute(
        """
        SELECT data_quality_flags FROM dma_metrics
        WHERE dma_id = 'DMA-DHN-003' AND ts = '2025-11-30T00:00:00Z' AND source = 'starter'
        """
    ).fetchone()
    assert json.loads(dhn["data_quality_flags"]) == ["billing_batch"]


def test_gazetteer_and_bangla_report_text(conn: sqlite3.Connection) -> None:
    lm = conn.execute(
        "SELECT aliases FROM landmark_gazetteer WHERE landmark_id = 'LM-001'"
    ).fetchone()
    aliases = json.loads(lm["aliases"])
    assert "বেড়িবাধ" in aliases

    rpt = conn.execute(
        "SELECT text FROM citizen_reports WHERE report_id = 'RPT-1001'"
    ).fetchone()
    assert rpt["text"] == "মোহাম্মদপুর বেড়িবাধে পানির চাপ খুব কম"
