from __future__ import annotations

import json
from pathlib import Path
import sqlite3

from app.ingest.loaders import ingest_metrics_file, load_csv
from app.ingest.scenario_files import (
    parse_pressure_feed_status,
    parse_work_order_update,
)
from app.intelligence.fusion import fuse_and_rank


def _apply_scenario_b(conn: sqlite3.Connection, data_pack: Path) -> None:
    known = {r["dma_id"] for r in conn.execute("SELECT dma_id FROM dma_master").fetchall()}
    b_dir = data_pack / "scenarios" / "scenario_b_report_flood"
    load_csv(
        conn,
        b_dir / "citizen_reports_burst.csv",
        entity="citizen_reports",
        source="scenario_b",
        known_dmas=known,
    )
    ingest_metrics_file(conn, b_dir / "dma_metrics_overlay.csv", source="scenario_b")


def _apply_scenario_c(conn: sqlite3.Connection, data_pack: Path) -> None:
    known = {r["dma_id"] for r in conn.execute("SELECT dma_id FROM dma_master").fetchall()}
    parsed = parse_pressure_feed_status(
        data_pack / "scenarios" / "scenario_c_stale_pressure" / "pressure_feed_status.json",
        known_dmas=known,
    )
    for s in parsed["sensors"]:
        conn.execute(
            """
            INSERT OR REPLACE INTO sensor_status(
                sensor_id, dma_id, feed_status, last_live_at, updated_at, source
            ) VALUES (?, ?, ?, ?, '2025-12-01T18:00:00Z', 'scenario_c')
            """,
            (s["sensor_id"], s["dma_id"], s["feed_status"], s["last_live_at"]),
        )
    for ov in parsed["dma_metric_overlay"]:
        conn.execute(
            """
            INSERT INTO dma_quality_overlay(
                dma_id, overlay_ts, data_quality_flags, source, ingested_at
            ) VALUES (?, ?, ?, 'scenario_c', '2025-12-01T18:00:00Z')
            """,
            (ov["dma_id"], ov["ts"], json.dumps(ov["data_quality_flags"])),
        )
    conn.commit()


def test_baseline_ranking_and_crew_constraints(conn: sqlite3.Connection) -> None:
    res = fuse_and_rank(conn, as_of="2025-12-01T18:00:00Z")
    assert res["policy_version"]
    assert res["model_version"]
    assert res["fallback_active"] is False

    top2 = {res["items"][0]["dma_id"], res["items"][1]["dma_id"]}
    assert top2 == {"DMA-GUL-014", "DMA-MDP-007"}

    # CREW-N1 has max_jobs_per_shift=2, so top 2 actionable DMAs get CREW-N1.
    assert res["items"][0]["recommended_crew_id"] == "CREW-N1"
    assert res["items"][1]["recommended_crew_id"] == "CREW-N1"
    for item in res["items"]:
        assert item["auto_dispatch"] is False
        assert item["explanation"]["bangla_alert"]


def test_fusion_scenario_a_billing_spike(
    conn: sqlite3.Connection, data_pack: Path
) -> None:
    ingest_metrics_file(
        conn,
        data_pack / "scenarios" / "scenario_a_billing_spike" / "dma_metrics_overlay.csv",
        source="scenario_a",
    )
    res = fuse_and_rank(conn, as_of="2025-12-02T18:00:00Z")
    by_dma = {it["dma_id"]: it for it in res["items"]}
    jtr = by_dma["DMA-JTR-002"]

    assert jtr["pattern"] == "billing_artifact"
    assert jtr["excavation_suppressed"] is True
    assert jtr["safe_next_step"] == "meter_billing_audit"
    assert jtr["review_required"] is True
    # Must remain ranked below active physical leaks GUL & MDP.
    assert jtr["rank"] > by_dma["DMA-GUL-014"]["rank"]
    assert jtr["rank"] > by_dma["DMA-MDP-007"]["rank"]


def test_fusion_scenario_b_report_flood(
    conn: sqlite3.Connection, data_pack: Path
) -> None:
    _apply_scenario_b(conn, data_pack)
    res = fuse_and_rank(conn, as_of="2025-12-01T18:00:00Z")
    by_dma = {it["dma_id"]: it for it in res["items"]}
    dhn = by_dma["DMA-DHN-003"]

    assert dhn["pattern"] == "report_driven_unverified"
    assert dhn["conflict_detected"] is True
    assert dhn["conflict_reason"] == "reports_vs_scada_conflict"
    assert dhn["safe_next_step"] == "verification_first"
    assert dhn["review_required"] is True
    assert (
        dhn["roles"]["hydraulic"]["effective_confidence"]
        < dhn["roles"]["hydraulic"]["confidence"]
    )


