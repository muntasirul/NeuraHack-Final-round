from __future__ import annotations

import sqlite3

from app.intelligence.fusion import fuse_and_rank


def test_fallback_ranker_when_model_service_down(conn: sqlite3.Connection) -> None:
    res = fuse_and_rank(conn, as_of="2025-12-01T18:00:00Z", model_service_down=True)
    assert res["fallback_active"] is True
    assert res["fallback_reason"] == "model_service_unavailable"

    top2 = {res["items"][0]["dma_id"], res["items"][1]["dma_id"]}
    assert top2 == {"DMA-GUL-014", "DMA-MDP-007"}

    for it in res["items"]:
        assert it["fallback_active"] is True
        assert it["review_required"] is True
        assert it["confidence"] <= 0.50
        assert it["auto_dispatch"] is False


def test_role_down_renormalizes_weights_and_surfaces_gap(
    conn: sqlite3.Connection,
) -> None:
    full = fuse_and_rank(conn, as_of="2025-12-01T18:00:00Z")
    degraded = fuse_and_rank(
        conn, as_of="2025-12-01T18:00:00Z", disabled_roles=["citizen_nlp"]
    )

    assert degraded["disabled_roles"] == ["citizen_nlp"]
    full_gul = next(it for it in full["items"] if it["dma_id"] == "DMA-GUL-014")
    deg_gul = next(it for it in degraded["items"] if it["dma_id"] == "DMA-GUL-014")

    assert deg_gul["weights"]["citizen_nlp"] == 0.0
    assert abs(sum(deg_gul["weights"].values()) - 1.0) < 1e-3
    assert deg_gul["roles"]["citizen_nlp"]["status"] == "down"
    assert deg_gul["confidence"] < full_gul["confidence"]
    assert deg_gul["review_required"] is True
    assert any("citizen_nlp" in c for c in deg_gul["explanation"]["caveats"])


def test_all_roles_affect_scores(conn: sqlite3.Connection) -> None:
    full = fuse_and_rank(conn, as_of="2025-12-01T18:00:00Z")
    full_scores = {it["dma_id"]: it["priority_score"] for it in full["items"]}

    for role in ("temporal", "hydraulic", "citizen_nlp", "impact_ranker"):
        ablation = fuse_and_rank(
            conn, as_of="2025-12-01T18:00:00Z", disabled_roles=[role]
        )
        ab_scores = {it["dma_id"]: it["priority_score"] for it in ablation["items"]}
        assert ab_scores != full_scores, f"Disabling {role} had no effect on scores"
