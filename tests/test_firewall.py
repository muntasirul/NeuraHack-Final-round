from __future__ import annotations

import csv
from pathlib import Path
import sqlite3

from app.ingest.validators import validate_row


def test_no_table_has_ground_truth_column(conn: sqlite3.Connection) -> None:
    tables = [
        r["name"]
        for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
    ]
    for tbl in tables:
        cols = [
            str(c["name"]).lower()
            for c in conn.execute(f"PRAGMA table_info({tbl})").fetchall()
        ]
        for col in cols:
            assert "ground_truth" not in col


def test_ground_truth_only_in_normalize_module() -> None:
    app_dir = Path(__file__).resolve().parents[1] / "backend" / "app"
    hits: list[str] = []
    for py_file in app_dir.rglob("*.py"):
        content = py_file.read_text(encoding="utf-8")
        if "ground_truth" in content:
            hits.append(py_file.relative_to(app_dir).as_posix())
    assert hits == ["ingest/normalize.py"]


def test_clean_validated_row_strips_firewall_fields(data_pack: Path) -> None:
    known_dmas = {"DMA-GUL-014", "DMA-DHN-003", "DMA-MDP-007"}
    with (data_pack / "samples" / "dma_metrics.csv").open(
        "r", encoding="utf-8-sig", newline=""
    ) as fh:
        for raw in csv.DictReader(fh):
            if raw["dma_id"] not in known_dmas:
                continue
            clean, reasons, _ = validate_row("dma_metrics", raw, known_dmas=known_dmas)
            assert reasons == []
            assert clean is not None
            assert "ground_truth_tag" not in clean
            assert "notes_for_team_validation" not in clean
