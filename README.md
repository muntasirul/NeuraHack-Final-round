# Water Loss & Leak Prioritization Command Platform

**NSUCEC NeuraHack 2026 Final Round** · Team: **NewFaces in AI-era** · **CPU-Only** · **1-Command Deploy**

An intelligent, resilient decision-support command platform for city water utilities (e.g., Dhaka WASA) that ingests noisy utility telemetry and multilingual citizen reports, runs **5 distinct CPU-fast intelligence roles** behind a **dedicated conflict-aware fusion policy engine**, constrains recommendations by live field crew shift capacity, supports **human-owned case lifecycles with immutable audit trails**, and degrades honestly when feeds or models fail.

---

## Architecture Overview

```mermaid
flowchart LR
  DataPack["Data_Pack (8 CSVs + GeoJSON + Scenarios A–E)"] --> Ingest["Ingest & Quarantine<br/>(JSON Schema + Quirks + 28d Backfill)"]
  Ingest --> DB[("SQLite WAL")]
  DB --> R1["Role 1: Temporal / NRW<br/>(CUSUM + OLS + IsoForest)"]
  DB --> R2["Role 2: Hydraulic & Asset<br/>(Pressure + WO + SLA + Lag)"]
  DB --> R3["Role 3: Citizen NLP & Dedup<br/>(BN/EN/Banglish + Gazetteer)"]
  R1 & R2 & R3 --> R4["Role 4: Impact Ranker<br/>(HistGradientBoosting)"]
  R1 & R2 & R3 & R4 --> Fusion["Fusion & Conflict Policy<br/>(Scenarios A–E + Confidence Caps + Crews)"]
  DB -.->|Model Down| Fallback["Deterministic Fallback Ranker"]
  Fusion & Fallback --> R5["Role 5: Grounded Bilingual Explainer<br/>(EN Card + বাংলা সতর্কবার্তা + assert_safe)"]
  R5 --> API["FastAPI /api/v1 + Cache/Snapshot"]
  API --> UI["Operator Command Center UI<br/>(Queue + Leaflet Map + Drawer + Cases + Obs)"]
  API --> Obs["/health · /metrics (Prometheus) · Redacted JSON Logs"]
```

Detailed design and failure-mode analysis: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

---

## Quick Start (1-Command Deploy)

### Option A: Docker Compose (Recommended Clean-Machine Launch)
**Prerequisites:** Docker Engine + Docker Compose v2 (`docker compose`).

```bash
docker compose up --build
```

- Automatically builds the React/Vite/Tailwind/Leaflet frontend, loads all 8 baseline `Data_Pack/` files + 28-day labelled history backfill into persistent `./data/neurahack.db`, ensures the `HistGradientBoostingRegressor` ranker artifact is ready, and starts FastAPI on **`http://localhost:8000`**.
- **Confirm Health:**
  ```bash
  curl -s http://localhost:8000/api/v1/health | python3 -m json.tool
  ```
- **Prometheus Metrics:** `http://localhost:8000/api/v1/metrics`
- **Interactive API Docs:** `http://localhost:8000/docs`

### Option B: Local Launch (No Docker Required)
**Prerequisites:** Python 3.11+ (3.12 tested), Node.js 18+.

```bash
# 1. Python environment & dependencies
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. Load Data_Pack baseline + 28-day synthetic backfill
python scripts/load_data.py --reset

# 3. Train CPU-fast impact ranker artifact (optional; auto-trains if missing)
python scripts/train_ranker.py

# 4. Build Operator Command Center UI
cd frontend && npm ci && npm run build && cd ..

# 5. Start single-worker API + UI server
PYTHONPATH=backend uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```

Open **`http://localhost:8000`** in your browser.

### Optional Kubernetes Manifests
Ready-to-apply manifests for `kind` / `minikube` / `k3s` live in `k8s/deployment.yaml` and `k8s/service.yaml`:
```bash
docker build -t neurahack-water-command:latest .
kubectl apply -f k8s/
```

---

## Key Capabilities & 5 Operator UI Views

