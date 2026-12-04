from __future__ import annotations

import csv
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import DATA_PACK_DIR, DEFAULT_AS_OF
from app.ingest import quarantine
from app.ingest.normalize import normalize_text
from app.ingest.validators import validate_row
from app.observability.logging import get_logger

_LOGGER = get_logger("app.ingest.loaders")


def _utc_now_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _known_dmas_from_db(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute("SELECT dma_id FROM dma_master").fetchall()
    return {str(r["dma_id"]) for r in rows}


def _is_point_in_time(ts: str) -> int:
    return 0 if ts[11:19] == "00:00:00" else 1


def _insert_clean_row(
    conn: sqlite3.Connection,
    entity: str,
    clean: dict[str, Any],
    source: str,
    ingested_at: str,
    is_synthetic: int = 0,
) -> None:
    if entity == "dma_master":
        conn.execute(
            """
            INSERT INTO dma_master(
                dma_id, name, zone_code, centroid_lat, centroid_lon,
                population_est, pipe_km_est, parent_dma_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                clean["dma_id"],
                clean["name"],
                clean["zone_code"],
                clean["centroid_lat"],
                clean["centroid_lon"],
                clean.get("population_est"),
                clean.get("pipe_km_est"),
                clean.get("parent_dma_id"),
            ),
        )
    elif entity == "dma_metrics":
        conn.execute(
            """
            INSERT INTO dma_metrics(
                dma_id, ts, metered_consumption_kl, night_flow_kl_h, inflow_kl,
                data_quality_flags, source, is_synthetic, is_point_in_time, ingested_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                clean["dma_id"],
                clean["ts"],
                clean["metered_consumption_kl"],
                clean["night_flow_kl_h"],
                clean.get("inflow_kl"),
                json.dumps(clean["data_quality_flags"], ensure_ascii=False),
                source,
                is_synthetic,
                _is_point_in_time(clean["ts"]),
                ingested_at,
            ),
        )
    elif entity == "citizen_reports":
        conn.execute(
            """
            INSERT INTO citizen_reports(
                report_id, ts, channel, text, language_tag, landmark,
                dma_id_hint, lat, lon, duplicate_of, source, ingested_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                clean["report_id"],
                clean["ts"],
                clean["channel"],
                clean["text"],
                clean["language"],
                clean.get("landmark"),
                clean.get("dma_id_hint"),
                clean.get("lat"),
                clean.get("lon"),
                clean.get("duplicate_of"),
                source,
                ingested_at,
            ),
        )
    elif entity == "work_orders":
        conn.execute(
            """
            INSERT INTO work_orders(
                wo_id, dma_id, opened_at, type, status, priority_hint,
                sla_hours_remaining, assignee_role, closed_at, resolution_code,
                notes, source, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                clean["wo_id"],
                clean["dma_id"],
                clean["opened_at"],
                clean["type"],
                clean["status"],
                clean.get("priority_hint"),
                clean.get("sla_hours_remaining"),
                clean.get("assignee_role"),
                clean.get("closed_at"),
                clean.get("resolution_code"),
                clean.get("notes"),
                source,
                ingested_at,
            ),
        )
    elif entity == "pressure_events":
        conn.execute(
            """
            INSERT INTO pressure_events(
                event_id, dma_id, ts_start, ts_end, severity,
                pressure_kpa, sensor_id, feed_status, source
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                clean["event_id"],
                clean["dma_id"],
                clean["ts_start"],
                clean.get("ts_end"),
                clean["severity"],
                clean["pressure_kpa"],
                clean.get("sensor_id"),
                clean.get("feed_status"),
                source,
            ),
        )
    elif entity == "critical_sites":
        conn.execute(
            """
            INSERT INTO critical_sites(
                site_id, name, site_type, dma_id, lat, lon
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                clean["site_id"],
                clean["name"],
                clean["site_type"],
                clean["dma_id"],
                clean["lat"],
                clean["lon"],
            ),
        )
    elif entity == "crews":
        conn.execute(
            """
            INSERT INTO crews(
                crew_id, crew_name, crew_type, assignee_role, shift,
                shift_start, shift_end, status, base_zone_code, max_jobs_per_shift
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                clean["crew_id"],
                clean["crew_name"],
                clean["crew_type"],
                clean.get("assignee_role"),
                clean["shift"],
                clean["shift_start"],
                clean["shift_end"],
                clean["status"],
                clean.get("base_zone_code"),
                clean["max_jobs_per_shift"],
            ),
        )
    elif entity == "landmark_gazetteer":
        aliases = [
            normalize_text(tok)
            for tok in str(clean["aliases"]).split("|")
            if tok.strip()
        ]
        conn.execute(
            """
            INSERT INTO landmark_gazetteer(
                landmark_id, landmark, aliases, dma_id, lat, lon
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                clean["landmark_id"],
                clean["landmark"],
                json.dumps(aliases, ensure_ascii=False),
                clean["dma_id"],
                clean["lat"],
                clean["lon"],
            ),
        )
    else:
        raise ValueError(f"Unsupported entity for DB insert: {entity}")


def load_csv(
    conn: sqlite3.Connection,
    path: Path | str,
    entity: str,
    source: str,
    known_dmas: set[str] | None = None,
    table: str | None = None,
    schemas_dir: Path | None = None,
    is_synthetic: int = 0,
) -> dict[str, Any]:
    """Validate and ingest a CSV file row by row, quarantining invalid records."""
    csv_path = Path(path)
    accepted = 0
    rejected = 0
    reasons_by_row: dict[int, list[str]] = {}
    ingested_at = _utc_now_str()

    with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        for row_number, raw in enumerate(reader, start=1):
            clean, reasons, warnings = validate_row(
                entity,
                raw,
                known_dmas=known_dmas,
                schemas_dir=schemas_dir,
            )
            if clean is None:
                rejected += 1
                reasons_by_row[row_number] = reasons
                quarantine.record(
                    conn,
                    source_file=csv_path.name,
                    row_number=row_number,
                    entity=entity,
                    reasons=reasons,
                    raw=dict(raw),
                    ingested_at=ingested_at,
                )
                continue

            if warnings:
                _LOGGER.info(
                    "ingest_warnings",
                    extra={
                        "event": "ingest_warnings",
                        "source_file": csv_path.name,
                        "row_number": row_number,
                        "entity": entity,
                        "warnings": warnings,
                    },
                )

            try:
                _insert_clean_row(
                    conn,
                    entity=entity,
                    clean=clean,
                    source=source,
                    ingested_at=ingested_at,
                    is_synthetic=is_synthetic,
                )
                accepted += 1
            except sqlite3.IntegrityError:
                pk_val = (
                    clean.get("dma_id")
                    or clean.get("report_id")
                    or clean.get("wo_id")
                    or clean.get("event_id")
                    or clean.get("site_id")
                    or clean.get("crew_id")
                    or clean.get("landmark_id")
                    or "unknown"
                )
                dup_reason = [f"duplicate_key:{pk_val}"]
                rejected += 1
                reasons_by_row[row_number] = dup_reason
                quarantine.record(
                    conn,
                    source_file=csv_path.name,
                    row_number=row_number,
                    entity=entity,
                    reasons=dup_reason,
                    raw=dict(raw),
                    ingested_at=ingested_at,
                )

    conn.commit()
    return {
        "accepted": accepted,
        "rejected": rejected,
        "reasons_by_row": reasons_by_row,
    }


def _load_boundaries(conn: sqlite3.Connection, geojson_path: Path) -> dict[str, int]:
    real_count = 0
    synthetic_count = 0
    seen_dmas: set[str] = set()

    if geojson_path.exists():
        with geojson_path.open("r", encoding="utf-8") as fh:
            fc = json.load(fh)
        for feat in fc.get("features", []):
            props = feat.get("properties", {})
            dma_id = props.get("dma_id")
            name = props.get("name", dma_id)
            geometry = feat.get("geometry")
            if dma_id and geometry:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO dma_boundaries(dma_id, name, geometry, is_synthetic)
                    VALUES (?, ?, ?, 0)
                    """,
                    (
                        str(dma_id),
                        normalize_text(str(name)),
                        json.dumps(geometry),
                    ),
                )
                seen_dmas.add(str(dma_id))
                real_count += 1

    dmas = conn.execute(
        "SELECT dma_id, name, centroid_lat, centroid_lon FROM dma_master ORDER BY dma_id"
    ).fetchall()
    delta = 0.0025
    for row in dmas:
        dma_id = str(row["dma_id"])
        if dma_id in seen_dmas:
            continue
        lat = float(row["centroid_lat"])
        lon = float(row["centroid_lon"])
        square = {
            "type": "Polygon",
            "coordinates": [
                [
                    [round(lon - delta, 6), round(lat - delta, 6)],
                    [round(lon + delta, 6), round(lat - delta, 6)],
                    [round(lon + delta, 6), round(lat + delta, 6)],
                    [round(lon - delta, 6), round(lat + delta, 6)],
                    [round(lon - delta, 6), round(lat - delta, 6)],
                ]
            ],
        }
        conn.execute(
            """
            INSERT OR REPLACE INTO dma_boundaries(dma_id, name, geometry, is_synthetic)
            VALUES (?, ?, ?, 1)
            """,
            (dma_id, str(row["name"]), json.dumps(square)),
        )
        synthetic_count += 1

    conn.commit()
    return {"real": real_count, "synthetic": synthetic_count}


def _seed_sensor_status(conn: sqlite3.Connection) -> int:
    rows = conn.execute(
        """
        SELECT DISTINCT sensor_id, dma_id, COALESCE(feed_status, 'live') AS feed_status
        FROM pressure_events
        WHERE sensor_id IS NOT NULL
        """
    ).fetchall()
    count = 0
    for row in rows:
        conn.execute(
            """
            INSERT OR REPLACE INTO sensor_status(
                sensor_id, dma_id, feed_status, last_live_at, updated_at, source
            ) VALUES (?, ?, ?, ?, ?, 'starter')
            """,
            (
                row["sensor_id"],
                row["dma_id"],
                row["feed_status"],
                DEFAULT_AS_OF,
                DEFAULT_AS_OF,
            ),
        )
        count += 1
    conn.commit()
    return count


def load_baseline(
    conn: sqlite3.Connection,
    data_pack_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Load all 8 baseline CSV files, DMA boundaries, and initial sensor status."""
    pack_dir = Path(data_pack_dir or DATA_PACK_DIR)
    samples_dir = pack_dir / "samples"
    schemas_dir = pack_dir / "schemas"

    summary: dict[str, Any] = {}

    summary["dma_master"] = load_csv(
        conn,
        samples_dir / "dma_master.csv",
        entity="dma_master",
        source="starter",
        known_dmas=None,
        table="dma_master",
        schemas_dir=schemas_dir,
    )
    known_dmas = _known_dmas_from_db(conn)

    baseline_specs = [
        ("dma_metrics", "dma_metrics.csv", "dma_metrics"),
        ("citizen_reports", "citizen_reports.csv", "citizen_reports"),
        ("work_orders", "work_orders.csv", "work_orders"),
        ("pressure_events", "pressure_events.csv", "pressure_events"),
        ("critical_sites", "critical_sites.csv", "critical_sites"),
        ("crews", "crews.csv", "crews"),
        ("landmark_gazetteer", "landmark_gazetteer.csv", "landmark_gazetteer"),
    ]
    for entity, filename, table in baseline_specs:
        summary[entity] = load_csv(
            conn,
            samples_dir / filename,
            entity=entity,
            source="starter",
            known_dmas=known_dmas,
            table=table,
            schemas_dir=schemas_dir,
        )

    summary["dma_boundaries"] = _load_boundaries(
        conn, samples_dir / "dma_boundaries.geojson"
    )
    summary["sensor_status"] = {"seeded": _seed_sensor_status(conn)}
    return summary


def ingest_metrics_file(
    conn: sqlite3.Connection,
    path: Path | str,
    source: str = "api",
    schemas_dir: Path | None = None,
) -> dict[str, Any]:
    """Ingest a metrics CSV (e.g., overlay or invalid_ingest) without raising on bad rows."""
    known_dmas = _known_dmas_from_db(conn)
    return load_csv(
        conn,
        path=path,
        entity="dma_metrics",
        source=source,
        known_dmas=known_dmas,
        table="dma_metrics",
        schemas_dir=schemas_dir,
    )
