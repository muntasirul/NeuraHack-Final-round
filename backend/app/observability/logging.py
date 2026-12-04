from __future__ import annotations

from collections import deque
import json
import logging
import sys
import threading
from datetime import datetime, timezone
from typing import Any

from app.observability.redact import redact_obj

_LOG_BUFFER_LOCK = threading.Lock()
_LOG_BUFFER: deque[dict[str, Any]] = deque(maxlen=200)


def get_recent_logs(limit: int = 100) -> list[dict[str, Any]]:
    """Return up to `limit` most recent redacted structured log entries (newest first)."""
    with _LOG_BUFFER_LOCK:
        items = list(_LOG_BUFFER)
    items.reverse()
    return items[: max(1, min(limit, 200))]


def clear_log_buffer() -> None:
    """Clear the in-memory structured log ring buffer."""
    with _LOG_BUFFER_LOCK:
        _LOG_BUFFER.clear()

_STANDARD_RECORD_ATTRS = frozenset(
    {
        "args",
        "asctime",
        "created",
        "exc_info",
        "exc_text",
        "filename",
        "funcName",
        "levelname",
        "levelno",
        "lineno",
        "module",
        "msecs",
        "message",
        "msg",
        "name",
        "pathname",
        "process",
        "processName",
        "relativeCreated",
        "stack_info",
        "thread",
        "threadName",
        "taskName",
    }
)


class JsonFormatter(logging.Formatter):
    """Structured single-line JSON log formatter with automatic PII redaction."""

    def format(self, record: logging.LogRecord) -> str:
        ts = datetime.fromtimestamp(record.created, tz=timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
        payload: dict[str, Any] = {
            "ts": ts,
            "level": record.levelname,
            "logger": record.name,
            "event": getattr(record, "event", record.getMessage()),
        }
        if hasattr(record, "event") and record.msg:
            msg = record.getMessage()
            if msg and msg != payload["event"]:
                payload["message"] = msg

        for key, value in record.__dict__.items():
            if key not in _STANDARD_RECORD_ATTRS and key != "event":
                payload[key] = value

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)

        safe_payload = redact_obj(payload)
        with _LOG_BUFFER_LOCK:
            _LOG_BUFFER.append(safe_payload)
        return json.dumps(safe_payload, ensure_ascii=False)


def get_logger(name: str, level: int = logging.INFO) -> logging.Logger:
    """Return a logger configured with stdout JSON formatting."""
    logger = logging.getLogger(name)
    logger.setLevel(level)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
        logger.propagate = False
    return logger