1. **View 1 — Command Queue & Interactive DMA Geo Map:** Ranked DMA priority queue with stacked 4-role factor bars, confidence & `review_required` badges, live shift crew availability (`CREW-N1` max 2 jobs on Dec 1 evening), Leaflet DMA polygons (risk/staleness coloring + dashed synthetic geometry), critical site pins (hospitals/clinics/schools), and clustered citizen report markers.
2. **View 2 — Deep Inspection & Explainability Drawer:** All 4 quantitative role sub-scores & active weights, 4×4 Signal Agreement vs Conflict matrix, 35-day Recharts trend chart (shaded 28-day synthetic backfill + baseline median + staleness gap marker + 24h diurnal curve), Alternatives Considered, What Humans Still Decide, Grounded English Decision Card, and **Bangla Alert (`বাংলা সতর্কবার্তা`)** bound strictly to stored metrics.
3. **View 3 — Human-in-the-Loop Case Workflow & Immutable Audit Log:** Open case → Assign crew (shift/capacity validated with HTTP `409` guard + optional override reason) → Acknowledge → Investigate → Escalate / Close with resolution code & notes → Append-only audit timeline with **JSON & CSV export**.
4. **View 4 — Live Scenario Replay & Chaos / Fault-Injection Bar:** 1-click replay for `Reset Baseline`, `Scenario A`, `Scenario B`, `Scenario C`, **`Scenario B + C Combined (Tie-Breaker)`**, `Scenario D`, `Scenario E`, and `Invalid Ingest`, plus live toggles for `Kill Model → Fallback`, `Disable Individual Role`, and `Simulate DB Failure → Read-Only Snapshot`.
5. **View 5 — Live Observability & Load-Test Dashboard:** Component-level `/health` status tiles, live P50/P95 request metrics, per-role latency chart, CSV upload + Quarantine Log, live PII-redacted JSON log tail, and benchmarked Load-Test results.

---

## Scenario Replay Guide (API & UI)

| Scenario | Trigger (`POST /api/v1/scenarios/{name}/replay`) | Verified Platform Behavior |
|---|---|---|
| **Baseline Reset** | `reset` | Loads 8 DMAs, 17 starter + 224 synthetic metrics (`source='synthetic_backfill'`); `DMA-MDP-007` & `DMA-GUL-014` rank #1–#2 with `CREW-N1` recommended |
| **A: Billing Spike** | `a` | `DMA-JTR-002` negative apparent loss (`-150 kL/d`) + `billing_batch` → `billing_artifact`, `excavation_suppressed=true`, routed to `meter_billing_audit` |
| **B: Report Flood** | `b` | 10 Dhanmondi-27 reports deduplicated to ≤3 clusters / 1 incident; `reports_vs_scada_conflict` → `verification_first`, hydraulic confidence penalized, `review_required=true` |
| **C: Stale Pressure** | `c` | `DMA-GUL-014` (`stale`, 208m lag, conf ≤0.55), `DMA-MDP-007` (`offline`, 475m lag, conf ≤0.40), `DMA-DHN-003` (`live`); last known metrics & original timestamps preserved |
| **B + C Combined** | `bc` | Stacks cleanly on same baseline: `DMA-DHN-003` shows Scenario B (`verification_first`) while `DMA-GUL-014` & `DMA-MDP-007` show Scenario C staleness caps |
| **D: Heat + Leak** | `d` | `DMA-MDP-007` classified `combined_heat_and_leak` with explicit `multi_cause_narrative` separating daytime demand surge from persistent night-flow leak |
| **E: Closure & Norm** | `e` | Merges `WO-8831` closure preserving `assignee_role='crew_lead_night'`, closes linked operator case in audit log, ingests normalized metrics → `DMA-GUL-014` rank drops cleanly |
| **Invalid Ingest** | `invalid` | Rejects all 6 malformed rows from `invalid_ingest.csv` into PII-redacted `quarantine` without crashing |

---

## Core API Reference (`/api/v1`)

