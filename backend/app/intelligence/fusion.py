from __future__ import annotations

import sqlite3
import time
from typing import Any

from app.config import MODEL_VERSION, POLICY_VERSION
from app.db import get_as_of
from app.intelligence.base import RoleOutput, clip01, parse_utc
from app.intelligence.citizen_nlp import run_citizen_nlp
from app.intelligence.explainer import build_explanation
from app.intelligence.fallback import run_fallback
from app.intelligence.hydraulic import run_hydraulic
from app.intelligence.impact_ranker import run_impact_ranker
from app.intelligence.series import daily_series
from app.intelligence.temporal import run_temporal

BASE_WEIGHTS: dict[str, float] = {
    "temporal": 0.35,
    "hydraulic": 0.20,
    "citizen_nlp": 0.20,
    "impact_ranker": 0.25,
}

ALL_QUANT_ROLES = ("temporal", "hydraulic", "citizen_nlp", "impact_ranker")
ELEVATED_THRESHOLD = 0.40

_STEP_TO_CREW_TYPE: dict[str, str | None] = {
    "acoustic_survey_verify": "acoustic_survey",
    "acoustic_verify_and_sensor_check": "acoustic_survey",
    "verification_first": "acoustic_survey",
    "meter_billing_audit": "meter_audit",
    "pressure_survey_and_verify": "pressure_survey",
    "sensor_health_check": "pressure_survey",
    "routine_monitoring": None,
}


def _down_output(role: str, dma_id: str) -> RoleOutput:
    return RoleOutput(
        role=role,
        dma_id=dma_id,
        score=0.0,
        confidence=0.0,
        status="down",
        latency_ms=0.0,
        features={"disabled": True},
        evidence=[],
        flags=["role_disabled"],
    )


def _build_agreement_matrix(role_map: dict[str, RoleOutput]) -> dict[str, dict[str, str]]:
    """Build pairwise agreement/conflict matrix across the 4 quantitative roles."""
    states: dict[str, str] = {}
    for r in ALL_QUANT_ROLES:
        ro = role_map[r]
        if ro.status == "down":
            states[r] = "down"
        elif ro.score >= ELEVATED_THRESHOLD:
            states[r] = "elevated"
        else:
            states[r] = "low"

    matrix: dict[str, dict[str, str]] = {}
    for r1 in ALL_QUANT_ROLES:
        row: dict[str, str] = {}
        for r2 in ALL_QUANT_ROLES:
            if r1 == r2:
                row[r2] = states[r1]
            elif states[r1] == "down" or states[r2] == "down":
                row[r2] = "unavailable"
            elif states[r1] == states[r2]:
                row[r2] = "agree"
            elif (
                (r1 == "citizen_nlp" and r2 in {"temporal", "hydraulic"})
                or (r2 == "citizen_nlp" and r1 in {"temporal", "hydraulic"})
            ):
                row[r2] = "conflict"
            else:
                row[r2] = "neutral"
        matrix[r1] = row
    return matrix


def _available_crews(conn: sqlite3.Connection, as_of: str) -> list[dict[str, Any]]:
    as_of_dt = parse_utc(as_of)
    rows = conn.execute("SELECT * FROM crews ORDER BY crew_id").fetchall()
    avail: list[dict[str, Any]] = []
    for r in rows:
        in_shift = parse_utc(str(r["shift_start"])) <= as_of_dt <= parse_utc(str(r["shift_end"]))
        if str(r["status"]) == "available" and in_shift:
            avail.append(
                {
                    "crew_id": str(r["crew_id"]),
                    "crew_name": str(r["crew_name"]),
                    "crew_type": str(r["crew_type"]),
                    "assignee_role": r["assignee_role"],
                    "shift": str(r["shift"]),
                    "base_zone_code": r["base_zone_code"],
                    "max_jobs_per_shift": int(r["max_jobs_per_shift"]),
                    "remaining_jobs": int(r["max_jobs_per_shift"]),
                }
            )
    return avail


