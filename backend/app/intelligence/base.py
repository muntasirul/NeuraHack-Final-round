from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import math
from typing import Any


def parse_utc(ts: str) -> datetime:
    """Parse an ISO-8601 UTC timestamp string into an aware datetime."""
    normalized = ts[:-1] + "+00:00" if ts.endswith("Z") else ts
    return datetime.fromisoformat(normalized).astimezone(timezone.utc)


def hours_between(earlier_ts: str, later_ts: str) -> float:
    """Return elapsed hours from earlier_ts to later_ts."""
    delta = parse_utc(later_ts) - parse_utc(earlier_ts)
    return delta.total_seconds() / 3600.0


def minutes_between(earlier_ts: str, later_ts: str) -> float:
    """Return elapsed minutes from earlier_ts to later_ts."""
    delta = parse_utc(later_ts) - parse_utc(earlier_ts)
    return delta.total_seconds() / 60.0


def clip01(value: float) -> float:
    """Clamp a float to [0.0, 1.0]."""
    if value < 0.0:
        return 0.0
    if value > 1.0:
        return 1.0
    return float(value)


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in meters between two WGS84 coordinates."""
    r = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlmb / 2.0) ** 2
    )
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


@dataclass
class RoleOutput:
    """Standard output emitted by each intelligence role for a single DMA."""

    role: str
    dma_id: str
    score: float
    confidence: float
    status: str = "ok"  # "ok" | "degraded" | "down"
    latency_ms: float = 0.0
    features: dict[str, Any] = field(default_factory=dict)
    evidence: list[dict[str, Any]] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "role": self.role,
            "dma_id": self.dma_id,
            "score": round(float(self.score), 4),
            "confidence": round(float(self.confidence), 4),
            "status": self.status,
            "latency_ms": round(float(self.latency_ms), 3),
            "features": self.features,
            "evidence": self.evidence,
            "flags": self.flags,
        }
