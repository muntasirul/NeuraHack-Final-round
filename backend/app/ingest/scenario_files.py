from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from app.ingest.normalize import parse_flags, parse_ts_strict
from app.ingest.schemas import get_entity_schema
from app.ingest.validators import validate_row


def parse_metric_overlay(
    path: Path | str,
    known_dmas: set[str] | frozenset[str] | None = None,
    schemas_dir: Path | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Parse and validate a scenario metric overlay CSV without writing to DB."""
    csv_path = Path(path)
    accepted: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []

    with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        for row_number, raw in enumerate(reader, start=1):
            clean, reasons, warnings = validate_row(
                "dma_metrics",
                raw,
                known_dmas=known_dmas,
                schemas_dir=schemas_dir,
            )
            if clean is None:
                rejected.append(
                    {
                        "row_number": row_number,
                        "reasons": reasons,
                        "raw": dict(raw),
                    }
                )
            else:
                clean["is_point_in_time"] = clean["ts"][11:19] != "00:00:00"
                clean["_warnings"] = warnings
                accepted.append(clean)

    return accepted, rejected


def parse_pressure_feed_status(
    path: Path | str,
    known_dmas: set[str] | frozenset[str] | None = None,
    schemas_dir: Path | None = None,
) -> dict[str, Any]:
    """Parse and validate Scenario C pressure_feed_status.json."""
    json_path = Path(path)
    with json_path.open("r", encoding="utf-8") as fh:
        payload = json.load(fh)

    schema = get_entity_schema("pressure_feed_status", schemas_dir=schemas_dir)
    errors = list(schema.validator.iter_errors(payload))
    if errors:
        msgs = [f"{list(e.path)}: {e.message}" for e in errors]
        raise ValueError(f"Invalid pressure_feed_status payload: {msgs}")

    sensors: list[dict[str, Any]] = []
    for sensor in payload["sensors"]:
        dma_id = sensor["dma_id"]
        if known_dmas is not None and dma_id not in known_dmas:
            raise ValueError(f"Unknown dma_id in sensor status: {dma_id}")
        sensors.append(
            {
                "sensor_id": str(sensor["sensor_id"]).strip(),
                "dma_id": dma_id,
                "feed_status": sensor["feed_status"],
                "last_live_at": parse_ts_strict(sensor["last_live_at"]),
            }
        )

    overlays: list[dict[str, Any]] = []
    for overlay in payload["dma_metric_overlay"]:
        dma_id = overlay["dma_id"]
        if known_dmas is not None and dma_id not in known_dmas:
            raise ValueError(f"Unknown dma_id in dma_metric_overlay: {dma_id}")
        overlays.append(
            {
                "dma_id": dma_id,
                "ts": parse_ts_strict(overlay["ts"]),
                "data_quality_flags": parse_flags(overlay["data_quality_flags"]),
            }
        )

    return {
        "global_ingest_status": payload["global_ingest_status"],
        "sensors": sensors,
        "dma_metric_overlay": overlays,
    }


def parse_work_order_update(
    path: Path | str,
    schemas_dir: Path | None = None,
) -> dict[str, Any]:
    """Parse and validate Scenario E work_order_update.json."""
    json_path = Path(path)
    with json_path.open("r", encoding="utf-8") as fh:
        payload = json.load(fh)

    schema = get_entity_schema("work_order_update", schemas_dir=schemas_dir)
    errors = list(schema.validator.iter_errors(payload))
    if errors:
        msgs = [f"{list(e.path)}: {e.message}" for e in errors]
        raise ValueError(f"Invalid work_order_update payload: {msgs}")

    result = dict(payload)
    if result.get("closed_at") is not None:
        result["closed_at"] = parse_ts_strict(result["closed_at"])
    return result