| Group | Endpoints |
|---|---|
| **Priorities** | `GET /api/v1/priorities`, `GET /api/v1/priorities/{dma_id}` |
| **Geo & Assets** | `GET /api/v1/geo/dmas`, `GET /api/v1/critical-sites`, `GET /api/v1/crews`, `GET /api/v1/reports/clusters` |
| **Ingest** | `POST /api/v1/ingest/metrics`, `POST /api/v1/ingest/file`, `GET /api/v1/ingest/quarantine` |
| **Cases & Audit** | `POST /api/v1/cases`, `GET /api/v1/cases`, `GET /api/v1/cases/{id}`, `POST /api/v1/cases/{id}/{assign\|acknowledge\|investigate\|escalate\|close}`, `GET /api/v1/audit`, `GET /api/v1/audit/export?format=json\|csv` |
| **Scenarios** | `POST /api/v1/scenarios/{name}/replay`, `GET /api/v1/scenarios/state` |
| **Chaos** | `GET /api/v1/chaos`, `POST /api/v1/chaos/model-service`, `POST /api/v1/chaos/role`, `POST /api/v1/chaos/db` |
| **Observability** | `GET /api/v1/health`, `GET /api/v1/metrics`, `GET /api/v1/observability/logs`, `GET /api/v1/observability/summary`, `GET /api/v1/loadtest/latest` |

---

## Testing, Validation & Documentation Index

```bash
# Run full automated test suite (51 tests: ingest, quirks, firewall, 5 roles, fusion, API, cases, chaos)
.venv/bin/python -m pytest -q

# Run firewalled offline validation (starter + scenarios + holdout_injection.csv + 200 synthetic DMA-days)
.venv/bin/python scripts/evaluate_offline.py

# Run live async load test (concurrency 10, 25, 50 x 600 requests)
.venv/bin/python scripts/load_test.py --base-url http://127.0.0.1:8000 --requests 600

# Run 10-point live Pre-Demo Checklist verification
.venv/bin/python scripts/verify_e2e.py --base-url http://127.0.0.1:8000
```

### Deliverable Documents
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — End-to-end architecture diagram, contracts, and failure modes
- [`docs/DATA_NOTE.md`](docs/DATA_NOTE.md) — 28-day backfill methodology, quirk fixes, assumptions, and limitations
- [`docs/RESPONSIBLE_DESIGN.md`](docs/RESPONSIBLE_DESIGN.md) — Human-in-the-loop boundaries, false-positive analysis, safe wording, PII redaction
- [`docs/VALIDATION_REPORT.md`](docs/VALIDATION_REPORT.md) — Offline validation (`8/8` tagged rows, `2/2` holdout, `200`-case stress Precision/Recall/F1/NDCG@3/Brier)
- [`docs/LOAD_TEST_REPORT.md`](docs/LOAD_TEST_REPORT.md) — Live concurrency `10/25/50` RPS, P50/P95/P99 latency, and error rates

---

## Pre-Demo Verification Checklist (Section 14)

- [x] ≥2 ingest source types operational (8 baseline CSVs + GeoJSON + JSON scenario overlays)
- [x] ≥3 intelligence roles named and demonstrated (**5 roles**: Temporal, Hydraulic, Citizen NLP, Impact Ranker, Grounded Bilingual Explainer)
- [x] Fusion policy shown on conflicting and multi-role signals (`Agreement/Conflict Matrix`, Policies A–E)
- [x] Ranked queue with visible stacked role factors & live shift crew limits (`CREW-N1`)
- [x] ≥2 risk pattern types with grounded evidence (**7 distinct patterns**)
- [x] Human-owned case workflow (`new → assigned → acknowledged → investigating → escalated | closed`) with immutable audit export
- [x] Stale/offline data handled safely with confidence caps & preserved timestamps (**Scenario C**)
- [x] Report flood deduplicated without over-certainty (**Scenario B**) + **Scenario B + C Combined**
- [x] Reproducible 1-command deploy (`docker compose up --build` + local launch + `k8s/` manifests)
- [x] Architecture diagram, offline validation report, and live load-test results
- [x] Operator-facing Command Center application (React + Leaflet + Recharts + Bangla alerts)
- [x] Safe non-punitive wording enforced by runtime guard (`assert_safe`) and automated test
- [x] Resilience chaos controls (`Model Down → Fallback`, `Role Down`, `DB Failure → Snapshot`, `Invalid Ingest`) live in UI & API
