from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient

from app.main import create_app


def test_core_read_endpoints_and_observability(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "api.db")
    with TestClient(app) as client:
        # Priorities list & detail.
        r = client.get("/api/v1/priorities")
        assert r.status_code == 200
        body = r.json()
        assert body["policy_version"]
        assert body["model_version"]
        assert len(body["items"]) == 8
        assert "X-Request-ID" in r.headers

        det = client.get("/api/v1/priorities/DMA-GUL-014")
        assert det.status_code == 200
        djson = det.json()
        assert djson["item"]["dma_id"] == "DMA-GUL-014"
        assert len(djson["series"]) >= 30
        assert len(djson["diurnal_profile"]) == 24
        assert djson["item"]["explanation"]["bangla_alert"]

        # Geo, critical sites, crews, report clusters.
        geo = client.get("/api/v1/geo/dmas").json()
        assert geo["type"] == "FeatureCollection"
        assert len(geo["features"]) == 8

        sites = client.get("/api/v1/critical-sites").json()
        assert len(sites["sites"]) == 5

        crews = client.get("/api/v1/crews").json()
        n1 = next(c for c in crews["crews"] if c["crew_id"] == "CREW-N1")
        assert n1["available_now"] is True
        assert n1["remaining_capacity"] == 2

        clusters = client.get("/api/v1/reports/clusters").json()
        assert len(clusters["reports"]) == 4

        # Health, Prometheus metrics, logs, summary.
        health = client.get("/api/v1/health").json()
        assert health["status"] == "ok"
        assert health["components"]["db"] == "ok"
        assert client.get("/health").status_code == 200

        metrics = client.get("/api/v1/metrics")
        assert metrics.status_code == 200
        assert "http_requests_total" in metrics.text
        assert "role_latency_seconds" in metrics.text
        assert client.get("/metrics").status_code == 200

        logs = client.get("/api/v1/observability/logs").json()
        assert len(logs["logs"]) >= 1

        summary = client.get("/api/v1/observability/summary").json()
        assert summary["total_requests"] >= 5


def test_ingest_json_and_file_upload_quarantine(
    tmp_path: Path, data_pack: Path
) -> None:
    app = create_app(db_path=tmp_path / "ingest_api.db")
    with TestClient(app) as client:
        # JSON ingest with 1 valid loadtest row + 1 invalid row containing a phone number.
        resp = client.post(
            "/api/v1/ingest/metrics",
            json={
                "source": "loadtest",
                "rows": [
                    {
                        "dma_id": "DMA-UTT-011",
                        "ts": "2025-12-02T00:00:00Z",
                        "metered_consumption_kl": 399.0,
                        "night_flow_kl_h": 11.2,
                        "inflow_kl": 406.0,
                        "data_quality_flags": "ok",
                    },
                    {
                        "dma_id": "DMA-XXX-999",
                        "ts": "bad-ts",
                        "metered_consumption_kl": -10,
                        "night_flow_kl_h": 5,
                        "data_quality_flags": "ok",
                        "phone": "01712345678",
                    },
                ],
            },
        )
        assert resp.status_code == 200
        rj = resp.json()
        assert rj["accepted"] == 1
        assert rj["rejected"] == 1

        # CSV file upload of invalid_ingest.csv -> 6 rejected, 0 accepted.
        inv_bytes = (data_pack / "samples" / "invalid_ingest.csv").read_bytes()
        up = client.post(
            "/api/v1/ingest/file",
            files={"file": ("invalid_ingest.csv", inv_bytes, "text/csv")},
            data={"entity": "dma_metrics", "source": "api"},
        )
        assert up.status_code == 200
        assert up.json()["accepted"] == 0
        assert up.json()["rejected"] == 6

        q = client.get("/api/v1/ingest/quarantine").json()
        assert q["count"] == 7
        # Confirm phone number was redacted in quarantine.
        assert "01712345678" not in str(q["items"])


def test_validation_and_nlp_preview_and_confidence_drivers(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "val.db")
    with TestClient(app) as client:
        # Priorities expose transparent confidence_drivers.
        pr = client.get("/api/v1/priorities").json()
        assert len(pr["items"]) == 8
        assert len(pr["items"][0]["confidence_drivers"]) >= 2

        # Validation endpoint serves offline evaluation + 5-fold CV metrics.
        val = client.get("/api/v1/validation/latest").json()
        assert val["available"] is True
        assert val["model_cv"]["impact_ranker"]["cv5_r2"] >= 0.98
        assert val["model_cv"]["intent_classifier"]["cv5_accuracy"] >= 0.85

        # Live bilingual NLP preview handles Bangla + negation + gazetteer.
        nlp = client.post(
            "/api/v1/nlp/preview",
            json={"text": "জলাবদ্ধতা না, ধানমন্ডি ২৭-এ সকাল থেকে পানি নেই"},
        )
        assert nlp.status_code == 200
        nj = nlp.json()
        assert nj["detected_language"] == "bn"
        assert "no_water" in nj["intents"]
        assert "waterlogging" not in nj["intents"]
        assert nj["negated_waterlogging"] is True
        assert nj["location"]["resolved_dma_id"] == "DMA-DHN-003"
        assert sum(nj["calibrated_probabilities"].values()) > 0.98
