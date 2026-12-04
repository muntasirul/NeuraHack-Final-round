from __future__ import annotations

from pathlib import Path
import sqlite3

from app.ingest.loaders import ingest_metrics_file
from app.intelligence.temporal import run_temporal


def test_temporal_gul_and_mdp_uplift(conn: sqlite3.Connection) -> None:
    out = run_temporal(conn, as_of="2025-12-01T18:00:00Z")

    gul = out["DMA-GUL-014"]
    gul_uplift_pct = gul.features["nf_uplift_pct"] * 100.0
    assert 16.0 <= gul_uplift_pct <= 20.5
    assert gul.score >= 0.40
    assert gul.features["billing_artifact"] is False

    mdp = out["DMA-MDP-007"]
    mdp_uplift_pct = mdp.features["nf_uplift_pct"] * 100.0
    assert mdp_uplift_pct > 40.0
    assert mdp.score >= 0.65
    assert mdp.features["cusum_alarm"] is True


def test_temporal_billing_artifacts(
    conn: sqlite3.Connection, data_pack: Path
) -> None:
    # Starter DHN-003 billing batch on 2025-11-30.
    out_nov30 = run_temporal(conn, as_of="2025-11-30T18:00:00Z")
    dhn = out_nov30["DMA-DHN-003"]
    assert dhn.features["billing_artifact"] is True
    assert dhn.features["current_apparent_loss_kl"] < 0
    assert dhn.score < 0.30

    # Scenario A overlay on DMA-JTR-002 (2025-12-02).
    ingest_metrics_file(
        conn,
        data_pack / "scenarios" / "scenario_a_billing_spike" / "dma_metrics_overlay.csv",
        source="scenario_a",
    )
    out_a = run_temporal(conn, as_of="2025-12-02T18:00:00Z")
    jtr = out_a["DMA-JTR-002"]
    assert jtr.features["billing_artifact"] is True
    assert jtr.features["current_apparent_loss_kl"] == -150.0
    assert jtr.score < 0.25


def test_temporal_heat_surge_not_leak(conn: sqlite3.Connection) -> None:
    # MDP-007 on 2025-11-29 is pure heat demand surge.
    out = run_temporal(conn, as_of="2025-11-29T18:00:00Z")
    mdp = out["DMA-MDP-007"]
    assert mdp.features["demand_surge"] is True
    assert mdp.features["combined_heat_and_leak"] is False
    assert mdp.score < 0.35
