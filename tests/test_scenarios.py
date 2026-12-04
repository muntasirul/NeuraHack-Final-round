from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient

from app.main import create_app


def test_all_scenario_replays_via_api(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "scenarios.db")
    with TestClient(app) as client:
        # Scenario A (Billing Spike on DMA-JTR-002).
        r_a = client.post("/api/v1/scenarios/a/replay")
        assert r_a.status_code == 200
        p_a = {it["dma_id"]: it for it in client.get("/api/v1/priorities").json()["items"]}
        assert p_a["DMA-JTR-002"]["pattern"] == "billing_artifact"
        assert p_a["DMA-JTR-002"]["excavation_suppressed"] is True

        # Reset -> Scenario B (Report Flood on DMA-DHN-003).
        assert client.post("/api/v1/scenarios/reset/replay").status_code == 200
        assert client.post("/api/v1/scenarios/b/replay").status_code == 200
        p_b = {it["dma_id"]: it for it in client.get("/api/v1/priorities").json()["items"]}
        assert p_b["DMA-DHN-003"]["pattern"] == "report_driven_unverified"
        assert p_b["DMA-DHN-003"]["safe_next_step"] == "verification_first"
        assert p_b["DMA-DHN-003"]["review_required"] is True

        # Stack Scenario C on top of B (B+C combined tie-breaker!).
        assert client.post("/api/v1/scenarios/c/replay").status_code == 200
        p_bc = {it["dma_id"]: it for it in client.get("/api/v1/priorities").json()["items"]}
        assert p_bc["DMA-DHN-003"]["pattern"] == "report_driven_unverified"
        assert p_bc["DMA-GUL-014"]["pattern"] == "degraded_stale_pressure"
        assert p_bc["DMA-GUL-014"]["confidence"] <= 0.55
        assert p_bc["DMA-MDP-007"]["pattern"] == "degraded_stale_pressure"
        assert p_bc["DMA-MDP-007"]["confidence"] <= 0.40

        # Direct B+C combined replay button after reset.
        assert client.post("/api/v1/scenarios/reset/replay").status_code == 200
        assert client.post("/api/v1/scenarios/bc/replay").status_code == 200
        st = client.get("/api/v1/scenarios/state").json()
        assert "bc" in st["applied_scenarios"]
        assert st["global_ingest_status"] == "degraded"

        # Reset -> Scenario D (Combined heat + leak on DMA-MDP-007).
        assert client.post("/api/v1/scenarios/reset/replay").status_code == 200
        assert client.post("/api/v1/scenarios/d/replay").status_code == 200
        p_d = {it["dma_id"]: it for it in client.get("/api/v1/priorities").json()["items"]}
        assert p_d["DMA-MDP-007"]["pattern"] == "combined_heat_and_leak"
        assert p_d["DMA-MDP-007"]["explanation"]["multi_cause_narrative"] is not None

        # Reset -> Open case on GUL-014 -> Scenario E closes WO-8831 & case and drops rank!
        assert client.post("/api/v1/scenarios/reset/replay").status_code == 200
        before_gul = next(
            it for it in client.get("/api/v1/priorities").json()["items"] if it["dma_id"] == "DMA-GUL-014"
        )
        cid = client.post("/api/v1/cases", json={"dma_id": "DMA-GUL-014"}).json()["case_id"]
        assert client.post(f"/api/v1/cases/{cid}/assign", json={"crew_id": "CREW-N1"}).status_code == 200

        r_e = client.post("/api/v1/scenarios/e/replay")
        assert r_e.status_code == 200
        assert r_e.json()["work_order"]["assignee_role"] == "crew_lead_night"
        assert cid in r_e.json()["closed_cases"]

        after_gul = next(
            it for it in client.get("/api/v1/priorities").json()["items"] if it["dma_id"] == "DMA-GUL-014"
        )
        assert after_gul["pattern"] == "normal_monitoring"
        assert after_gul["rank"] > before_gul["rank"]

        # Invalid ingest replay button.
        r_inv = client.post("/api/v1/scenarios/invalid/replay")
        assert r_inv.status_code == 200
        assert r_inv.json()["ingest"]["rejected"] == 6
