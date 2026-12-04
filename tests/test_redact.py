from __future__ import annotations

import re

from app.observability.redact import redact_obj, redact_text


def test_redact_text_masks_phones_and_email() -> None:
    raw = "call 01712345678 or +8801812345678, a@b.com"
    masked = redact_text(raw)
    assert "@" not in masked
    assert not re.search(r"\d{9,}", masked)
    assert "[PHONE]" in masked
    assert "[EMAIL]" in masked


def test_redact_obj_masks_sensitive_keys_and_nested_text() -> None:
    masked = redact_obj({"phone": "x", "text": "01712345678"})
    assert masked["phone"] == "[REDACTED]"
    assert masked["text"] == "[PHONE]"
