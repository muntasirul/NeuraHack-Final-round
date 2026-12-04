from __future__ import annotations

from collections import deque
import threading
from typing import Any

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)

REGISTRY = CollectorRegistry()

HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total HTTP requests served",
    ["method", "path", "status"],
    registry=REGISTRY,
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "http_request_duration_seconds",
    "HTTP request duration in seconds",
    ["method", "path"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
    registry=REGISTRY,
)

INGEST_REJECTIONS_TOTAL = Counter(
    "ingest_rejections_total",
    "Total invalid ingest rows quarantined",
    ["entity"],
    registry=REGISTRY,
)

DEGRADED_DMAS = Gauge(
    "degraded_dmas",
    "Current number of DMAs in degraded stale/offline telemetry mode",
    registry=REGISTRY,
)

FALLBACK_TRIGGERS_TOTAL = Counter(
    "fallback_triggers_total",
    "Total times deterministic fallback ranker was triggered",
    registry=REGISTRY,
)

ROLE_LATENCY_SECONDS = Gauge(
    "role_latency_seconds",
    "Latest observed execution latency per intelligence role in seconds",
    ["role"],
    registry=REGISTRY,
)

ROLE_UP = Gauge(
    "role_up",
    "Whether an intelligence role is enabled/up (1) or down (0)",
    ["role"],
    registry=REGISTRY,
)

FUSION_POLICY_EVENTS_TOTAL = Counter(
    "fusion_policy_events_total",
    "Total fusion policy interventions triggered",
    ["policy"],
    registry=REGISTRY,
)

CASE_TRANSITIONS_TOTAL = Counter(
    "case_transitions_total",
    "Total operator case workflow transitions",
    ["action"],
    registry=REGISTRY,
)

_LOCK = threading.Lock()
_REQ_LATENCIES_MS: deque[float] = deque(maxlen=500)
_LAST_ROLE_LATENCIES_MS: dict[str, float] = {
    "temporal": 0.0,
    "hydraulic": 0.0,
    "citizen_nlp": 0.0,
    "impact_ranker": 0.0,
    "explainer": 0.0,
}
_LAST_ROLE_STATUS: dict[str, int] = {
    "temporal": 1,
    "hydraulic": 1,
    "citizen_nlp": 1,
    "impact_ranker": 1,
    "explainer": 1,
}
_TOTAL_REQUESTS = 0
_TOTAL_ERRORS = 0
_TOTAL_REJECTIONS = 0
_TOTAL_FALLBACKS = 0
_LAST_DEGRADED_DMAS = 0


def record_http_request(
    method: str, path: str, status: int, duration_seconds: float
) -> None:
    global _TOTAL_REQUESTS, _TOTAL_ERRORS
    HTTP_REQUESTS_TOTAL.labels(method=method, path=path, status=str(status)).inc()
    HTTP_REQUEST_DURATION_SECONDS.labels(method=method, path=path).observe(
        duration_seconds
    )
    with _LOCK:
        _TOTAL_REQUESTS += 1
        if status >= 500:
            _TOTAL_ERRORS += 1
        _REQ_LATENCIES_MS.append(duration_seconds * 1000.0)


def record_ingest_rejection(entity: str, count: int = 1) -> None:
    global _TOTAL_REJECTIONS
    if count <= 0:
        return
    INGEST_REJECTIONS_TOTAL.labels(entity=entity).inc(count)
    with _LOCK:
        _TOTAL_REJECTIONS += count


def record_fusion_run(result: dict[str, Any]) -> None:
    global _TOTAL_FALLBACKS, _LAST_DEGRADED_DMAS
    degraded_cnt = len(result.get("degraded_dmas") or [])
    DEGRADED_DMAS.set(degraded_cnt)

    if result.get("fallback_active"):
        FALLBACK_TRIGGERS_TOTAL.inc()
        with _LOCK:
            _TOTAL_FALLBACKS += 1

    disabled = set(result.get("disabled_roles") or [])
    latencies = result.get("role_latencies_ms") or {}
    for role in ("temporal", "hydraulic", "citizen_nlp", "impact_ranker", "explainer"):
        is_up = 0 if (role in disabled or (result.get("fallback_active") and role == "impact_ranker")) else 1
        ROLE_UP.labels(role=role).set(is_up)
        lat_ms = float(latencies.get(role, 0.0))
        ROLE_LATENCY_SECONDS.labels(role=role).set(lat_ms / 1000.0)
        with _LOCK:
            _LAST_ROLE_STATUS[role] = is_up
            _LAST_ROLE_LATENCIES_MS[role] = round(lat_ms, 3)

    for pol in result.get("policy_events") or []:
        FUSION_POLICY_EVENTS_TOTAL.labels(policy=str(pol)).inc()

    with _LOCK:
        _LAST_DEGRADED_DMAS = degraded_cnt


def record_case_transition(action: str) -> None:
    CASE_TRANSITIONS_TOTAL.labels(action=action).inc()


def render_prometheus() -> tuple[bytes, str]:
    return generate_latest(REGISTRY), CONTENT_TYPE_LATEST


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, int(round((pct / 100.0) * (len(sorted_vals) - 1)))))
    return round(sorted_vals[idx], 2)


def get_summary() -> dict[str, Any]:
    with _LOCK:
        lats = sorted(_REQ_LATENCIES_MS)
        return {
            "total_requests": _TOTAL_REQUESTS,
            "total_5xx_errors": _TOTAL_ERRORS,
            "total_ingest_rejections": _TOTAL_REJECTIONS,
            "total_fallback_triggers": _TOTAL_FALLBACKS,
            "degraded_dmas": _LAST_DEGRADED_DMAS,
            "latency_ms": {
                "p50": _percentile(lats, 50),
                "p95": _percentile(lats, 95),
                "p99": _percentile(lats, 99),
                "samples": len(lats),
            },
            "roles": {
                r: {
                    "up": bool(_LAST_ROLE_STATUS[r]),
                    "latency_ms": _LAST_ROLE_LATENCIES_MS[r],
                }
                for r in _LAST_ROLE_STATUS
            },
        }
