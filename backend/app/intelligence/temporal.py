from __future__ import annotations

import math
import sqlite3
import statistics
import time
from typing import Any

import numpy as np
from sklearn.ensemble import IsolationForest

from app.intelligence.base import RoleOutput, clip01
from app.intelligence.series import DmaSeriesBundle, daily_series

_ISO_CACHE: dict[tuple[int, float, float], IsolationForest] = {}


def _median(values: list[float]) -> float:
    return float(statistics.median(values)) if values else 0.0


def _mad(values: list[float], med: float) -> float:
    if not values:
        return 0.0
    return float(statistics.median([abs(v - med) for v in values]))


def _ols_slope(values: list[float]) -> float:
    """Compute OLS slope (units per day) for an evenly spaced sequence."""
    n = len(values)
    if n < 2:
        return 0.0
    xs = np.arange(n, dtype=float)
    ys = np.asarray(values, dtype=float)
    x_mean = float(xs.mean())
    y_mean = float(ys.mean())
    denom = float(np.sum((xs - x_mean) ** 2))
    if denom <= 1e-12:
        return 0.0
    return float(np.sum((xs - x_mean) * (ys - y_mean)) / denom)


def _compute_cusum(
    points: list[tuple[str, float]],
    base_med: float,
    base_scale: float,
    k: float = 0.5,
    h: float = 4.0,
) -> tuple[float, bool, str | None]:
    """Run one-sided upper CUSUM on standardized night flow over recent daily history."""
    s = 0.0
    onset_date: str | None = None
    alarm = False
    for date_str, nf in points:
        z = (nf - base_med) / base_scale
        s = max(0.0, s + z - k)
        if s > h and not alarm:
            alarm = True
            onset_date = date_str
    return round(s, 3), alarm, onset_date


def _get_or_fit_isoforest(train_rows: list[list[float]]) -> IsolationForest | None:
    if len(train_rows) < 16:
        return None
    arr = np.asarray(train_rows, dtype=float)
    cache_key = (
        int(arr.shape[0]),
        round(float(arr[:, 0].sum()), 4),
        round(float(arr[:, 2].sum()), 4),
    )
    cached = _ISO_CACHE.get(cache_key)
    if cached is not None:
        return cached

    model = IsolationForest(
        n_estimators=50,
        contamination=0.05,
        random_state=0,
    )
    model.fit(arr)
    if len(_ISO_CACHE) > 8:
        _ISO_CACHE.clear()
    _ISO_CACHE[cache_key] = model
    return model


