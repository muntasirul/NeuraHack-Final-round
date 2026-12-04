from __future__ import annotations

from dataclasses import dataclass
import json
import sqlite3
from typing import Any

from app.intelligence.base import parse_utc


def _source_priority(source: str) -> int:
    if source == "synthetic_backfill":
        return 1
    if source == "starter":
        return 2
    return 3


@dataclass
class MetricPoint:
    """Normalized DMA metric observation."""

    id: int
    dma_id: str
    ts: str
    date: str
    metered_consumption_kl: float
    night_flow_kl_h: float
    inflow_kl: float | None
    data_quality_flags: list[str]
    source: str
    is_synthetic: bool
    is_point_in_time: bool

    @property
    def apparent_loss_kl(self) -> float | None:
        if self.inflow_kl is None:
            return None
        return round(self.inflow_kl - self.metered_consumption_kl, 3)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "dma_id": self.dma_id,
            "ts": self.ts,
            "date": self.date,
            "metered_consumption_kl": self.metered_consumption_kl,
            "night_flow_kl_h": self.night_flow_kl_h,
            "inflow_kl": self.inflow_kl,
            "apparent_loss_kl": self.apparent_loss_kl,
            "data_quality_flags": list(self.data_quality_flags),
            "source": self.source,
            "is_synthetic": self.is_synthetic,
            "is_point_in_time": self.is_point_in_time,
        }


@dataclass
class DmaSeriesBundle:
    """Resolved daily series, baseline window, current reading, and quality overlay."""

    dma_id: str
    daily: list[MetricPoint]
    baseline: list[MetricPoint]
    current: MetricPoint | None
    overlay_ts: str | None
    overlay_flags: list[str]


def daily_series(
    conn: sqlite3.Connection,
    dma_id: str,
    as_of: str,
    baseline_days: int = 28,
) -> DmaSeriesBundle:
    """Build per-DMA daily series up to `as_of`, excluding loadtest rows.

    - Deduplicates daily rows by date with priority: scenario/api > starter > synthetic_backfill.
    - Point-in-time rows never enter the baseline; used as `current` only when newest.
    - Baseline is up to `baseline_days` daily rows strictly prior to `current.date`,
      excluding `billing_batch` rows.
    """
    as_of_dt = parse_utc(as_of)
    raw_rows = conn.execute(
        """
        SELECT id, dma_id, ts, metered_consumption_kl, night_flow_kl_h, inflow_kl,
               data_quality_flags, source, is_synthetic, is_point_in_time
        FROM dma_metrics
        WHERE dma_id = ? AND source != 'loadtest'
        ORDER BY ts ASC, id ASC
        """,
        (dma_id,),
    ).fetchall()

    daily_by_date: dict[str, MetricPoint] = {}
    pit_rows: list[MetricPoint] = []

    for r in raw_rows:
        ts = str(r["ts"])
        if parse_utc(ts) > as_of_dt:
            continue
        flags = json.loads(str(r["data_quality_flags"]))
        point = MetricPoint(
            id=int(r["id"]),
            dma_id=str(r["dma_id"]),
            ts=ts,
            date=ts[:10],
            metered_consumption_kl=float(r["metered_consumption_kl"]),
            night_flow_kl_h=float(r["night_flow_kl_h"]),
            inflow_kl=float(r["inflow_kl"]) if r["inflow_kl"] is not None else None,
            data_quality_flags=flags,
            source=str(r["source"]),
            is_synthetic=bool(r["is_synthetic"]),
            is_point_in_time=bool(r["is_point_in_time"]),
        )
        if point.is_point_in_time:
            pit_rows.append(point)
        else:
            existing = daily_by_date.get(point.date)
            if existing is None:
                daily_by_date[point.date] = point
            else:
                new_prio = _source_priority(point.source)
                old_prio = _source_priority(existing.source)
                if new_prio > old_prio or (new_prio == old_prio and point.id >= existing.id):
                    daily_by_date[point.date] = point

    daily = [daily_by_date[d] for d in sorted(daily_by_date.keys())]
    latest_daily = daily[-1] if daily else None
    latest_pit = pit_rows[-1] if pit_rows else None

    if latest_pit is not None and (
        latest_daily is None or parse_utc(latest_pit.ts) >= parse_utc(latest_daily.ts)
    ):
        current = latest_pit
    else:
        current = latest_daily

    baseline: list[MetricPoint] = []
    if current is not None:
        prior = [
            pt
            for pt in daily
            if pt.date < current.date and "billing_batch" not in pt.data_quality_flags
        ]
        baseline = prior[-baseline_days:]

    overlay_row = conn.execute(
        """
        SELECT overlay_ts, data_quality_flags
        FROM dma_quality_overlay
        WHERE dma_id = ?
        ORDER BY overlay_ts DESC, id DESC
        """,
        (dma_id,),
    ).fetchall()

    overlay_ts: str | None = None
    overlay_flags: list[str] = []
    for ov in overlay_row:
        if parse_utc(str(ov["overlay_ts"])) <= as_of_dt:
            overlay_ts = str(ov["overlay_ts"])
            overlay_flags = json.loads(str(ov["data_quality_flags"]))
            break

    return DmaSeriesBundle(
        dma_id=dma_id,
        daily=daily,
        baseline=baseline,
        current=current,
        overlay_ts=overlay_ts,
        overlay_flags=overlay_flags,
    )
