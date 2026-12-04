from __future__ import annotations

import sqlite3
import statistics
import time
from typing import Any

from app.config import MODEL_VERSION, POLICY_VERSION
from app.db import get_as_of
from app.intelligence.base import clip01, hours_between, parse_utc
from app.intelligence.explainer import build_explanation
from app.intelligence.series import daily_series


def run_fallback(
    conn: sqlite3.Connection,
    as_of: str | None = None,
    disabled_roles: list[str] | None = None,
    reason: str = "model_service_unavailable",
) -> dict[str, Any]:
    """Deterministic fallback ranker using only stored metrics, reports, WOs, and sites.

    Formula:
      50 * clip(nf_uplift / 0.30)
    + 20 * min(unique_reports, 5) / 5
    + 15 * clip(max_wo_age / 14)
    + 15 * has_critical_site
    """
    t0 = time.perf_counter()
    sim_as_of = as_of or get_as_of(conn)
    as_of_dt = parse_utc(sim_as_of)

    dmas = conn.execute("SELECT * FROM dma_master ORDER BY dma_id").fetchall()
    sites_by_dma: dict[str, list[sqlite3.Row]] = {}
    for s in conn.execute("SELECT * FROM critical_sites").fetchall():
        sites_by_dma.setdefault(str(s["dma_id"]), []).append(s)

    items: list[dict[str, Any]] = []
    for dma in dmas:
        dma_id = str(dma["dma_id"])
        dma_name = str(dma["name"])
        bundle = daily_series(conn, dma_id, sim_as_of)
        cur = bundle.current

        nf_uplift = 0.0
        al_excess = 0.0
        billing_artifact = False
        cur_nf = 0.0
        base_nf = 0.0
        cur_al = 0.0
        obs_ts = sim_as_of

        if cur is not None:
            obs_ts = cur.ts
            cur_nf = cur.night_flow_kl_h
            base_pts = bundle.baseline or [cur]
            base_nf = max(
                float(statistics.median([p.night_flow_kl_h for p in base_pts])),
                0.1,
            )
            nf_uplift = (cur_nf - base_nf) / base_nf
            base_als = [p.apparent_loss_kl for p in base_pts if p.apparent_loss_kl is not None]
            base_al = float(statistics.median(base_als)) if base_als else 10.0
            cur_al = cur.apparent_loss_kl if cur.apparent_loss_kl is not None else base_al
            al_excess = cur_al - base_al
            billing_artifact = ("billing_batch" in cur.data_quality_flags) or (cur_al < 0.0)

        # Simple report count using explicit duplicate_of + dma_id_hint.
        rep_rows = conn.execute(
            "SELECT report_id, ts, duplicate_of FROM citizen_reports WHERE dma_id_hint = ?",
            (dma_id,),
        ).fetchall()
        recent_reps = [
            r
            for r in rep_rows
            if parse_utc(str(r["ts"])) <= as_of_dt
            and hours_between(str(r["ts"]), sim_as_of) <= 72.0
        ]
        raw_reports = len(recent_reps)
        unique_reports = sum(1 for r in recent_reps if r["duplicate_of"] is None)

        # Open work order max age.
        wo_rows = conn.execute(
            "SELECT wo_id, type, status, opened_at, closed_at FROM work_orders WHERE dma_id = ?",
            (dma_id,),
        ).fetchall()
        max_wo_age = 0.0
        primary_wo = None
        for w in wo_rows:
            if parse_utc(str(w["opened_at"])) > as_of_dt:
                continue
            if str(w["status"]) == "closed" and (
                w["closed_at"] is None or parse_utc(str(w["closed_at"])) <= as_of_dt
            ):
                continue
            age_d = max(0.0, hours_between(str(w["opened_at"]), sim_as_of) / 24.0)
            if age_d >= max_wo_age:
                max_wo_age = age_d
                primary_wo = {
                    "wo_id": str(w["wo_id"]),
                    "type": str(w["type"]),
                    "status": str(w["status"]),
                    "age_days": round(age_d, 1),
                }

        dma_sites = sites_by_dma.get(dma_id, [])
        has_site = 1.0 if dma_sites else 0.0

        # Deterministic rule score.
        nf_score = clip01(nf_uplift / 0.30) if not billing_artifact else 0.0
        rep_score = min(unique_reports, 5) / 5.0
        wo_score = clip01(max_wo_age / 14.0)
        priority_score = round(
            50.0 * nf_score + 20.0 * rep_score + 15.0 * wo_score + 15.0 * has_site,
            2,
        )
        if billing_artifact:
            priority_score = round(priority_score * 0.30, 2)

        # Sensor staleness check.
        sensor = conn.execute(
            "SELECT feed_status, last_live_at FROM sensor_status WHERE dma_id = ? LIMIT 1",
            (dma_id,),
        ).fetchone()
        feed_state = str(sensor["feed_status"]) if sensor else "no_sensor"
        degraded = feed_state in {"stale", "offline"}
        confidence = 0.35 if feed_state == "offline" else (0.45 if degraded else 0.50)

        if billing_artifact:
            pattern = "billing_artifact"
            next_step = "meter_billing_audit"
        elif degraded:
            pattern = "degraded_stale_pressure"
            next_step = "acoustic_verify_and_sensor_check"
        elif nf_uplift >= 0.10 and raw_reports > 0:
            pattern = "night_flow_leak_with_reports"
            next_step = "acoustic_survey_verify"
        elif nf_uplift >= 0.10:
            pattern = "night_flow_leak_unverified"
            next_step = "acoustic_survey_verify"
        elif unique_reports >= 2:
            pattern = "report_driven_unverified"
            next_step = "verification_first"
        else:
            pattern = "normal_monitoring"
            next_step = "routine_monitoring"

        loss_est = max(0.0, round(al_excess, 1)) if not billing_artifact else 0.0
        nearest_site_dict = (
            {
                "site_id": str(dma_sites[0]["site_id"]),
                "name": str(dma_sites[0]["name"]),
                "site_type": str(dma_sites[0]["site_type"]),
                "dma_id": dma_id,
                "distance_m": 250,
            }
            if dma_sites
            else None
        )

        items.append(
            {
                "dma_id": dma_id,
                "dma_name": dma_name,
                "zone_code": str(dma["zone_code"]),
                "priority_score": priority_score,
                "confidence": round(confidence, 3),
                "confidence_drivers": [
                    "Deterministic fallback ranker active (model service down)",
                    "Hard safety cap ≤50% (operator review required)",
                ],
                "review_required": True,
                "auto_dispatch": False,
                "fallback_active": True,
                "degraded_mode": degraded,
                "excavation_suppressed": billing_artifact,
                "pattern": pattern,
                "underlying_pattern": pattern,
                "safe_next_step": next_step,
                "conflict_detected": False,
                "conflict_reason": None,
                "agreement_matrix": {},
                "weights": {
                    "temporal": 0.50,
                    "citizen_nlp": 0.20,
                    "hydraulic": 0.15,
                    "impact_ranker": 0.15,
                },
                "disabled_roles": list(disabled_roles or []),
                "observation_ts": obs_ts,
                "overlay_ts": bundle.overlay_ts,
                "overlay_flags": list(bundle.overlay_flags),
                "last_known_metrics": cur.to_dict() if cur else None,
                "crew_recommendation": "manual review required (fallback ranker active)",
                "roles": {
                    "temporal": {
                        "role": "temporal",
                        "score": round(nf_score, 4),
                        "confidence": round(confidence, 3),
                        "status": "degraded",
                        "features": {
                            "nf_uplift_pct": round(nf_uplift, 4),
                            "current_night_flow_kl_h": cur_nf,
                            "baseline_night_flow_kl_h": round(base_nf, 2),
                            "current_apparent_loss_kl": round(cur_al, 2),
                            "al_excess_kl": round(al_excess, 2),
                            "baseline_days": len(bundle.baseline),
                            "billing_artifact": billing_artifact,
                            "data_quality_flags": list(cur.data_quality_flags) if cur else [],
                        },
                    },
                    "hydraulic": {
                        "role": "hydraulic",
                        "score": round(wo_score, 4),
                        "confidence": round(confidence, 3),
                        "status": "degraded",
                        "features": {
                            "feed_state": feed_state,
                            "primary_wo": primary_wo,
                            "max_wo_age_days": round(max_wo_age, 1),
                        },
                    },
                    "citizen_nlp": {
                        "role": "citizen_nlp",
                        "score": round(rep_score, 4),
                        "confidence": round(confidence, 3),
                        "status": "degraded",
                        "features": {
                            "raw_count": raw_reports,
                            "unique_cluster_count": unique_reports,
                            "recent_6h_raw": raw_reports,
                        },
                    },
                    "impact_ranker": {
                        "role": "impact_ranker",
                        "score": round(has_site, 4),
                        "confidence": round(confidence, 3),
                        "status": "down",
                        "features": {
                            "loss_band_kl_day": [round(loss_est * 0.85, 1), round(loss_est * 1.15, 1)],
                            "nearest_site": nearest_site_dict,
                            "population_est": int(dma["population_est"] or 0),
                        },
                    },
                },
            }
        )

    items.sort(key=lambda x: (-x["priority_score"], x["dma_id"]))
    for idx, item in enumerate(items, start=1):
        item["rank"] = idx
        item["explanation"] = build_explanation(item)

    return {
        "policy_version": POLICY_VERSION,
        "model_version": f"{MODEL_VERSION}-fallback",
        "as_of": sim_as_of,
        "fallback_active": True,
        "fallback_reason": reason,
        "disabled_roles": list(disabled_roles or []),
        "degraded_dmas": [it["dma_id"] for it in items if it["degraded_mode"]],
        "available_crews": [],
        "latency_ms": round((time.perf_counter() - t0) * 1000.0, 3),
        "items": items,
    }