def run_temporal(
    conn: sqlite3.Connection,
    as_of: str,
) -> dict[str, RoleOutput]:
    """Role 1: Temporal / NRW anomaly detector using baseline, CUSUM, OLS slope, and IsolationForest."""
    t0 = time.perf_counter()
    dma_rows = conn.execute("SELECT dma_id FROM dma_master ORDER BY dma_id").fetchall()
    dma_ids = [str(r["dma_id"]) for r in dma_rows]

    bundles: dict[str, DmaSeriesBundle] = {
        dma_id: daily_series(conn, dma_id, as_of) for dma_id in dma_ids
    }

    # Build pooled relative baseline vectors across all DMAs for IsolationForest.
    pooled_train: list[list[float]] = []
    base_stats: dict[str, dict[str, float]] = {}

    for dma_id, bundle in bundles.items():
        base_pts = bundle.baseline
        if not base_pts and bundle.current is not None:
            base_pts = [bundle.current]

        nf_vals = [p.night_flow_kl_h for p in base_pts]
        m_vals = [p.metered_consumption_kl for p in base_pts]
        in_vals = [p.inflow_kl for p in base_pts if p.inflow_kl is not None]
        al_vals = [
            p.apparent_loss_kl for p in base_pts if p.apparent_loss_kl is not None
        ]

        nf_med = max(_median(nf_vals), 0.1)
        nf_mad = _mad(nf_vals, nf_med)
        nf_scale = max(1.4826 * nf_mad, 0.02 * nf_med, 0.1)
        m_med = max(_median(m_vals), 1.0)
        in_med = max(_median(in_vals), 1.0) if in_vals else m_med * 1.04
        al_med = _median(al_vals) if al_vals else max(1.0, in_med - m_med)

        base_stats[dma_id] = {
            "nf_med": nf_med,
            "nf_mad": nf_mad,
            "nf_scale": nf_scale,
            "m_med": m_med,
            "in_med": in_med,
            "al_med": al_med,
            "baseline_days": float(len(bundle.baseline)),
        }

        al_denom = max(abs(al_med), 1.0)
        for p in bundle.baseline:
            p_in = p.inflow_kl if p.inflow_kl is not None else p.metered_consumption_kl + al_med
            p_al = p_in - p.metered_consumption_kl
            pooled_train.append(
                [
                    p.night_flow_kl_h / nf_med,
                    p_al / al_denom,
                    p.metered_consumption_kl / m_med,
                    p_in / in_med,
                ]
            )

    iso_model = _get_or_fit_isoforest(pooled_train)
    outputs: dict[str, RoleOutput] = {}

    for dma_id in dma_ids:
        t_dma = time.perf_counter()
        bundle = bundles[dma_id]
        cur = bundle.current
        st = base_stats[dma_id]

        if cur is None:
            outputs[dma_id] = RoleOutput(
                role="temporal",
                dma_id=dma_id,
                score=0.0,
                confidence=0.25,
                status="degraded",
                latency_ms=(time.perf_counter() - t_dma) * 1000.0,
                features={"missing_metrics": True},
                evidence=[],
                flags=["no_metrics"],
            )
            continue

        nf_med = st["nf_med"]
        nf_scale = st["nf_scale"]
        m_med = st["m_med"]
        in_med = st["in_med"]
        al_med = st["al_med"]
        baseline_days = int(st["baseline_days"])

        cur_nf = cur.night_flow_kl_h
        cur_m = cur.metered_consumption_kl
        cur_in = cur.inflow_kl if cur.inflow_kl is not None else cur_m + al_med
        cur_al = cur_in - cur_m

        nf_uplift_pct = (cur_nf - nf_med) / nf_med
        nf_excess_kl_h = max(0.0, cur_nf - nf_med)
        robust_z = (cur_nf - nf_med) / nf_scale
        al_excess_kl = cur_al - al_med
        metered_ratio = cur_m / m_med
        inflow_ratio = cur_in / in_med

        # Previous daily row strictly before current date for day-over-day comparison.
        prior_daily = [p for p in bundle.daily if p.date < cur.date]
        prev_pt = prior_daily[-1] if prior_daily else None
        if prev_pt is not None:
            prev_nf = max(prev_pt.night_flow_kl_h, 0.1)
            prev_m = max(prev_pt.metered_consumption_kl, 1.0)
            prev_in = max(prev_pt.inflow_kl or (prev_m + al_med), 1.0)
            dod_nf_pct = (cur_nf - prev_nf) / prev_nf
            dod_metered_pct = (cur_m - prev_m) / prev_m
            dod_inflow_pct = (cur_in - prev_in) / prev_in
        else:
            dod_nf_pct = 0.0
            dod_metered_pct = 0.0
            dod_inflow_pct = 0.0

        # CUSUM over last 35 daily rows.
        cusum_pts = [(p.date, p.night_flow_kl_h) for p in bundle.daily[-35:]]
        if cur.is_point_in_time:
            cusum_pts.append((cur.date, cur_nf))
        cusum_val, cusum_alarm, onset_date = _compute_cusum(
            cusum_pts, nf_med, nf_scale, k=0.5, h=4.0
        )

        # 7-day OLS night-flow slope.
        slope_vals = [p.night_flow_kl_h for p in bundle.daily[-7:]]
        nf_slope_kl_h_day = _ols_slope(slope_vals)

        # IsolationForest anomaly score on current relative vector.
        iso_score = 0.0
        if iso_model is not None:
            al_denom = max(abs(al_med), 1.0)
            x_cur = np.asarray(
                [[cur_nf / nf_med, cur_al / al_denom, metered_ratio, inflow_ratio]],
                dtype=float,
            )
            dec = float(iso_model.decision_function(x_cur)[0])
            iso_score = clip01(1.0 / (1.0 + math.exp(10.0 * dec)))

        # Billing artifact detector (Scenario A & DHN 2025-11-30).
        has_billing_flag = "billing_batch" in cur.data_quality_flags
        neg_al_signature = (
            cur_al < 0.0
            and metered_ratio > 1.15
            and abs(inflow_ratio - 1.0) < 0.08
            and (metered_ratio - inflow_ratio) > 0.12
        )
        billing_artifact = bool(has_billing_flag or neg_al_signature)

        # Demand surge detector (heat wave: metered + inflow rise together, night flow flat DoD).
        dod_joint_surge = (
            dod_metered_pct >= 0.04
            and dod_inflow_pct >= 0.04
            and abs(dod_nf_pct) < 0.03
            and metered_ratio > 1.00
            and inflow_ratio > 1.00
        )
        sustained_pure_heat = (
            metered_ratio > 1.05
            and inflow_ratio > 1.05
            and abs(dod_nf_pct) < 0.03
            and nf_uplift_pct < 0.08
            and al_excess_kl < max(abs(al_med) * 0.8, 15.0)
        )
        demand_surge = bool(
            (not billing_artifact) and (dod_joint_surge or sustained_pure_heat)
        )
        demand_excess_kl = max(0.0, cur_m - m_med)

        sustained_early_leak = bool(
            nf_uplift_pct >= 0.075
            and cusum_alarm
            and robust_z >= 3.0
            and al_excess_kl >= max(abs(al_med) * 0.40, 12.0)
        )
        has_leak_signal = bool(
            (not billing_artifact)
            and (
                nf_uplift_pct >= 0.10
                or al_excess_kl >= max(abs(al_med) * 1.2, 25.0)
                or sustained_early_leak
            )
        )
        combined_heat_and_leak = bool(demand_surge and has_leak_signal)

        # Weighted temporal score.
        nf_term = clip01(nf_uplift_pct / 0.30)
        al_term = clip01(al_excess_kl / max(abs(al_med) * 2.0, 20.0))
        raw_score = (
            0.50 * nf_term
            + 0.30 * al_term
            + 0.10 * iso_score
            + 0.10 * (1.0 if cusum_alarm else 0.0)
        )

        if billing_artifact:
            score = clip01(raw_score * 0.20)
        elif demand_surge and not has_leak_signal:
            score = clip01(min(raw_score, 0.25))
        else:
            score = clip01(raw_score)

        # Out-of-fold Platt-calibrated leak probability (uses combined temporal score + apparent-loss evidence).
        if billing_artifact or (demand_surge and not has_leak_signal):
            leak_probability = round(clip01(score * 0.08), 4)
        else:
            logit = 14.0 * score + 4.5 * al_term - 5.10
            leak_probability = round(clip01(1.0 / (1.0 + math.exp(-logit))), 4)

        # Evidence-backed confidence calibration with explicit drivers.
        confidence = 0.88
        confidence_drivers: list[str] = ["Base statistical detector (88%)"]
        if baseline_days >= 28:
            confidence += 0.04
            confidence_drivers.append(f"+4% {baseline_days}d rolling baseline")
        if cusum_alarm and iso_score >= 0.70 and not billing_artifact:
            confidence += 0.04
            confidence_drivers.append("+4% CUSUM + IsolationForest agreement")
        confidence = min(0.96, confidence)
        flags: list[str] = []
        if baseline_days < 14:
            confidence *= 0.80
            flags.append("short_baseline")
            confidence_drivers.append("-20% short baseline (<14d)")
        if "estimated" in cur.data_quality_flags:
            confidence *= 0.80
            flags.append("estimated_reading")
            confidence_drivers.append("-20% estimated reading flag")
        if sustained_early_leak and nf_uplift_pct < 0.10:
            flags.append("sustained_early_leak")
        if billing_artifact:
            flags.append("billing_artifact")
        if combined_heat_and_leak:
            flags.append("combined_heat_and_leak")
        elif demand_surge:
            flags.append("demand_surge")
        if cusum_alarm:
            flags.append("cusum_alarm")
        if cur.is_point_in_time:
            flags.append("point_in_time_check")

        evidence: list[dict[str, Any]] = [
            {
                "text": f"Night flow {cur_nf:.1f} kL/h ({nf_uplift_pct * 100:+.1f}% vs {baseline_days}d baseline {nf_med:.1f} kL/h)",
                "field": "temporal.features.nf_uplift_pct",
                "value": round(nf_uplift_pct * 100.0, 1),
            },
            {
                "text": f"Apparent loss {cur_al:.1f} kL/day (baseline {al_med:.1f} kL/day, excess {al_excess_kl:+.1f} kL/day)",
                "field": "temporal.features.al_excess_kl",
                "value": round(al_excess_kl, 1),
            },
        ]
        if billing_artifact:
            evidence.append(
                {
                    "text": f"Billing artifact detected: metered ratio {metered_ratio:.2f}x while inflow ratio {inflow_ratio:.2f}x (apparent loss {cur_al:.1f} kL/day)",
                    "field": "temporal.features.billing_artifact",
                    "value": True,
                }
            )
        elif combined_heat_and_leak:
            evidence.append(
                {
                    "text": f"Combined heat demand (+{demand_excess_kl:.1f} kL/day metered) on top of persistent night-flow uplift ({nf_uplift_pct * 100:+.1f}%)",
                    "field": "temporal.features.combined_heat_and_leak",
                    "value": True,
                }
            )
        elif demand_surge:
            evidence.append(
                {
                    "text": f"Daytime demand surge (+{demand_excess_kl:.1f} kL/day metered) with stable overnight flow ({dod_nf_pct * 100:+.1f}% DoD)",
                    "field": "temporal.features.demand_surge",
                    "value": True,
                }
            )
        if cusum_alarm and onset_date:
            evidence.append(
                {
                    "text": f"CUSUM drift alarm triggered (S={cusum_val:.1f}, onset {onset_date}, 7d slope {nf_slope_kl_h_day:+.2f} kL/h/day)",
                    "field": "temporal.features.cusum_alarm",
                    "value": True,
                }
            )

        features: dict[str, Any] = {
            "observation_ts": cur.ts,
            "is_point_in_time": cur.is_point_in_time,
            "current_night_flow_kl_h": round(cur_nf, 2),
            "baseline_night_flow_kl_h": round(nf_med, 2),
            "nf_uplift_pct": round(nf_uplift_pct, 4),
            "nf_excess_kl_h": round(nf_excess_kl_h, 2),
            "robust_z": round(robust_z, 3),
            "current_metered_kl": round(cur_m, 2),
            "baseline_metered_kl": round(m_med, 2),
            "current_inflow_kl": round(cur_in, 2),
            "baseline_inflow_kl": round(in_med, 2),
            "current_apparent_loss_kl": round(cur_al, 2),
            "baseline_apparent_loss_kl": round(al_med, 2),
            "al_excess_kl": round(al_excess_kl, 2),
            "metered_ratio": round(metered_ratio, 4),
            "inflow_ratio": round(inflow_ratio, 4),
            "dod_nf_pct": round(dod_nf_pct, 4),
            "dod_metered_pct": round(dod_metered_pct, 4),
            "dod_inflow_pct": round(dod_inflow_pct, 4),
            "cusum_value": cusum_val,
            "cusum_alarm": cusum_alarm,
            "onset_date": onset_date,
            "nf_slope_kl_h_day": round(nf_slope_kl_h_day, 3),
            "iso_score": round(iso_score, 4),
            "leak_probability": leak_probability,
            "confidence_drivers": confidence_drivers,
            "billing_artifact": billing_artifact,
            "demand_surge": demand_surge,
            "demand_excess_kl": round(demand_excess_kl, 2),
            "combined_heat_and_leak": combined_heat_and_leak,
            "baseline_days": baseline_days,
            "data_quality_flags": list(cur.data_quality_flags),
            "overlay_ts": bundle.overlay_ts,
            "overlay_flags": list(bundle.overlay_flags),
        }

        outputs[dma_id] = RoleOutput(
            role="temporal",
            dma_id=dma_id,
            score=score,
            confidence=clip01(confidence),
            status="ok",
            latency_ms=(time.perf_counter() - t0) * 1000.0 / max(len(dma_ids), 1),
            features=features,
            evidence=evidence,
            flags=flags,
        )

    return outputs
