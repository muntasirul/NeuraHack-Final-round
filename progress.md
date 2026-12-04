# Project Progress Report — Dhaka NRW Water Loss & Leak Prioritization Platform

- **Competition:** NSUCEC NeuraHack 2026 — Final Round
- **Team:** NewFaces in AI-era
- **Overall Status:** ✅ Complete, Verified Live in Docker (`http://localhost:8000`), and Packaged for Submission
- **Latest Commit:** `3c6bddd` (`master`)
- **Submission Archive:** `neurahack2026_newfaces_submission.zip` (1.1 MB)

---

## 1. Phase-by-Phase Completion Status

| Phase | Scope | Status | Key Verification |
|---|---|---|---|
| **Phase 1** | Project scaffold, SQLite 3 WAL schema (15 tables), JSON Schema strict ingest + PII-redacted quarantine, ground-truth firewall, 28-day deterministic backfill (`224` tagged synthetic rows + `17` starter rows), `DATA_NOTE.md` | ✅ Done | 26/26 ingest, firewall & backfill tests pass; `invalid_ingest.csv` rejects 6/6 malformed rows |
| **Phase 2** | 5 Intelligence Roles (Temporal/NRW, Hydraulic/Asset, Bilingual Citizen NLP + Geo, Monotonic HGB Impact Ranker, Grounded English/বাংলা Explainer), Fusion Policy + 4×4 Agreement Matrix, Deterministic Fallback, Offline Validation | ✅ Done | 8/8 starter+scenario, 2/2 holdout, 240-day hard stress benchmark + 5-fold CV verified |
| **Phase 3** | FastAPI REST API, Human-Owned Cases & Immutable Audit Log (with shift-capacity 409 guard & override), Scenario Replay (`A, B, C, B+C, D, E, invalid, reset`), Fault Injection toggles, `/health`, Prometheus `/metrics`, atomic `snapshot.json` read-only fallback | ✅ Done | 54/54 pytest pass; 0% 5xx under fault injection |
| **Phase 4** | Operator Command Center UI redesigned to **Civic Daylight** light SaaS theme (React + Vite + Tailwind + Leaflet + Recharts): Priority Queue, persistent Inline Inspector, Geo DMA Map, Cases & Audit, Observability | ✅ Done | 0 TypeScript errors; verified visually via live headless browser screenshots |
| **Phase 5** | Multi-stage Docker Compose (`node:20-alpine` → `python:3.11-slim`), Kubernetes manifests (`k8s/`), live container 3,600-request load test, full documentation suite (`docs/`), clean ZIP packaging | ✅ Done | Live container healthy on `:8000`; 659–899 RPS, 0.00% errors; 10/10 E2E checks pass |
| **Post-Phase Upgrades** | ML/Platt calibration & 5-fold CV metrics, Observability Validation Card + Live Bilingual NLP Tester, CartoDB → MapTiler + verified zero-key OSM/Esri basemap switcher, real-time ticking Dhaka BST clock, **Citizen Water Complaint Portal (User Panel)** + Controller/User two-way panel switcher across all 4 Active Operators | ✅ Done | 12/12 deep interactive browser QA sections pass with 0 JS/console/HTTP errors |

---

## 2. Machine Learning, Calibration & Performance Metrics

### Offline Validation & Cross-Validation (`docs/VALIDATION_REPORT.md`)
| Suite | Metric | Result |
|---|---|---:|
| **Competition `Data_Pack` (Starter + Scenarios A & D)** | Labelled rows passed | **8/8 (100%)** |
| **Competition Holdout (`holdout_injection.csv`)** | Holdout detection | **2/2 (100%)** |
| **240-Day Hard Stress Benchmark** *(6–12% partial-day leaks + overlapping meter-timing drift)* | Physical Leak Precision | **0.9775** (TP=87, FP=2) |
| | Physical Leak Recall | **0.9667** (FN=3, TN=148) |
| | Physical Leak F1 | **0.9721** |
| | PR-AUC | **0.9982** |
| | Ranking Quality (`NDCG@3`, Full 4-Role Fusion) | **0.9895** |
| | Probability Calibration (`Brier` / `ECE`) | **0.0162 / 0.0361** *(all 5 bins populated)* |
| | Billing Artifact Accuracy / Heat Surge Specificity | **1.0000 / 1.0000** |
| **Role 4 Impact Ranker** (`HistGradientBoostingRegressor`, monotonic `[+1,+1,+1,+1,+1]`) | 5-Fold CV `R²` / Spearman / MAE | **0.9950 / 0.9976 / 0.0115** |
| **Role 3 Citizen NLP** (`FeatureUnion(char_wb+word)` + 5-fold `CalibratedClassifierCV(LR)`) | 5-Fold CV Accuracy / Macro-F1 | **90.12% / 89.32%** (n=172 BN/EN/Banglish) |

### Live Docker Load Test (`docs/LOAD_TEST_REPORT.md` — 3,600 requests, 0.00% errors)
| Endpoint | Concurrency | Throughput | P50 Latency | P95 Latency | Error Rate |
|---|---:|---:|---:|---:|---:|
| `GET /api/v1/priorities` | 10 | **659.9 RPS** | 9.65 ms | 27.44 ms | 0.00% |
| `GET /api/v1/priorities` | 25 | **418.2 RPS** | — | — | 0.00% |
| `GET /api/v1/priorities` | 50 | **300.1 RPS** | — | 467.1 ms | 0.00% |
| `POST /api/v1/ingest/metrics` | 10 | **899.1 RPS** | 10.91 ms | 12.54 ms | 0.00% |
| `POST /api/v1/ingest/metrics` | 25 | **844.3 RPS** | — | — | 0.00% |
| `POST /api/v1/ingest/metrics` | 50 | **220.8 RPS** | — | 655.8 ms | 0.00% |

