from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any

from app.observability.logging import get_logger
from app.observability.redact import redact_obj

_LOGGER = get_logger("app.ingest.quarantine")


def record(
    conn: sqlite3.Connection,
    source_file: str,
    row_number: int,
    entity: str,
    reasons: list[str],
    raw: dict[str, Any],
    ingested_at: str | None = None,
) -> None:
    """Persist a rejected row in quarantine with PII redacted and log a warning."""
    ts = ingested_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    redacted = redact_obj(raw)
    try:
        conn.execute(
            """
            INSERT INTO quarantine(
                ingested_at, source_file, row_number, entity, reasons, raw_redacted
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                ts,
                str(source_file),
                int(row_number),
                str(entity),
                json.dumps(reasons, ensure_ascii=False),
                json.dumps(redacted, ensure_ascii=False),
            ),
        )
        conn.commit()
    except Exception as exc:
        _LOGGER.error(
            "quarantine_write_failed",
            extra={
                "event": "quarantine_write_failed",
                "source_file": str(source_file),
                "row_number": int(row_number),
                "error": str(exc),
            },
        )
        return

    _LOGGER.warning(
        "ingest_rejected",
        extra={
            "event": "ingest_rejected",
            "source_file": str(source_file),
            "row_number": int(row_number),
            "entity": entity,
            "reasons": reasons,
            "raw_redacted": redacted,
        },
    )
