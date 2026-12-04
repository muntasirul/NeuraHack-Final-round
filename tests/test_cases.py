from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient

from app.main import create_app


def test_case_full_lifecycle_and_audit_export(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "cases.db")
    with TestClient(app) as client:
        # 1. Create case for DMA-GUL-014 (should auto-link WO-8831).
        r = client.post(
            "/api/v1/cases",
            json={"dma_id": "DMA-GUL-014", "pattern": "night_flow_leak_with_reports", "rank_at_open": 2},
            headers={"X-Operator": "coord_rahim"},
        )
        assert r.status_code == 201
        c = r.json()
        case_id = c["case_id"]
        assert c["wo_id"] == "WO-8831"
        assert c["status"] == "new"

        # 2. Assigning to busy crew CREW-N2 without override fails with 409.
        r_busy = client.post(
            f"/api/v1/cases/{case_id}/assign",
            json={"crew_id": "CREW-N2"},
            headers={"X-Operator": "coord_rahim"},
        )
        assert r_busy.status_code == 409

        # 3. Assign to available crew CREW-N1 succeeds.
        r_assign = client.post(
            f"/api/v1/cases/{case_id}/assign",
            json={"crew_id": "CREW-N1", "note": "Acoustic sweep near Beribadh clinic"},
            headers={"X-Operator": "coord_rahim"},
        )
        assert r_assign.status_code == 200
        assert r_assign.json()["status"] == "assigned"
        assert r_assign.json()["owner_crew_id"] == "CREW-N1"

        # 4. Acknowledge -> Investigate -> Escalate -> Investigate -> Close.
        for action, payload in (
            ("acknowledge", {"note": "Crew acknowledged"}),
            ("investigate", {"note": "Acoustic logger deployed"}),
            ("escalate", {"note": "Need road-cut clearance"}),
            ("investigate", {"note": "Joint clamp approved"}),
            ("close", {"resolution_code": "leak_repaired", "note": "Clamped joint leak"}),
        ):
            tr = client.post(
                f"/api/v1/cases/{case_id}/{action}",
                json=payload,
                headers={"X-Operator": "lead_karim"},
            )
            assert tr.status_code == 200

        # 5. Terminal closed case rejects further transitions with 409.
        r_closed = client.post(
            f"/api/v1/cases/{case_id}/escalate",
            json={"note": "cannot reopen"},
        )
        assert r_closed.status_code == 409

        # 6. Audit timeline & JSON/CSV export.
        detail = client.get(f"/api/v1/cases/{case_id}").json()
        assert detail["case"]["status"] == "closed"
        assert len(detail["audit"]) == 7  # create + assign + 5 transitions

        exp_json = client.get("/api/v1/audit/export?format=json")
        assert exp_json.status_code == 200
        assert len(exp_json.json()) >= 7

        exp_csv = client.get("/api/v1/audit/export?format=csv")
        assert exp_csv.status_code == 200
        assert "entity_id" in exp_csv.text
        assert case_id in exp_csv.text


def test_crew_capacity_enforced_and_override_allowed(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "cap.db")
    with TestClient(app) as client:
        # CREW-N1 has max_jobs_per_shift = 2.
        cids = []
        for dma in ("DMA-GUL-014", "DMA-MDP-007", "DMA-DHN-003"):
            cid = client.post("/api/v1/cases", json={"dma_id": dma}).json()["case_id"]
            cids.append(cid)

        assert client.post(f"/api/v1/cases/{cids[0]}/assign", json={"crew_id": "CREW-N1"}).status_code == 200
        assert client.post(f"/api/v1/cases/{cids[1]}/assign", json={"crew_id": "CREW-N1"}).status_code == 200
        # 3rd assignment hits capacity -> 409 without override_reason.
        assert client.post(f"/api/v1/cases/{cids[2]}/assign", json={"crew_id": "CREW-N1"}).status_code == 409
        # With explicit override_reason -> succeeds and records override.
        r_ov = client.post(
            f"/api/v1/cases/{cids[2]}/assign",
            json={"crew_id": "CREW-N1", "override_reason": "Emergency hospital line"},
        )
        assert r_ov.status_code == 200
        assert "CAPACITY OVERRIDE" in (r_ov.json()["notes"] or "")
