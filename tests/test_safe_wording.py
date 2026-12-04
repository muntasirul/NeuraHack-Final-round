from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import pytest

from app.ingest.loaders import ingest_metrics_file, load_csv
from app.ingest.scenario_files import parse_pressure_feed_status
from app.intelligence.explainer import assert_safe
from app.intelligence.fusion import fuse_and_rank


def _check_all_items_safe(result: dict) -> None:
    for item in result["items"]:
        exp = item["explanation"]
        texts = [
            exp["headline"],
            exp["pattern_label"],
            exp["impact"],
            exp["safe_next_step_text"],
            exp["bangla_alert"],
            *(e["text"] for e in exp["evidence"]),
            *exp["caveats"],
            *exp["alternatives_considered"],
            *exp["human_decisions"],
        ]
        if exp.get("multi_cause_narrative"):
            texts.append(exp["multi_cause_narrative"])
        for t in texts:
            assert_safe(t)


def test_assert_safe_blocks_forbidden_terms() -> None:
    for bad in (
        "Confirmed water theft at site",
        "Illegal use proven",
        "পানি চুরি ধরা পড়েছে",
        "System will auto-dispatch crew",
        "Valve close scheduled automatically",
    ):
        with pytest.raises(ValueError):
            assert_safe(bad)


def test_safe_wording_across_all_scenarios(
    conn: sqlite3.Connection, data_pack: Path
) -> None:
    # Baseline + fallback.
    _check_all_items_safe(fuse_and_rank(conn, as_of="2025-12-01T18:00:00Z"))
    _check_all_items_safe(
        fuse_and_rank(conn, as_of="2025-12-01T18:00:00Z", model_service_down=True)
    )

    # Apply B + C + A + D and verify every emitted explanation passes safe wording.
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

    parsed_c = parse_pressure_feed_status(
        data_pack / "scenarios" / "scenario_c_stale_pressure" / "pressure_feed_status.json",
        known_dmas=known,
    )
    for s in parsed_c["sensors"]:
        conn.execute(
            "INSERT OR REPLACE INTO sensor_status(sensor_id, dma_id, feed_status, last_live_at, updated_at, source) VALUES (?, ?, ?, ?, '2025-12-01T18:00:00Z', 'scenario_c')",
            (s["sensor_id"], s["dma_id"], s["feed_status"], s["last_live_at"]),
        )
    for ov in parsed_c["dma_metric_overlay"]:
        conn.execute(
            "INSERT INTO dma_quality_overlay(dma_id, overlay_ts, data_quality_flags, source, ingested_at) VALUES (?, ?, ?, 'scenario_c', '2025-12-01T18:00:00Z')",
            (ov["dma_id"], ov["ts"], json.dumps(ov["data_quality_flags"])),
        )
    conn.commit()
    _check_all_items_safe(fuse_and_rank(conn, as_of="2025-12-01T18:00:00Z"))

    ingest_metrics_file(
        conn,
        data_pack / "scenarios" / "scenario_a_billing_spike" / "dma_metrics_overlay.csv",
        source="scenario_a",
    )
    ingest_metrics_file(
        conn,
        data_pack / "scenarios" / "scenario_d_combined_stress" / "dma_metrics_overlay.csv",
        source="scenario_d",
    )
    _check_all_items_safe(fuse_and_rank(conn, as_of="2025-12-03T18:00:00Z"))
