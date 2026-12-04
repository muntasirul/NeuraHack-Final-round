from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import BACKFILL_DAYS, BACKFILL_SEED, DATA_PACK_DIR, DB_PATH  # noqa: E402
from app.db import connect, init_db, reset_db  # noqa: E402
from app.history.backfill import backfill  # noqa: E402
from app.ingest.loaders import ingest_metrics_file, load_baseline  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Load Data_Pack baseline, extend 28-day history, and optionally test invalid ingest."
    )
    parser.add_argument(
        "--db",
        default=str(DB_PATH),
        help="Path to SQLite database file.",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Delete existing database before loading.",
    )
    parser.add_argument(
        "--invalid",
        default=None,
        help="Optional CSV path (e.g. Data_Pack/samples/invalid_ingest.csv) to run through metrics ingest.",
    )
    parser.add_argument(
        "--no-backfill",
        action="store_true",
        help="Skip 28-day synthetic history backfill.",
    )
    args = parser.parse_args()

    db_path = Path(args.db)
    if args.reset:
        conn = reset_db(db_path)
    else:
        conn = connect(db_path)
        init_db(conn)

    try:
        baseline = load_baseline(conn, DATA_PACK_DIR)
        backfill_counts: dict[str, int] = {}
        if not args.no_backfill:
            backfill_counts = backfill(conn, days=BACKFILL_DAYS, seed=BACKFILL_SEED)

        invalid_summary: dict[str, Any] | None = None
        if args.invalid:
            invalid_summary = ingest_metrics_file(conn, Path(args.invalid), source="api")

        quarantine_count = conn.execute(
            "SELECT COUNT(*) AS cnt FROM quarantine"
        ).fetchone()["cnt"]
        starter_metrics = conn.execute(
            "SELECT COUNT(*) AS cnt FROM dma_metrics WHERE source = 'starter'"
        ).fetchone()["cnt"]
        synthetic_metrics = conn.execute(
            "SELECT COUNT(*) AS cnt FROM dma_metrics WHERE source = 'synthetic_backfill'"
        ).fetchone()["cnt"]

        output = {
            "db_path": str(db_path),
            "baseline": baseline,
            "backfill_per_dma": backfill_counts,
            "totals": {
                "dma_master": conn.execute("SELECT COUNT(*) FROM dma_master").fetchone()[0],
                "starter_metrics": starter_metrics,
                "synthetic_metrics": synthetic_metrics,
                "citizen_reports": conn.execute("SELECT COUNT(*) FROM citizen_reports").fetchone()[0],
                "work_orders": conn.execute("SELECT COUNT(*) FROM work_orders").fetchone()[0],
                "pressure_events": conn.execute("SELECT COUNT(*) FROM pressure_events").fetchone()[0],
                "critical_sites": conn.execute("SELECT COUNT(*) FROM critical_sites").fetchone()[0],
                "crews": conn.execute("SELECT COUNT(*) FROM crews").fetchone()[0],
                "landmark_gazetteer": conn.execute("SELECT COUNT(*) FROM landmark_gazetteer").fetchone()[0],
                "dma_boundaries": conn.execute("SELECT COUNT(*) FROM dma_boundaries").fetchone()[0],
                "quarantine": quarantine_count,
            },
            "invalid_ingest": invalid_summary,
        }
        print(json.dumps(output, indent=2, ensure_ascii=False))
    finally:
        conn.close()


if __name__ == "__main__":
    main()
