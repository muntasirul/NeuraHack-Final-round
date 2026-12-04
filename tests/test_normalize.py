from __future__ import annotations

import pytest

from app.ingest.normalize import coerce_null, parse_flags, parse_ts_strict


def test_parse_flags_variants() -> None:
    assert parse_flags("ok") == ["ok"]
    assert parse_flags("stale|estimated") == ["stale", "estimated"]
    assert parse_flags(["stale", "estimated"]) == ["stale", "estimated"]
    assert parse_flags(["STALE", "estimated", "stale"]) == ["stale", "estimated"]


def test_parse_flags_empty_raises() -> None:
    with pytest.raises(ValueError):
        parse_flags("")
    with pytest.raises(ValueError):
        parse_flags([])


def test_coerce_null() -> None:
    assert coerce_null("null") is None
    assert coerce_null("NULL") is None
    assert coerce_null("  ") is None
    assert coerce_null("") is None
    assert coerce_null("none") is None
    assert coerce_null("ok") == "ok"


def test_parse_ts_strict_valid() -> None:
    assert parse_ts_strict("2025-12-01T18:00:00Z") == "2025-12-01T18:00:00Z"
    assert parse_ts_strict("2025-12-02T00:00:00+06:00") == "2025-12-01T18:00:00Z"


def test_parse_ts_strict_invalid() -> None:
    for bad in ("2025-12-01", "not-a-timestamp", "2025-13-01T00:00:00Z"):
        with pytest.raises(ValueError):
            parse_ts_strict(bad)