def test_fusion_scenario_c_stale_pressure(
    conn: sqlite3.Connection, data_pack: Path
) -> None:
    _apply_scenario_c(conn, data_pack)
    res = fuse_and_rank(conn, as_of="2025-12-01T18:00:00Z")
    by_dma = {it["dma_id"]: it for it in res["items"]}

    gul = by_dma["DMA-GUL-014"]
    assert gul["pattern"] == "degraded_stale_pressure"
    assert gul["degraded_mode"] is True
    assert gul["confidence"] <= 0.55
    assert gul["review_required"] is True
    assert gul["observation_ts"] == "2025-12-01T00:00:00Z"
    assert gul["overlay_ts"] == "2025-12-01T18:00:00Z"
    assert gul["last_known_metrics"]["night_flow_kl_h"] == 21.5
    assert gul["roles"]["hydraulic"]["features"]["lag_minutes"] == 208.0
    assert any("208 min" in c for c in gul["explanation"]["caveats"])

    mdp = by_dma["DMA-MDP-007"]
    assert mdp["pattern"] == "degraded_stale_pressure"
    assert mdp["degraded_mode"] is True
    assert mdp["confidence"] <= 0.40
    assert mdp["roles"]["hydraulic"]["features"]["lag_minutes"] == 475.0

    dhn = by_dma["DMA-DHN-003"]
    assert dhn["degraded_mode"] is False
    assert dhn["roles"]["hydraulic"]["features"]["feed_state"] == "live"


def test_fusion_scenario_b_plus_c_combined(
    conn: sqlite3.Connection, data_pack: Path
) -> None:
    _apply_scenario_b(conn, data_pack)
    _apply_scenario_c(conn, data_pack)
    res = fuse_and_rank(conn, as_of="2025-12-01T18:00:00Z")
    by_dma = {it["dma_id"]: it for it in res["items"]}

    assert by_dma["DMA-DHN-003"]["pattern"] == "report_driven_unverified"
    assert by_dma["DMA-DHN-003"]["safe_next_step"] == "verification_first"
    assert by_dma["DMA-DHN-003"]["degraded_mode"] is False

    assert by_dma["DMA-GUL-014"]["pattern"] == "degraded_stale_pressure"
    assert by_dma["DMA-GUL-014"]["confidence"] <= 0.55
    assert by_dma["DMA-MDP-007"]["pattern"] == "degraded_stale_pressure"
    assert by_dma["DMA-MDP-007"]["confidence"] <= 0.40


def test_fusion_scenario_d_combined_heat_and_leak(
    conn: sqlite3.Connection, data_pack: Path
) -> None:
    ingest_metrics_file(
        conn,
        data_pack / "scenarios" / "scenario_d_combined_stress" / "dma_metrics_overlay.csv",
        source="scenario_d",
    )
    res = fuse_and_rank(conn, as_of="2025-12-03T18:00:00Z")
    mdp = next(it for it in res["items"] if it["dma_id"] == "DMA-MDP-007")

    assert mdp["pattern"] == "combined_heat_and_leak"
    narrative = mdp["explanation"]["multi_cause_narrative"]
    assert narrative is not None
    assert "heat" in narrative.lower()
    assert "night-flow" in narrative.lower()


def test_fusion_scenario_e_closure_drops_rank(
    conn: sqlite3.Connection, data_pack: Path
) -> None:
    before = fuse_and_rank(conn, as_of="2025-12-01T18:00:00Z")
    gul_before = next(it for it in before["items"] if it["dma_id"] == "DMA-GUL-014")

    e_dir = data_pack / "scenarios" / "scenario_e_case_closure"
    upd = parse_work_order_update(e_dir / "work_order_update.json")
    conn.execute(
        """
        UPDATE work_orders
        SET status = ?, closed_at = ?, resolution_code = ?, notes = ?
        WHERE wo_id = ?
        """,
        (upd["status"], upd["closed_at"], upd["resolution_code"], upd["notes"], upd["wo_id"]),
    )
    conn.commit()
    ingest_metrics_file(conn, e_dir / "dma_metrics_normalize.csv", source="scenario_e")

    wo = conn.execute(
        "SELECT assignee_role, status FROM work_orders WHERE wo_id = 'WO-8831'"
    ).fetchone()
    assert wo["assignee_role"] == "crew_lead_night"
    assert wo["status"] == "closed"

    after = fuse_and_rank(conn, as_of="2025-12-02T18:00:00Z")
    gul_after = next(it for it in after["items"] if it["dma_id"] == "DMA-GUL-014")

    assert gul_after["pattern"] == "normal_monitoring"
    assert gul_after["priority_score"] < gul_before["priority_score"] - 30.0
    assert gul_after["rank"] > gul_before["rank"]
