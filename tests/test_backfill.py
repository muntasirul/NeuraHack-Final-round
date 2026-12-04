from __future__ import annotations

import csv
import json
from pathlib import Path
import sqlite3
import statistics

from app.history.backfill import backfill, diurnal_profile


def test_backfill_counts_and_non_collision(conn: sqlite3.Connection) -> None:
    dmas = [
        r["dma_id"]
        for r in conn.execute("SELECT dma_id FROM dma_master ORDER BY dma_id").fetchall()
    ]
    for dma_id in dmas:
        syn_rows = conn.execute(
            """
            SELECT ts, night_flow_kl_h, inflow_kl, metered_consumption_kl, source, is_synthetic
            FROM dma_metrics
            WHERE dma_id = ? AND source = 'synthetic_backfill'
            """,
            (dma_id,),
        ).fetchall()
        assert len(syn_rows) >= 28
        for r in syn_rows:
            assert r["is_synthetic"] == 1
            assert r["source"] == "synthetic_backfill"
            assert r["night_flow_kl_h"] * 24.0 < r["inflow_kl"]
            assert r["inflow_kl"] > r["metered_consumption_kl"]

        starter_dates = {
            r["ts"][:10]
            for r in conn.execute(
                "SELECT ts FROM dma_metrics WHERE dma_id = ? AND source = 'starter'",
                (dma_id,),
            ).fetchall()
        }
        syn_dates = {r["ts"][:10] for r in syn_rows}
        assert starter_dates.isdisjoint(syn_dates)

        anchor_nf = conn.execute(
            """
            SELECT night_flow_kl_h FROM dma_metrics
            WHERE dma_id = ? AND source = 'starter'
            ORDER BY ts ASC LIMIT 1
            """,
            (dma_id,),
        ).fetchone()["night_flow_kl_h"]
        syn_median = statistics.median([float(r["night_flow_kl_h"]) for r in syn_rows])
        assert abs(syn_median - anchor_nf) / anchor_nf <= 0.05


def test_starter_rows_unmodified(conn: sqlite3.Connection, data_pack: Path) -> None:
    db_rows = {
        (r["dma_id"], r["ts"]): r
        for r in conn.execute(
            "SELECT * FROM dma_metrics WHERE source = 'starter'"
        ).fetchall()
    }
    with (data_pack / "samples" / "dma_metrics.csv").open(
        "r", encoding="utf-8-sig", newline=""
    ) as fh:
        csv_rows = list(csv.DictReader(fh))

    assert len(db_rows) == len(csv_rows)
    for raw in csv_rows:
        r = db_rows[(raw["dma_id"], raw["ts"])]
        assert r["is_synthetic"] == 0
        assert float(r["metered_consumption_kl"]) == float(raw["metered_consumption_kl"])
        assert float(r["night_flow_kl_h"]) == float(raw["night_flow_kl_h"])
        assert float(r["inflow_kl"]) == float(raw["inflow_kl"])
        assert json.loads(r["data_quality_flags"]) == raw["data_quality_flags"].split("|")


def test_backfill_idempotent(conn: sqlite3.Connection) -> None:
    before = [
        tuple(r)
        for r in conn.execute(
            """
            SELECT dma_id, ts, metered_consumption_kl, night_flow_kl_h, inflow_kl, data_quality_flags
            FROM dma_metrics WHERE source = 'synthetic_backfill'
            ORDER BY dma_id, ts
            """
        ).fetchall()
    ]
    counts = backfill(conn)
    assert sum(counts.values()) == len(before)
    after = [
        tuple(r)
        for r in conn.execute(
            """
            SELECT dma_id, ts, metered_consumption_kl, night_flow_kl_h, inflow_kl, data_quality_flags
            FROM dma_metrics WHERE source = 'synthetic_backfill'
            ORDER BY dma_id, ts
            """
        ).fetchall()
    ]
    assert before == after


def test_diurnal_profile_invariants() -> None:
    inflow = 735.0
    nf = 18.2
    prof = diurnal_profile(inflow, nf)
    assert len(prof) == 24
    assert abs(min(prof) - nf) < 1e-3
    assert abs(sum(prof) - inflow) / inflow <= 0.005
