from __future__ import annotations

import json
import math
import random
import sqlite3
import zlib
from datetime import datetime, timedelta, timezone
from typing import Any

from app.config import BACKFILL_DAYS, BACKFILL_SEED


def _weekly_factor(dt: datetime) -> float:
    """Return Bangladesh weekly demand factor (Fri=0.94, Sat=0.97, else 1.00)."""
    wd = dt.weekday()
    if wd == 4:  # Friday
        return 0.94
    if wd == 5:  # Saturday
        return 0.97
    return 1.00


def diurnal_profile(inflow_kl: float, night_flow_kl_h: float) -> list[float]:
    """Compute a 24-hour UTC-indexed diurnal flow profile summing to inflow_kl.

    Local time is UTC+6: minimum flow occurs at 03:00 local (21:00 UTC) equal to
    night_flow_kl_h, with morning peak near 07:00 local and evening peak near 19:00 local.
    """
    if inflow_kl <= 0:
        return [0.0] * 24

    base = min(night_flow_kl_h, inflow_kl / 24.0)
    excess = max(0.0, inflow_kl - 24.0 * base)

    raw_weights: list[float] = []
    for utc_h in range(24):
        local_h = (utc_h + 6) % 24
        if local_h == 3:
            raw_weights.append(0.0)
            continue
        morning = 1.0 * math.exp(-0.5 * ((local_h - 7.0) / 2.2) ** 2)
        evening = 1.15 * math.exp(-0.5 * ((local_h - 19.0) / 2.6) ** 2)
        daytime = 0.35 * math.exp(-0.5 * ((local_h - 13.0) / 4.0) ** 2)
        raw_weights.append(0.08 + morning + evening + daytime)

    total_w = sum(raw_weights)
    if total_w <= 0:
        return [round(inflow_kl / 24.0, 3) for _ in range(24)]

    profile = [
        round(base + excess * (w / total_w), 4) for w in raw_weights
    ]
    return profile


def backfill(
    conn: sqlite3.Connection,
    days: int = BACKFILL_DAYS,
    seed: int = BACKFILL_SEED,
) -> dict[str, int]:
    """Idempotently generate `days` days of pre-starter synthetic history per DMA."""
    conn.execute("DELETE FROM dma_metrics WHERE source = 'synthetic_backfill'")

    dmas = conn.execute(
        "SELECT dma_id FROM dma_master ORDER BY dma_id"
    ).fetchall()
    ingested_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    counts: dict[str, int] = {}

    for dma_row in dmas:
        dma_id = str(dma_row["dma_id"])
        starter_rows = conn.execute(
            """
            SELECT ts, metered_consumption_kl, night_flow_kl_h, inflow_kl
            FROM dma_metrics
            WHERE dma_id = ? AND source = 'starter'
            ORDER BY ts ASC
            """,
            (dma_id,),
        ).fetchall()

        if not starter_rows:
            counts[dma_id] = 0
            continue

        anchor = starter_rows[0]
        anchor_ts = str(anchor["ts"])
        anchor_dt = datetime.fromisoformat(anchor_ts.replace("Z", "+00:00"))
        anchor_date = anchor_dt.replace(hour=0, minute=0, second=0, microsecond=0)
        starter_dates = {str(r["ts"])[:10] for r in starter_rows}

        m0 = float(anchor["metered_consumption_kl"])
        nf0 = float(anchor["night_flow_kl_h"])
        if anchor["inflow_kl"] is not None:
            in0 = float(anchor["inflow_kl"])
            al0 = max(1.0, in0 - m0)
        else:
            al0 = max(1.0, 0.04 * m0)

        anchor_wf = _weekly_factor(anchor_date)
        rng = random.Random(seed ^ zlib.crc32(dma_id.encode("utf-8")))

        generated: list[dict[str, Any]] = []
        for offset in range(days, 0, -1):
            day_dt = anchor_date - timedelta(days=offset)
            day_str = day_dt.strftime("%Y-%m-%d")
            if day_str in starter_dates:
                continue

            wf = _weekly_factor(day_dt) / anchor_wf
            m = round(max(0.1, m0 * wf * (1.0 + rng.gauss(0.0, 0.015))), 1)
            al = max(0.3 * al0, al0 * (1.0 + rng.gauss(0.0, 0.08)))
            inflow = round(m + al, 1)
            if inflow <= m:
                inflow = round(m + 0.5, 1)

            nf_raw = nf0 * (1.0 + rng.gauss(0.0, 0.02))
            nf_cap = 0.9 * inflow / 24.0
            nf = round(min(max(0.1, nf_raw), nf_cap), 1)
            if nf * 24.0 >= inflow:
                nf = round(max(0.1, (inflow / 24.0) - 0.1), 1)

            generated.append(
                {
                    "dma_id": dma_id,
                    "ts": f"{day_str}T00:00:00Z",
                    "metered_consumption_kl": m,
                    "night_flow_kl_h": nf,
                    "inflow_kl": inflow,
                    "flags": ["ok"],
                }
            )

        if len(generated) >= 3:
            est_idx = rng.randrange(1, len(generated) - 1)
            prev_r = generated[est_idx - 1]
            next_r = generated[est_idx + 1]
            est_m = round(
                (prev_r["metered_consumption_kl"] + next_r["metered_consumption_kl"])
                / 2.0,
                1,
            )
            est_in = round((prev_r["inflow_kl"] + next_r["inflow_kl"]) / 2.0, 1)
            if est_in <= est_m:
                est_in = round(est_m + max(0.5, 0.3 * al0), 1)
            est_nf = round(
                min(
                    (prev_r["night_flow_kl_h"] + next_r["night_flow_kl_h"]) / 2.0,
                    0.9 * est_in / 24.0,
                ),
                1,
            )
            generated[est_idx]["metered_consumption_kl"] = est_m
            generated[est_idx]["inflow_kl"] = est_in
            generated[est_idx]["night_flow_kl_h"] = est_nf
            generated[est_idx]["flags"] = ["estimated"]

        for rec in generated:
            conn.execute(
                """
                INSERT INTO dma_metrics(
                    dma_id, ts, metered_consumption_kl, night_flow_kl_h, inflow_kl,
                    data_quality_flags, source, is_synthetic, is_point_in_time, ingested_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'synthetic_backfill', 1, 0, ?)
                """,
                (
                    rec["dma_id"],
                    rec["ts"],
                    rec["metered_consumption_kl"],
                    rec["night_flow_kl_h"],
                    rec["inflow_kl"],
                    json.dumps(rec["flags"]),
                    ingested_at,
                ),
            )

        counts[dma_id] = len(generated)

    conn.commit()
    return counts
