from __future__ import annotations

import time
from typing import Any

_FORBIDDEN_PHRASES = (
    "theft",
    "steal",
    "illegal use",
    "fraud",
    "চুরি",
    "অবৈধ",
    "shut off",
    "valve close",
    "auto-dispatch",
    "billing change",
)

_EN_TO_BN_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")

_PATTERN_LABELS = {
    "night_flow_leak_with_reports": "Suspected physical loss — night-flow uplift with citizen report cluster",
    "night_flow_leak_unverified": "Suspected physical loss — night-flow uplift (needs field verification)",
    "report_driven_unverified": "Report-driven unusual pattern — SCADA flat (verification-first)",
    "billing_artifact": "Billing cycle data artifact — unusual metered spike (not physical loss)",
    "combined_heat_and_leak": "Combined stress — daytime heat demand surge plus persistent suspected loss",
    "degraded_stale_pressure": "Degraded telemetry — stale/offline pressure feed (reduced certainty)",
    "normal_monitoring": "Normal monitoring — no elevated loss pattern",
}

_NEXT_STEP_TEXT = {
    "acoustic_survey_verify": "Acoustic survey crew — verify suspected loss before excavation",
    "acoustic_verify_and_sensor_check": "Acoustic survey verification alongside pressure sensor health check (needs verification)",
    "verification_first": "Verification-first field check — confirm citizen reports before committing repair crew",
    "meter_billing_audit": "Meter and billing audit review — physical excavation suppressed",
    "pressure_survey_and_verify": "Pressure telemetry recovery and manual verification before crew commitment",
    "sensor_health_check": "Inspect delayed/offline pressure sensor before acting on telemetry",
    "routine_monitoring": "Continue routine DMA monitoring; no field action needed",
}

_NEXT_STEP_BN = {
    "acoustic_survey_verify": "শব্দ শনাক্তকারী যন্ত্র দিয়ে পাইপে সম্ভাব্য লিক আছে কি না যাচাই করতে মাঠে দল পাঠানোর আগে সমন্বয়কারীর অনুমোদন নিন",
    "acoustic_verify_and_sensor_check": "পানির চাপের সেন্সর পরীক্ষা ও শব্দ শনাক্তকারী দল দিয়ে সম্ভাব্য লিক যাচাই করুন",
    "verification_first": "মেরামত দল পাঠানোর আগে প্রাথমিক মাঠ-পর্যায়ের যাচাই সম্পন্ন করুন",
    "meter_billing_audit": "খনন কাজ স্থগিত রেখে মিটার ও বিলিং তথ্য পর্যালোচনা করুন",
    "pressure_survey_and_verify": "সেন্সর সংযোগ পুনরুদ্ধার ও প্রাথমিক যাচাই সম্পন্ন করুন",
    "sensor_health_check": "চাপ সেন্সরের তথ্য সচল আছে কি না পরীক্ষা করুন",
    "routine_monitoring": "নিয়মিত পর্যবেক্ষণ অব্যাহত রাখুন",
}


def to_bn_digits(value: str | int | float) -> str:
    """Translate ASCII digits to Bangla numerals."""
    return str(value).translate(_EN_TO_BN_DIGITS)


def assert_safe(text: str) -> None:
    """Raise ValueError if text violates safe-wording or non-punitive guardrails."""
    lowered = text.lower()
    for phrase in _FORBIDDEN_PHRASES:
        if phrase in lowered:
            raise ValueError(f"Unsafe wording detected: forbidden phrase {phrase!r}")


def _confidence_label_bn(conf: float) -> str:
    if conf >= 0.75:
        return "উচ্চ"
    if conf >= 0.50:
        return "মাঝারি"
    return "কম"


