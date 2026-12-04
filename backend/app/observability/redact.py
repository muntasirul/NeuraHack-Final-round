from __future__ import annotations

import re
from typing import Any

_BD_PHONE_RE = re.compile(r"(?:\+?880|0)1[3-9]\d{8}\b")
_LONG_DIGITS_RE = re.compile(r"\d{9,}")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

SENSITIVE_KEYS = frozenset(
    {"name", "reporter", "reporter_name", "phone", "mobile", "email", "contact"}
)


def redact_text(value: str) -> str:
    """Mask Bangladesh phone numbers, long numeric IDs, and email addresses in text."""
    text = _BD_PHONE_RE.sub("[PHONE]", value)
    text = _EMAIL_RE.sub("[EMAIL]", text)
    text = _LONG_DIGITS_RE.sub("[NUMBER]", text)
    return text


def redact_obj(obj: Any, allow_keys: set[str] | frozenset[str] | None = None) -> Any:
    """Recursively redact sensitive keys and PII patterns in arbitrary structures."""
    allowed = {k.lower() for k in allow_keys} if allow_keys else set()

    if isinstance(obj, dict):
        cleaned: dict[Any, Any] = {}
        for k, v in obj.items():
            key_lower = str(k).lower()
            if key_lower in SENSITIVE_KEYS and key_lower not in allowed:
                cleaned[k] = "[REDACTED]"
            else:
                cleaned[k] = redact_obj(v, allow_keys=allow_keys)
        return cleaned

    if isinstance(obj, list):
        return [redact_obj(item, allow_keys=allow_keys) for item in obj]

    if isinstance(obj, tuple):
        return [redact_obj(item, allow_keys=allow_keys) for item in obj]

    if isinstance(obj, str):
        return redact_text(obj)

    return obj
