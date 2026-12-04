from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient

from app.main import create_app


def test_chaos_toggles_and_db_failure_snapshot(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "chaos.db")
    with TestClient(app) as client:
        # 1. Model service down -> fallback ranker active.
        assert client.post("/api/v1/chaos/model-service", json={"down": True}).status_code == 200
        p_fb = client.get("/api/v1/priorities").json()
        assert p_fb["fallback_active"] is True
        assert all(it["review_required"] is True for it in p_fb["items"])
        assert client.get("/api/v1/health").json()["components"]["model_service"] == "fallback"
        assert client.post("/api/v1/chaos/model-service", json={"down": False}).status_code == 200

        # 2. Single role disabled -> gap surfaced.
        assert (
            client.post("/api/v1/chaos/role", json={"role": "citizen_nlp", "disabled": True}).status_code
            == 200
        )
        p_role = client.get("/api/v1/priorities").json()
        assert p_role["disabled_roles"] == ["citizen_nlp"]
        assert client.get("/api/v1/health").json()["components"]["roles"]["citizen_nlp"] == "down"
        assert (
            client.post("/api/v1/chaos/role", json={"role": "citizen_nlp", "disabled": False}).status_code
            == 200
        )

        # 3. DB failure -> reads served from cached snapshot with degraded_read_only=True; writes -> 503.
        assert client.post("/api/v1/chaos/db", json={"fail": True}).status_code == 200
        p_snap = client.get("/api/v1/priorities")
        assert p_snap.status_code == 200
        assert p_snap.json()["degraded_read_only"] is True
        assert len(p_snap.json()["items"]) == 8

        health = client.get("/api/v1/health").json()
        assert health["status"] == "degraded"
        assert health["components"]["db"] == "down_snapshot_fallback"

        # Writes must fail safely with 503 during DB outage.
        w_case = client.post("/api/v1/cases", json={"dma_id": "DMA-GUL-014"})
        assert w_case.status_code == 503
        w_ing = client.post("/api/v1/ingest/metrics", json={"rows": []})
        assert w_ing.status_code == 503

        # Restore DB -> writes work again.
        assert client.post("/api/v1/chaos/db", json={"fail": False}).status_code == 200
        assert client.post("/api/v1/cases", json={"dma_id": "DMA-GUL-014"}).status_code == 201