def build_explanation(item: dict[str, Any]) -> dict[str, Any]:
    """Role 5: Grounded bilingual explanation bound strictly to stored/fused fields."""
    t0 = time.perf_counter()

    dma_id = str(item["dma_id"])
    dma_name = str(item["dma_name"])
    rank = int(item["rank"])
    pattern = str(item["pattern"])
    underlying = str(item.get("underlying_pattern", pattern))
    confidence = float(item["confidence"])
    safe_next_step_code = str(item["safe_next_step"])
    degraded = bool(item.get("degraded_mode", False))
    fallback_active = bool(item.get("fallback_active", False))
    conflict_detected = bool(item.get("conflict_detected", False))
    conflict_reason = item.get("conflict_reason")
    disabled_roles: list[str] = list(item.get("disabled_roles") or [])

    roles: dict[str, Any] = item.get("roles") or {}
    t_feat = (roles.get("temporal") or {}).get("features") or {}
    h_feat = (roles.get("hydraulic") or {}).get("features") or {}
    c_feat = (roles.get("citizen_nlp") or {}).get("features") or {}
    i_feat = (roles.get("impact_ranker") or {}).get("features") or {}

    # Grounded evidence list (strictly referencing fields present in `item`).
    evidence: list[dict[str, Any]] = []
    nf_uplift_pct = t_feat.get("nf_uplift_pct")
    base_days = t_feat.get("baseline_days", 28)
    if nf_uplift_pct is not None:
        uplift_num = round(float(nf_uplift_pct) * 100.0, 1)
        evidence.append(
            {
                "text": f"Night flow {uplift_num:+.1f}% vs {base_days}d baseline ({t_feat.get('current_night_flow_kl_h')} vs {t_feat.get('baseline_night_flow_kl_h')} kL/h)",
                "field": "roles.temporal.features.nf_uplift_pct",
                "value": uplift_num,
            }
        )

    cur_al = t_feat.get("current_apparent_loss_kl")
    al_excess = t_feat.get("al_excess_kl")
    if cur_al is not None and al_excess is not None:
        evidence.append(
            {
                "text": f"Apparent loss {float(cur_al):.1f} kL/day (excess {float(al_excess):+.1f} kL/day vs baseline)",
                "field": "roles.temporal.features.al_excess_kl",
                "value": round(float(al_excess), 1),
            }
        )

    raw_cnt = int(c_feat.get("raw_count", 0) or 0)
    uniq_cnt = int(c_feat.get("unique_cluster_count", 0) or 0)
    recent_6h = int(c_feat.get("recent_6h_raw", 0) or 0)
    if raw_cnt > 0:
        evidence.append(
            {
                "text": f"{raw_cnt} citizen report(s) ({recent_6h} in 6h) collapsed to {uniq_cnt} unique cluster(s)",
                "field": "roles.citizen_nlp.features.unique_cluster_count",
                "value": uniq_cnt,
            }
        )

    primary_wo = h_feat.get("primary_wo")
    if primary_wo:
        evidence.append(
            {
                "text": f"{primary_wo['wo_id']} ({primary_wo['type']}) open {int(round(float(primary_wo['age_days'])))}d",
                "field": "roles.hydraulic.features.primary_wo.wo_id",
                "value": primary_wo["wo_id"],
            }
        )

    loss_band = i_feat.get("loss_band_kl_day") or [0.0, 0.0]
    nearest_site = i_feat.get("nearest_site")
    impact_parts = [f"Suspected NRW band {loss_band[0]:.0f}-{loss_band[1]:.0f} kL/day"]
    if nearest_site and nearest_site.get("dma_id") == dma_id:
        impact_parts.append(
            f"{nearest_site['site_type']} ({nearest_site['name']}) within {nearest_site['distance_m']}m"
        )
    pop_est = i_feat.get("population_est")
    if pop_est:
        impact_parts.append(f"est. population {int(pop_est):,}")
    impact_summary = "; ".join(impact_parts)

    # Caveats.
    caveats: list[str] = []
    feed_state = h_feat.get("feed_state", "no_sensor")
    lag_min = h_feat.get("lag_minutes")
    last_live = h_feat.get("last_live_at")
    if feed_state in {"stale", "offline"} and lag_min is not None:
        hhmm = str(last_live)[11:16] if last_live else "unknown"
        caveats.append(
            f"Pressure feed delayed {int(round(float(lag_min)))} min (rank frozen {hhmm}Z; status: {feed_state})"
        )
    if conflict_detected and conflict_reason == "reports_vs_scada_conflict":
        caveats.append(
            "Signal conflict: citizen report spike observed while SCADA night flow and hydraulic stress remain flat; needs verification"
        )
    elif conflict_detected and conflict_reason == "billing_artifact_vs_open_leak_wo":
        caveats.append(
            "Signal conflict: billing_batch negative apparent loss coincides with an open work order; verify meter ledger before field excavation"
        )
    if c_feat.get("viral_amplification"):
        caveats.append(
            f"Social amplification dampened: {raw_cnt} raw posts merged into {uniq_cnt} unique cluster(s)"
        )
    if "estimated" in (t_feat.get("data_quality_flags") or []):
        caveats.append("Latest metric row carries estimated quality flag")
    if disabled_roles:
        caveats.append(
            f"Intelligence role gap: {', '.join(disabled_roles)} unavailable; weights re-normalized across remaining roles"
        )
    if fallback_active:
        caveats.append(
            "Model service unavailable: deterministic fallback ranker active with reduced confidence"
        )

    # Multi-cause narrative (Scenario D or active heat surge).
    multi_cause_narrative: str | None = None
    if pattern == "combined_heat_and_leak" or (
        t_feat.get("combined_heat_and_leak") is True
    ):
        demand_ex = float(t_feat.get("demand_excess_kl", 0.0))
        al_ex = float(t_feat.get("al_excess_kl", 0.0))
        uplift_pct_val = float(t_feat.get("nf_uplift_pct", 0.0)) * 100.0
        multi_cause_narrative = (
            f"Two concurrent drivers separated: (1) daytime heat demand surge added "
            f"+{demand_ex:.1f} kL/day metered consumption (day-over-day night flow stable at "
            f"{float(t_feat.get('dod_nf_pct', 0.0)) * 100:+.1f}%), while (2) persistent overnight "
            f"suspected loss remains elevated at {uplift_pct_val:+.1f}% night-flow uplift "
            f"(+{al_ex:.1f} kL/day excess apparent loss)."
        )
    elif t_feat.get("demand_surge") is True:
        demand_ex = float(t_feat.get("demand_excess_kl", 0.0))
        multi_cause_narrative = (
            f"Daytime demand surge (+{demand_ex:.1f} kL/day metered with matching inflow rise) "
            f"while overnight minimum flow stayed stable; unusual pattern does not indicate physical loss."
        )

    # Alternatives considered.
    alternatives: list[str] = []
    if pattern == "billing_artifact":
        alternatives.append(
            "Physical leak excavation considered and suppressed because inflow remained stable while metered consumption jumped (negative apparent loss)."
        )
        alternatives.append(
            "Deferred acoustic dispatch in favor of meter/billing ledger verification."
        )
    elif pattern == "report_driven_unverified":
        alternatives.append(
            "Immediate leak-repair crew commitment deferred because SCADA night flow and pressure telemetry stayed flat."
        )
        alternatives.append(
            "Escalating raw social volume directly was rejected; reports were deduplicated to avoid viral over-certainty."
        )
    elif pattern == "degraded_stale_pressure":
        alternatives.append(
            f"Treating underlying pattern ({underlying}) with high certainty rejected due to {feed_state} pressure feed; confidence capped."
        )
        alternatives.append(
            "Retained last known readings and original observation timestamp instead of extrapolating missing telemetry."
        )
    elif pattern == "combined_heat_and_leak":
        alternatives.append(
            "Dismissing the full inflow increase as daytime heat demand was rejected because overnight night flow remains persistently elevated."
        )
    else:
        alternatives.append(
            "Direct excavation deferred pending acoustic verification to reduce unnecessary street cuts."
        )

    # Human decisions required.
    human_decisions = [
        "Confirm whether to assign the recommended field crew given live shift constraints.",
        "Validate field evidence before authorizing any excavation or follow-up work order.",
        "Record verification outcome, resolution code, or false-positive note in the case audit log.",
    ]

    # Grounded Bangla alert (বাংলা সতর্কবার্তা).
    bn_parts: list[str] = []
    if raw_cnt > 0:
        bn_parts.append(
            f"{dma_name} ({dma_id}) এলাকায় মোট {to_bn_digits(raw_cnt)}টি নাগরিক অভিযোগ পাওয়া গেছে "
            f"(যাচাইকৃত স্বতন্ত্র গুচ্ছ {to_bn_digits(uniq_cnt)}টি)।"
        )
    else:
        bn_parts.append(f"{dma_name} ({dma_id}) এলাকায় অস্বাভাবিক পানির প্রবাহের ধরন পর্যবেক্ষণ করা হয়েছে।")

    if pattern == "billing_artifact":
        bn_parts.append(
            f"বিলিং ব্যাচের কারণে মিটারকৃত ব্যবহার অস্বাভাবিকভাবে বেড়েছে (আপাত ক্ষতি {to_bn_digits(round(float(cur_al or 0.0), 1))} কিলোলিটার/দিন), "
            f"তবে মূল প্রবাহ স্থির থাকায় এটি সম্ভাব্য পাইপ লিক নয়।"
        )
    elif nf_uplift_pct is not None:
        uplift_bn = to_bn_digits(round(float(nf_uplift_pct) * 100.0, 1))
        bn_parts.append(
            f"রাতে পানির প্রবাহ স্বাভাবিকের চেয়ে {uplift_bn}% পরিবর্তন হয়েছে "
            f"(সম্ভাব্য ক্ষতি {to_bn_digits(int(round(loss_band[0])))}–{to_bn_digits(int(round(loss_band[1])))} কিলোলিটার/দিন)।"
        )

    if pattern == "combined_heat_and_leak" and t_feat.get("demand_excess_kl") is not None:
        bn_parts.append(
            f"দিনের অতিরিক্ত চাহিদা (+{to_bn_digits(round(float(t_feat['demand_excess_kl']), 1))} কিলোলিটার/দিন) "
            f"এবং রাতের স্থায়ী সম্ভাব্য লিক আলাদাভাবে চিহ্নিত হয়েছে।"
        )

    if degraded and lag_min is not None:
        bn_parts.append(
            f"পানির চাপের সেন্সর থেকে তথ্য আসতে {to_bn_digits(int(round(float(lag_min))))} মিনিট দেরি হচ্ছে ({feed_state})।"
        )

    bn_parts.append(
        f"এই মূল্যায়নের ওপর আস্থা {_confidence_label_bn(confidence)} ({to_bn_digits(int(round(confidence * 100)))}%)।"
    )
    bn_parts.append(
        f"পরবর্তী নিরাপদ পদক্ষেপ: {_NEXT_STEP_BN.get(safe_next_step_code, 'মাঠ-পর্যায়ে যাচাই সম্পন্ন করুন')}।"
    )
    bangla_alert = " ".join(bn_parts)

    headline = f"PRIORITY CASE: {dma_id} | Rank #{rank}"
    pattern_label = _PATTERN_LABELS.get(pattern, "Unusual pattern — needs verification")
    next_step_desc = _NEXT_STEP_TEXT.get(
        safe_next_step_code, "Needs verification by control-room operator"
    )

    # Validate every emitted text field against safe-wording guardrails.
    texts_to_check = [
        headline,
        pattern_label,
        impact_summary,
        next_step_desc,
        bangla_alert,
        *(e["text"] for e in evidence),
        *caveats,
        *alternatives,
        *human_decisions,
    ]
    if multi_cause_narrative:
        texts_to_check.append(multi_cause_narrative)
    for txt in texts_to_check:
        assert_safe(txt)

    return {
        "role": "explainer",
        "latency_ms": round((time.perf_counter() - t0) * 1000.0, 3),
        "headline": headline,
        "pattern": pattern,
        "pattern_label": pattern_label,
        "underlying_pattern": underlying,
        "evidence": evidence,
        "impact": impact_summary,
        "safe_next_step": safe_next_step_code,
        "safe_next_step_text": next_step_desc,
        "caveats": caveats,
        "alternatives_considered": alternatives,
        "human_decisions": human_decisions,
        "multi_cause_narrative": multi_cause_narrative,
        "bangla_alert": bangla_alert,
    }
