from __future__ import annotations

from pathlib import Path
import sqlite3

from app.ingest.loaders import ingest_metrics_file


def test_invalid_ingest_rejects_and_logs(
    conn: sqlite3.Connection, data_pack: Path
) -> None:
    before_metrics = conn.execute("SELECT COUNT(*) FROM dma_metrics").fetchone()[0]
    result = ingest_metrics_file(
        conn, data_pack / "samples" / "invalid_ingest.csv", source="api"
    )
    after_metrics = conn.execute("SELECT COUNT(*) FROM dma_metrics").fetchone()[0]

    assert result["accepted"] == 0
    assert result["rejected"] == 6
    assert after_metrics == before_metrics

    q_rows = conn.execute(
        "SELECT row_number, reasons FROM quarantine ORDER BY row_number ASC"
    ).fetchall()
    assert len(q_rows) == 6

    expected = {
        1: "below_minimum:metered_consumption_kl",
        2: "invalid_timestamp:ts",
        3: "unknown_dma:DMA-XXX-999",
        4: "invalid_enum:data_quality_flags",
        5: "invalid_number:metered_consumption_kl",
        6: "missing_required:dma_id",
    }
    for row in q_rows:
        rn = int(row["row_number"])
        reasons_text = str(row["reasons"])
        assert expected[rn] in reasons_text
