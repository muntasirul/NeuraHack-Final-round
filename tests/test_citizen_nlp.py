from __future__ import annotations

from pathlib import Path
import sqlite3

from app.ingest.loaders import load_csv
from app.intelligence.citizen_nlp import (
    analyze_reports,
    detect_language,
    extract_intents,
    normalize_for_nlp,
    resolve_single_text,
    run_citizen_nlp,
)


def test_language_detection_ignores_noisy_tags(conn: sqlite3.Connection) -> None:
    analysis = analyze_reports(conn, as_of="2025-12-01T18:00:00Z", lookback_hours=120.0)
    by_id = {r["report_id"]: r for r in analysis["reports"]}

    assert by_id["RPT-1003"]["detected_language"] == "bn"
    assert by_id["RPT-1003"]["tag_mismatch"] is True
    assert by_id["RPT-1010"]["detected_language"] == "banglish"
    assert by_id["RPT-1010"]["tag_mismatch"] is True
    assert by_id["RPT-1020"]["detected_language"] == "banglish"
    assert by_id["RPT-1020"]["tag_mismatch"] is True
    assert detect_language("Low pressure near Beribadh WASA line") == "en"


def test_negation_in_bangla_intent() -> None:
    norm = normalize_for_nlp("ধানমন্ডি ২৭ জলাবদ্ধতা না পানি নেই")
    intents = extract_intents(norm)
    assert "no_water" in intents
    assert "waterlogging" not in intents


def test_scenario_b_burst_dedup_and_resolution(
    conn: sqlite3.Connection, data_pack: Path
) -> None:
    known = {r["dma_id"] for r in conn.execute("SELECT dma_id FROM dma_master").fetchall()}
    load_csv(
        conn,
        data_pack / "scenarios" / "scenario_b_report_flood" / "citizen_reports_burst.csv",
        entity="citizen_reports",
        source="scenario_b",
        known_dmas=known,
    )

    analysis = analyze_reports(conn, as_of="2025-12-01T18:00:00Z", lookback_hours=72.0)
    b_reports = [r for r in analysis["reports"] if r["report_id"].startswith("RPT-B-")]
    assert len(b_reports) == 10
    assert all(r["resolved_dma_id"] == "DMA-DHN-003" for r in b_reports)

    nlp_out = run_citizen_nlp(conn, as_of="2025-12-01T18:00:00Z")
    dhn = nlp_out["DMA-DHN-003"]
    assert dhn.features["raw_count"] == 10
    assert dhn.features["unique_cluster_count"] <= 3
    assert dhn.features["incident_count"] == 1
    assert dhn.features["viral_amplification"] is True
    assert dhn.score >= 0.40


def test_ambiguous_mirpur_flagged_for_review(conn: sqlite3.Connection) -> None:
    res = resolve_single_text(conn, text="Mirpur e pani nai", landmark="Mirpur")
    assert res["resolved_dma_id"] is None
    assert res["needs_review"] is True
    assert res["geo_confidence"] <= 0.45


def test_ml_intent_classifier_handles_unseen_banglish() -> None:
    # Unseen Banglish phrasing not present in exact lexicon rules:
    # 'fete' + 'rastay' + 'porche' -> leak_burst; 'uporer' + 'uthe na' + 'force' -> low_pressure
    intents_burst = extract_intents(normalize_for_nlp("road 4 e main pipe fete rastay water porche"))
    assert "leak_burst" in intents_burst

    intents_low = extract_intents(normalize_for_nlp("uporer tolay water uthe na force onek kome gese"))
    assert "low_pressure" in intents_low

