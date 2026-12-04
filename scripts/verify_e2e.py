from __future__ import annotations

import argparse
import sys
import httpx


def main() -> None:
    parser = argparse.ArgumentParser(description="End-to-end Pre-Demo Checklist verification against live server.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()

    with httpx.Client(base_url=args.base_url, timeout=15.0) as c:
        # 0. Frontend SPA & Health
        r_ui = c.get("/")
        assert r_ui.status_code == 200 and "NRW Command Platform" in r_ui.text
        print("[PASS] 0. Operator SPA served at /")

        # 1. Reset Baseline -> GUL & MDP top 2, CREW-N1 recommended
        assert c.post("/api/v1/scenarios/reset/replay").status_code == 200
        p0 = c.get("/api/v1/priorities").json()
        top2 = {p0["items"][0]["dma_id"], p0["items"][1]["dma_id"]}
        assert top2 == {"DMA-GUL-014", "DMA-MDP-007"}, top2
        assert p0["items"][0]["recommended_crew_id"] == "CREW-N1"
        assert p0["items"][1]["recommended_crew_id"] == "CREW-N1"
        print("[PASS] 1. Baseline reset: DMA-GUL-014 & DMA-MDP-007 top 2 with CREW-N1 constraint")

        # 2. Scenario A -> Billing Artifact suppresses excavation
        assert c.post("/api/v1/scenarios/a/replay").status_code == 200
        pa = {it["dma_id"]: it for it in c.get("/api/v1/priorities").json()["items"]}
        assert pa["DMA-JTR-002"]["pattern"] == "billing_artifact"
        assert pa["DMA-JTR-002"]["excavation_suppressed"] is True
        print("[PASS] 2. Scenario A: DMA-JTR-002 billing_artifact, excavation suppressed")

        # 3. Reset -> Scenario B -> Report flood dedup & verification-first
        assert c.post("/api/v1/scenarios/reset/replay").status_code == 200
        assert c.post("/api/v1/scenarios/b/replay").status_code == 200
        pb = {it["dma_id"]: it for it in c.get("/api/v1/priorities").json()["items"]}
        dhn = pb["DMA-DHN-003"]
        assert dhn["pattern"] == "report_driven_unverified"
        assert dhn["safe_next_step"] == "verification_first"
        assert dhn["review_required"] is True
        assert dhn["roles"]["citizen_nlp"]["features"]["raw_count"] == 10
        assert dhn["roles"]["citizen_nlp"]["features"]["unique_cluster_count"] <= 3
        print("[PASS] 3. Scenario B: DMA-DHN-003 raw 10 -> unique <=3, verification_first, review_required")

        # 4. Stack Scenario C -> B+C Combined Tie-Breaker!
        assert c.post("/api/v1/scenarios/c/replay").status_code == 200
        pbc = {it["dma_id"]: it for it in c.get("/api/v1/priorities").json()["items"]}
        assert pbc["DMA-DHN-003"]["pattern"] == "report_driven_unverified"
        assert pbc["DMA-GUL-014"]["pattern"] == "degraded_stale_pressure"
        assert pbc["DMA-GUL-014"]["confidence"] <= 0.55
        assert pbc["DMA-MDP-007"]["pattern"] == "degraded_stale_pressure"
        assert pbc["DMA-MDP-007"]["confidence"] <= 0.40
        print("[PASS] 4. Scenario B+C Combined: DHN-003 report-flood + GUL/MDP stale/offline caps")

        # 5. Reset -> Scenario D -> Multi-cause heat + leak narrative
        assert c.post("/api/v1/scenarios/reset/replay").status_code == 200
        assert c.post("/api/v1/scenarios/d/replay").status_code == 200
        pd = {it["dma_id"]: it for it in c.get("/api/v1/priorities").json()["items"]}
        assert pd["DMA-MDP-007"]["pattern"] == "combined_heat_and_leak"
        assert pd["DMA-MDP-007"]["explanation"]["multi_cause_narrative"]
        print("[PASS] 5. Scenario D: DMA-MDP-007 combined_heat_and_leak multi-cause narrative")

        # 6. Reset -> Case lifecycle on GUL-014 -> Scenario E closes case & drops rank
        assert c.post("/api/v1/scenarios/reset/replay").status_code == 200
        gul_before = next(it for it in c.get("/api/v1/priorities").json()["items"] if it["dma_id"] == "DMA-GUL-014")
        cid = c.post("/api/v1/cases", json={"dma_id": "DMA-GUL-014"}, headers={"X-Operator": "coord_rahim"}).json()["case_id"]
        assert c.post(f"/api/v1/cases/{cid}/assign", json={"crew_id": "CREW-N1"}, headers={"X-Operator": "coord_rahim"}).status_code == 200
        assert c.post(f"/api/v1/cases/{cid}/acknowledge", json={"note": "Ack"}, headers={"X-Operator": "lead_karim"}).status_code == 200
        assert c.post(f"/api/v1/cases/{cid}/investigate", json={"note": "Acoustic check"}, headers={"X-Operator": "lead_karim"}).status_code == 200
        re = c.post("/api/v1/scenarios/e/replay").json()
        assert re["work_order"]["assignee_role"] == "crew_lead_night"
        assert cid in re["closed_cases"]
        gul_after = next(it for it in c.get("/api/v1/priorities").json()["items"] if it["dma_id"] == "DMA-GUL-014")
        assert gul_after["rank"] > gul_before["rank"]
        print(f"[PASS] 6. Case lifecycle + Scenario E: {cid} closed in audit, GUL-014 rank #{gul_before['rank']} -> #{gul_after['rank']}")

        # 7. Invalid Ingest -> 6 rows quarantined
        rinv = c.post("/api/v1/scenarios/invalid/replay").json()
        assert rinv["ingest"]["rejected"] == 6
        assert c.get("/api/v1/ingest/quarantine").json()["count"] >= 6
        print("[PASS] 7. Invalid Ingest: 6 malformed rows quarantined without crash")

        # 8. Resilience: Model Down Fallback + Role Down + DB Failure Snapshot
        assert c.post("/api/v1/chaos/model-service", json={"down": True}).status_code == 200
        assert c.get("/api/v1/priorities").json()["fallback_active"] is True
        assert c.post("/api/v1/chaos/model-service", json={"down": False}).status_code == 200

        assert c.post("/api/v1/chaos/role", json={"role": "citizen_nlp", "disabled": True}).status_code == 200
        assert "citizen_nlp" in c.get("/api/v1/priorities").json()["disabled_roles"]
        assert c.post("/api/v1/chaos/role", json={"role": "citizen_nlp", "disabled": False}).status_code == 200

        assert c.post("/api/v1/chaos/db", json={"fail": True}).status_code == 200
        assert c.get("/api/v1/priorities").json()["degraded_read_only"] is True
        assert c.post("/api/v1/cases", json={"dma_id": "DMA-GUL-014"}).status_code == 503
        assert c.post("/api/v1/chaos/db", json={"fail": False}).status_code == 200
        print("[PASS] 8. Chaos resilience: Model fallback, Role-down gap, DB read-only snapshot + 503 writes")

        # 9. Observability: /health, /metrics, /loadtest/latest
        assert c.get("/api/v1/health").json()["status"] == "ok"
        assert "http_requests_total" in c.get("/api/v1/metrics").text
        lt = c.get("/api/v1/loadtest/latest").json()
        assert lt["available"] is True and len(lt["benchmarks"]) == 6
        print("[PASS] 9. Observability: /health ok, /metrics Prometheus active, load-test results live")

        # Final clean baseline reset
        assert c.post("/api/v1/scenarios/reset/replay").status_code == 200
        print("ALL 10 PRE-DEMO CHECKS PASSED!")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"VERIFICATION FAILED: {exc}", file=sys.stderr)
        sys.exit(1)