def fuse_and_rank(
    conn: sqlite3.Connection,
    as_of: str | None = None,
    disabled_roles: list[str] | set[str] | None = None,
    model_service_down: bool = False,
) -> dict[str, Any]:
    """Dedicated fusion & conflict policy engine combining Roles 1-5."""
    t0 = time.perf_counter()
    sim_as_of = as_of or get_as_of(conn)
    disabled = {r for r in (disabled_roles or []) if r in ALL_QUANT_ROLES}

    if model_service_down:
        return run_fallback(
            conn,
            as_of=sim_as_of,
            disabled_roles=sorted(disabled),
            reason="model_service_unavailable",
        )

    dmas = conn.execute("SELECT * FROM dma_master ORDER BY dma_id").fetchall()
    dma_ids = [str(r["dma_id"]) for r in dmas]
    dma_meta = {str(r["dma_id"]): r for r in dmas}

    # Execute Roles 1-4 (independently callable, skipping disabled roles).
    if "temporal" in disabled:
        temporal_out = {d: _down_output("temporal", d) for d in dma_ids}
    else:
        temporal_out = run_temporal(conn, sim_as_of)

    if "hydraulic" in disabled:
        hydraulic_out = {d: _down_output("hydraulic", d) for d in dma_ids}
    else:
        hydraulic_out = run_hydraulic(conn, sim_as_of)

    if "citizen_nlp" in disabled:
        citizen_out = {d: _down_output("citizen_nlp", d) for d in dma_ids}
    else:
        citizen_out = run_citizen_nlp(conn, sim_as_of)

    if "impact_ranker" in disabled:
        impact_out = {d: _down_output("impact_ranker", d) for d in dma_ids}
    else:
        try:
            impact_out = run_impact_ranker(
                conn,
                sim_as_of,
                temporal_outputs=temporal_out,
                hydraulic_outputs=hydraulic_out,
                citizen_outputs=citizen_out,
            )
        except Exception:
            return run_fallback(
                conn,
                as_of=sim_as_of,
                disabled_roles=sorted(disabled),
                reason="impact_ranker_runtime_error",
            )

    active_roles = [r for r in ALL_QUANT_ROLES if r not in disabled]
    if not active_roles:
        return run_fallback(
            conn,
            as_of=sim_as_of,
            disabled_roles=sorted(disabled),
            reason="all_intelligence_roles_down",
        )

    total_w = sum(BASE_WEIGHTS[r] for r in active_roles)
    norm_weights = {
        r: (round(BASE_WEIGHTS[r] / total_w, 4) if r in active_roles else 0.0)
        for r in ALL_QUANT_ROLES
    }

    role_latencies = {
        "temporal": round(
            sum(o.latency_ms for o in temporal_out.values()), 3
        ),
        "hydraulic": round(
            sum(o.latency_ms for o in hydraulic_out.values()), 3
        ),
        "citizen_nlp": round(
            sum(o.latency_ms for o in citizen_out.values()), 3
        ),
        "impact_ranker": round(
            sum(o.latency_ms for o in impact_out.values()), 3
        ),
    }

    items: list[dict[str, Any]] = []
    policy_events: list[str] = []

    for dma_id in dma_ids:
        meta = dma_meta[dma_id]
        t_ro = temporal_out[dma_id]
        h_ro = hydraulic_out[dma_id]
        c_ro = citizen_out[dma_id]
        i_ro = impact_out[dma_id]

        role_map = {
            "temporal": t_ro,
            "hydraulic": h_ro,
            "citizen_nlp": c_ro,
            "impact_ranker": i_ro,
        }
        agreement_matrix = _build_agreement_matrix(role_map)

        t_feat = t_ro.features
        h_feat = h_ro.features
        c_feat = c_ro.features

        temporal_elevated = t_ro.status != "down" and (
            t_ro.score >= ELEVATED_THRESHOLD
            or float(t_feat.get("leak_probability", 0.0)) >= 0.50
        )
        hydraulic_elevated = h_ro.status != "down" and h_ro.score >= ELEVATED_THRESHOLD
        citizen_elevated = c_ro.status != "down" and c_ro.score >= ELEVATED_THRESHOLD

        is_billing = bool(t_ro.status != "down" and t_feat.get("billing_artifact"))
        is_combined_heat_leak = bool(
            t_ro.status != "down" and t_feat.get("combined_heat_and_leak")
        )
        feed_state = (
            str(h_feat.get("feed_state", "no_sensor"))
            if h_ro.status != "down"
            else "unknown"
        )
        is_degraded_feed = feed_state in {"stale", "offline"}
        has_recent_reports = bool(
            c_ro.status != "down" and int(c_feat.get("raw_count", 0)) >= 1
        )

        # Conflict detection.
        reports_vs_scada_conflict = bool(
            citizen_elevated
            and (not temporal_elevated)
            and (not hydraulic_elevated)
            and (t_ro.status != "down" or h_ro.status != "down")
        )
        open_leak_wo = bool(
            h_ro.status != "down"
            and h_feat.get("primary_wo")
            and h_feat["primary_wo"].get("type") == "suspected_leak"
        )
        billing_vs_wo_conflict = bool(is_billing and open_leak_wo)

        conflict_detected = bool(reports_vs_scada_conflict or billing_vs_wo_conflict)
        conflict_reason: str | None = None
        if reports_vs_scada_conflict:
            conflict_reason = "reports_vs_scada_conflict"
        elif billing_vs_wo_conflict:
            conflict_reason = "billing_artifact_vs_open_leak_wo"

        # Pattern classification (first match wins, preserving underlying_pattern).
        if is_billing:
            underlying_pattern = "billing_artifact"
        elif is_combined_heat_leak:
            underlying_pattern = "combined_heat_and_leak"
        elif temporal_elevated and has_recent_reports:
            underlying_pattern = "night_flow_leak_with_reports"
        elif temporal_elevated:
            underlying_pattern = "night_flow_leak_unverified"
        elif reports_vs_scada_conflict or citizen_elevated:
            underlying_pattern = "report_driven_unverified"
        else:
            underlying_pattern = "normal_monitoring"

        if is_billing:
            pattern = "billing_artifact"
        elif is_combined_heat_leak:
            pattern = "combined_heat_and_leak"
        elif is_degraded_feed:
            pattern = "degraded_stale_pressure"
        else:
            pattern = underlying_pattern

        # Weighted fusion score across active roles.
        weighted_sum = sum(
            norm_weights[r] * role_map[r].score for r in active_roles
        )
        priority_score = 100.0 * weighted_sum

        # Effective role confidences (applying Scenario B hydraulic confidence penalty).
        eff_confs: dict[str, float] = {}
        for r in active_roles:
            c_val = role_map[r].confidence
            if r == "hydraulic" and reports_vs_scada_conflict:
                c_val = clip01(c_val * 0.60)
            eff_confs[r] = c_val

        # Policy rules A / B / C / D / E.
        excavation_suppressed = False
        safe_next_step = "routine_monitoring"

        if pattern == "billing_artifact":
            priority_score *= 0.30
            safe_next_step = "meter_billing_audit"
            excavation_suppressed = True
            policy_events.append("policy_a_billing_artifact")
        elif reports_vs_scada_conflict:
            safe_next_step = "verification_first"
            # Prevent unverified report flood from outranking confirmed SCADA leaks.
            priority_score = min(priority_score, 58.0)
            policy_events.append("policy_b_report_flood_conflict")
        elif is_degraded_feed:
            if underlying_pattern in {
                "night_flow_leak_with_reports",
                "night_flow_leak_unverified",
                "combined_heat_and_leak",
            }:
                safe_next_step = "acoustic_verify_and_sensor_check"
            else:
                safe_next_step = "sensor_health_check"
            policy_events.append(f"policy_c_degraded_{feed_state}")
        elif pattern in {
            "combined_heat_and_leak",
            "night_flow_leak_with_reports",
            "night_flow_leak_unverified",
        }:
            safe_next_step = "acoustic_survey_verify"
            if pattern == "combined_heat_and_leak":
                policy_events.append("policy_d_combined_heat_and_leak")
        elif pattern == "report_driven_unverified":
            safe_next_step = "verification_first"

        # Aggregate confidence + strict safety caps + transparent drivers.
        mean_conf = sum(eff_confs.values()) / len(eff_confs)
        elevated_cnt = sum(
            1
            for r in active_roles
            if role_map[r].score >= ELEVATED_THRESHOLD
        )
        confidence_drivers: list[str] = [
            f"{len(active_roles)}/4 intelligence roles active (mean {round(mean_conf * 100)}%)"
        ]
        if conflict_detected:
            agree_factor = 0.70
            confidence_drivers.append("×0.70 signal conflict penalty")
        elif elevated_cnt >= 2 or elevated_cnt == 0:
            agree_factor = 0.98
            confidence_drivers.append(
                "Cross-role corroboration (×0.98)"
                if elevated_cnt >= 2
                else "Consistent normal monitoring (×0.98)"
            )
        else:
            agree_factor = 0.94
            confidence_drivers.append("Single-role elevation (×0.94)")
        coverage_factor = (len(active_roles) / 4.0) ** 0.5
        if len(active_roles) < 4:
            confidence_drivers.append(f"Coverage factor ×{coverage_factor:.2f} (role down)")
        confidence = clip01(mean_conf * agree_factor * coverage_factor)

        if feed_state == "live":
            confidence_drivers.append("Live pressure telemetry verified")
        elif feed_state == "no_sensor":
            confidence_drivers.append("No dedicated pressure sensor (hydraulics capped)")

        if feed_state == "offline":
            confidence = min(confidence, 0.40)
            confidence_drivers.append("Hard safety cap ≤40% (offline telemetry)")
        elif feed_state == "stale":
            confidence = min(confidence, 0.55)
            confidence_drivers.append("Hard safety cap ≤55% (stale telemetry)")
        elif pattern == "billing_artifact":
            confidence = min(confidence, 0.70)
            confidence_drivers.append("Billing artifact cap ≤70% (audit review)")

        review_required = bool(
            conflict_detected
            or is_degraded_feed
            or len(disabled) > 0
            or confidence < 0.60
            or pattern in {"billing_artifact", "report_driven_unverified"}
        )

        # Fetch last known metric reading + original timestamp + separate overlay timestamp.
        bundle = daily_series(conn, dma_id, sim_as_of)
        last_known = bundle.current.to_dict() if bundle.current else None
        obs_ts = bundle.current.ts if bundle.current else sim_as_of

        # Reflect adjusted hydraulic confidence in serialized role map if Scenario B applied.
        serialized_roles = {r: role_map[r].to_dict() for r in ALL_QUANT_ROLES}
        if "hydraulic" in eff_confs:
            serialized_roles["hydraulic"]["effective_confidence"] = round(
                eff_confs["hydraulic"], 4
            )

        items.append(
            {
                "dma_id": dma_id,
                "dma_name": str(meta["name"]),
                "zone_code": str(meta["zone_code"]),
                "priority_score": round(priority_score, 2),
                "confidence": round(confidence, 3),
                "confidence_drivers": confidence_drivers,
                "review_required": review_required,
                "auto_dispatch": False,
                "fallback_active": False,
                "degraded_mode": is_degraded_feed,
                "excavation_suppressed": excavation_suppressed,
                "pattern": pattern,
                "underlying_pattern": underlying_pattern,
                "safe_next_step": safe_next_step,
                "conflict_detected": conflict_detected,
                "conflict_reason": conflict_reason,
                "agreement_matrix": agreement_matrix,
                "weights": norm_weights,
                "disabled_roles": sorted(disabled),
                "observation_ts": obs_ts,
                "overlay_ts": bundle.overlay_ts,
                "overlay_flags": list(bundle.overlay_flags),
                "last_known_metrics": last_known,
                "roles": serialized_roles,
            }
        )

    # Sort deterministically: highest score first, ties broken by dma_id.
    items.sort(key=lambda x: (-x["priority_score"], x["dma_id"]))

    # Constrained crew allocation from live shift capacity.
    crews_avail = _available_crews(conn, sim_as_of)
    for idx, item in enumerate(items, start=1):
        item["rank"] = idx
        needed_type = _STEP_TO_CREW_TYPE.get(item["safe_next_step"])
        if needed_type is None:
            item["crew_recommendation"] = "no crew required — routine monitoring"
            item["recommended_crew_id"] = None
            continue

        chosen = None
        for c in crews_avail:
            if c["crew_type"] == needed_type and c["remaining_jobs"] > 0:
                chosen = c
                break

        if chosen is not None:
            chosen["remaining_jobs"] -= 1
            item["crew_recommendation"] = (
                f"{chosen['crew_id']} ({chosen['crew_name']}) — human approval required"
            )
            item["recommended_crew_id"] = chosen["crew_id"]
        else:
            item["crew_recommendation"] = (
                "queued — no crew available (next shift not in data)"
            )
            item["recommended_crew_id"] = None

    # Role 5: Grounded bilingual explanation for every ranked item.
    explainer_latency = 0.0
    for item in items:
        exp = build_explanation(item)
        explainer_latency += float(exp.get("latency_ms", 0.0))
        item["explanation"] = exp
    role_latencies["explainer"] = round(explainer_latency, 3)

    return {
        "policy_version": POLICY_VERSION,
        "model_version": MODEL_VERSION,
        "as_of": sim_as_of,
        "fallback_active": False,
        "fallback_reason": None,
        "disabled_roles": sorted(disabled),
        "degraded_dmas": [it["dma_id"] for it in items if it["degraded_mode"]],
        "available_crews": crews_avail,
        "role_latencies_ms": role_latencies,
        "policy_events": policy_events,
        "latency_ms": round((time.perf_counter() - t0) * 1000.0, 3),
        "items": items,
    }
