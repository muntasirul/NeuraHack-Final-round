from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone
from typing import Any

FIREWALL_FIELDS = frozenset({"ground_truth_tag", "notes_for_team_validation"})

_TS_STRICT_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})$"
)
_WHITESPACE_RE = re.compile(r"\s+")


def coerce_null(value: Any) -> Any:
    """Convert empty strings and literal null/none tokens to None."""
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        if stripped == "" or stripped.lower() in {"null", "none"}:
            return None
        return stripped
    return value


def parse_flags(value: Any) -> list[str]:
    """Normalize data_quality_flags from a pipe-delimited string or JSON array."""
    if value is None:
        raise ValueError("data_quality_flags is missing")

    if isinstance(value, str):
        raw_items = value.split("|")
    elif isinstance(value, list):
        raw_items = [str(item) if item is not None else "" for item in value]
    else:
        raise ValueError("data_quality_flags must be a string or list")

    seen: set[str] = set()
    flags: list[str] = []
    for item in raw_items:
        token = item.strip().lower()
        if token and token not in seen:
            seen.add(token)
            flags.append(token)

    if not flags:
        raise ValueError("data_quality_flags must contain at least one flag")
    return flags


def parse_ts_strict(value: Any) -> str:
    """Parse an ISO-8601 UTC/offset timestamp strictly and normalize to ...Z."""
    if not isinstance(value, str):
        raise ValueError("timestamp must be a string")
    raw = value.strip()
    if not _TS_STRICT_RE.match(raw):
        raise ValueError(f"invalid timestamp format: {value!r}")

    normalized = raw[:-1] + "+00:00" if raw.endswith("Z") else raw
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        raise ValueError(f"timestamp missing timezone offset: {value!r}")
    utc_dt = dt.astimezone(timezone.utc)
    return utc_dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def normalize_text(value: str) -> str:
    """Apply Unicode NFC normalization and collapse whitespace without altering script."""
    nfc = unicodedata.normalize("NFC", value)
    return _WHITESPACE_RE.sub(" ", nfc).strip()