---

## 3. Dual-Panel Workspace & Active Operator Actors

Both the **Controller Command Center** and the **Citizen Water Complaint Portal** operate against the same live SQLite WAL database (`data/neurahack.db`):

- **Active Operator (Audit Actor) Selector** (synced two-way with the Controller / User Panel switch):
  - `coord_rahim (Control)` → Controller Panel
  - `lead_karim (Night Lead)` → Controller Panel
  - `nrw_analyst_Rudro` → Controller Panel
  - `User_Muntasirul(User)` → Citizen User Panel
- **End-to-End Citizen → Controller Loop:**
  1. Citizen (`User_Muntasirul`) submits a Bangla, Banglish, or English water complaint via `POST /api/v1/reports` (with optional live `AI Pre-Check`, quick templates, channel selection, and automatic PII redaction).
  2. Complaint persists to `citizen_reports` + `audit_log`, triggers Role 3 NLP & geo resolution, and updates the Controller's Priority Queue, Geo Map, and Audit Log immediately.
  3. Controller (`coord_rahim`, `lead_karim`, or `nrw_analyst_Rudro`) opens, assigns (`CREW-N1`), investigates, and closes the case; the Citizen Portal reflects the live `CASE-XXXX` status and assigned crew in real time.

---

## 4. Competition Requirements Compliance

- **Data Integrity & Firewall:** `Data_Pack/` kept strictly read-only; `ground_truth_tag` and `notes_for_team_validation` stripped at ingest (`backend/app/ingest/normalize.py`) and enforced by `tests/test_firewall.py`.
- **Explainability & Bangla Safety (§8):** `PRIORITY CASE` cards with grounded DB evidence, NRW loss band, nearest critical site, 4×4 Agreement/Conflict Matrix, Alternatives Considered, What Humans Still Decide, transparent Confidence Drivers, and natural **বাংলা সতর্কবার্তা** guarded by `assert_safe()` (`tests/test_safe_wording.py`).
- **Scenarios (§9):** Full replay support for **A** (billing artifact), **B** (viral report flood + dedup), **C** (stale/offline pressure feed preserving original readings & timestamps), **B+C** (combined tie-breaker), **D** (combined heat + leak multi-cause narrative), **E** (work order merge preserving owner + case closure + rank drop), and **Invalid** ingest quarantine.
- **Resilience (§10 — All 5/5 Implemented):** Model service fallback (`≤50%` cap + `review_required`), invalid ingest quarantine, low-confidence human review (`auto_dispatch: false` everywhere), DB read-only snapshot fallback (`503` on writes), and single-role-down live weight re-normalization.

---

## 5. Key Issues Caught & Resolved During QA

1. **CartoDB Basemap API Key Watermark:** `basemaps.cartocdn.com` began returning `"API KEY REQUIRED"` tiles. Replaced with verified zero-key **OpenStreetMap Dhaka Streets** (with Bangla neighborhood labels), **Esri Light Gray**, and **Esri Satellite** basemaps, plus runtime `MAPTILER_API_KEY` support (`streets-v2`, `dataviz-light`, `hybrid`).
2. **DB Snapshot Mode Crash on Priority Queue:** Deep browser QA uncovered a `TypeError` in `CommandView.tsx` (`c.status.replace("_", " ")`) when toggling `DB Snapshot Mode` ON because degraded snapshot crews lacked `status`/`available_now`. Fixed across `routes.py`, `App.tsx`, `CommandView.tsx`, and `CasesView.tsx`, then re-verified with 0 errors.
3. **Scenario E Pre-Repair Event Superseding:** Updated `hydraulic.py` and `citizen_nlp.py` so pre-repair events/reports before a `leak_repaired` closure are superseded, cleanly dropping `DMA-GUL-014` rank upon repair.
4. **Friday Seasonality in Heat Surge Detection:** Adjusted `temporal.py` day-over-day joint surge check so Friday demand scaling (`0.94`) does not mask `heat_demand_surge` on `DMA-MDP-007`.
5. **Overly Clean Synthetic Stress Benchmark:** Hardened `scripts/evaluate_offline.py` with realistic partial-day 6–12% leaks and overlapping meter-timing drift so offline metrics (`F1 0.9721`, `PR-AUC 0.9982`, `FP=2, FN=3`) honestly reflect the precision/recall boundary.

---

## 6. Final Verification & Deliverables

- **Automated Backend Suite:** `.venv/bin/python -m pytest -q` → **54/54 passed**
- **Frontend Production Build:** `cd frontend && npm run build` → **0 TypeScript errors**
- **Live Docker E2E:** `.venv/bin/python scripts/verify_e2e.py --base-url http://127.0.0.1:8000` → **10/10 passed**
- **Deep Interactive Browser QA (Headless Brave):** **12/12 sections passed**, **0 JS page errors, 0 console errors, 0 unexpected HTTP errors**
- **Documentation Suite:**
  - `README.md`, `plan.md`, `progress.md`
  - `docs/ARCHITECTURE.md`, `docs/DATA_NOTE.md`, `docs/RESPONSIBLE_DESIGN.md`
  - `docs/VALIDATION_REPORT.md`, `docs/LOAD_TEST_REPORT.md`, `docs/DEMO_SCRIPT.md`
- **Deployment & Packaging:**
  - `Dockerfile`, `docker-compose.yml`, `scripts/entrypoint.sh`, `k8s/deployment.yaml`, `k8s/service.yaml`
  - Clean archive: `neurahack2026_newfaces_submission.zip`
