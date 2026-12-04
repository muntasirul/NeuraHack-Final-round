# 5-Minute Live Judge Demo Script — Team `NewFaces in AI-era`

**Live URL:** `http://localhost:8000` (running in Docker Compose container `neurahack-water-command`, `healthy`)

---

## Pre-Flight (30 seconds before judges arrive)
1. Confirm container status: `docker compose ps` shows `neurahack-water-command (healthy)`.
2. Open `http://localhost:8000` and click **`Baseline`** in the left sidebar so the queue starts clean (`Sim Clock: 2025-12-01 18:00Z`).

---

## Minute 0:00 → 1:00 — Baseline Command Center & Explainability (20 + 25 pts)
- **Show:** The **Civic Daylight** Priority Queue (`DMA-MDP-007` #1, `DMA-GUL-014` #2) + 4 KPI cards + Field Crew Shift Availability (`CREW-N1` available with `2/2 free`; `CREW-N2` busy; day crews off shift).
- **Say:** *"Every threshold is measured relative to each DMA's own 28-day labelled baseline—never hardcoded global thresholds. Notice `auto_dispatch` is locked to `false` and only `CREW-N1` (max 2 jobs) is available tonight."*
- **Click `DMA-GUL-014`**, then click through the 3 Persistent Inspector tabs:
  1. **Evidence & বাংলা:** Point out the grounded **বাংলা সতর্কবার্তা** citing exact stored metrics (`+18.1%` uplift, `WO-8831` open `13d`, clinic `146m`), `assert_safe: PASS`, Alternatives Considered, and What Humans Still Decide.
  2. **4 Roles & Matrix:** Show all 4 quantitative roles (Temporal: CUSUM + MAD + OLS + IsolationForest; Hydraulic; Citizen NLP: TF-IDF+LogReg + Union-Find; Impact Ranker: HistGradientBoosting) + the 4×4 Agreement Matrix.
  3. **28d Trend:** Point out the shaded `synthetic_backfill` window vs starter observations, and toggle **`24h`** to show the derived diurnal curve.
- **Click `Geo DMA Map`** briefly to show the Positron Leaflet polygons (solid surveyed vs dashed synthetic), hospital/clinic/school pins, and clustered report markers. Return to `Priority Queue`.

---

## Minute 1:00 → 2:15 — Scenarios B, C & Tie-Breaker `B + C Combined` (15 + 25 pts)
- **Click `B: Flood`** in the left sidebar:
  - `DMA-DHN-003` auto-focuses!
  - Point out: `10 raw` Dhanmondi-27 reports (Bangla + English + Banglish + negation `জলাবদ্ধতা না`) collapsed to **≤3 unique clusters / 1 incident** with viral dampening.
  - Show **`Conflict`** badge (`reports_vs_scada_conflict` in the 4×4 matrix), **`verification_first`**, hydraulic confidence penalized, and **`Review Required`** — it does NOT falsely jump above real SCADA leaks.
- **Now click `C: Stale`** (or **`B + C`** directly to show the tie-breaker!):
  - Show the amber **Degraded Telemetry** banner!
  - Point out: `DMA-DHN-003` stays `live` (still showing Scenario B), while `DMA-GUL-014` (`stale`, **208 min lag**) is capped at **`≤ 55%` confidence** and `DMA-MDP-007` (`offline`, **475 min lag**) is capped at **`≤ 40%` confidence**.
  - Show inside the inspector: **last known metric readings and original `observation_ts` are preserved** alongside the separate `overlay_ts`!
- *(Optional 15-sec bonus)* Click **`A: Billing`** → `DMA-JTR-002` negative apparent loss (`-150 kL/d`) is caught as `billing_artifact` with **Excavation Suppressed** despite having a hospital + open leak WO. Click **`D: Heat`** → `DMA-MDP-007` shows the **Multi-Cause Separation** card separating daytime heat surge from persistent overnight leakage.

---

## Minute 2:15 → 3:30 — Human-Owned Case Workflow & Scenario E Recovery (20 pts)
1. Click **`Baseline`** in the sidebar.
2. With `DMA-GUL-014` selected, click **`Open Case`** (top-right of inspector) → opens `CASE-0001` auto-linked to `WO-8831` in **Cases & Audit**.
3. Show the **Shift Capacity Guard** by selecting `CREW-N2` (notice the conditional override justification box appears!) → then select **`CREW-N1`** and click **`Assign Crew`** → click **`Acknowledge`** → click **`Investigate`**. Point out the live **5-step progress bar** and **Immutable Audit Log** recording actor `coord_rahim` + simulated timestamp.
4. Click **`E: Close`** in the sidebar:
   - Watch `WO-8831` merge closure **preserving `assignee_role: crew_lead_night`**, `CASE-0001` auto-close in the audit timeline, and click **`Diff JSON`** + **`Export CSV / JSON`**.
   - Click `Priority Queue` → `DMA-GUL-014` drops from Rank **#2 → #3** (`Normal Monitoring`)!

---

## Minute 3:30 → 4:30 — Live Fault Injection & Observability (15 + 15 pts)
1. Click **`Invalid`** in the sidebar → jumps to **Observability** showing all **6 malformed rows** from `invalid_ingest.csv` rejected with exact reasons (`below_minimum`, `invalid_timestamp`, `unknown_dma:DMA-XXX-999`, `invalid_enum`, `invalid_number`, `missing_required`) and PII redacted without crashing.
2. Toggle **`Model Fallback`** ON → amber **Fallback Ranker Active** banner appears, deterministic rule ranker takes over, confidence caps ≤ 50%, `review_required = true`. Toggle OFF.
3. Click **`NLP`** under **Disable Role** → purple **Intelligence Role Gap** banner appears, remaining 3 role weights re-normalize to 100%, confidence lowers. Re-enable.
4. Toggle **`DB Snapshot Mode`** ON → rose **DB Read-Only Snapshot** banner appears, queue stays readable from cached `snapshot.json`, write buttons disable safely (HTTP `503` on writes). Toggle OFF.
5. Scroll **Observability** to show `/health` tiles, horizontal **Per-Role Latency** chart, **3,600-request Docker Load-Test table (`0.00%` error rate)**, Prometheus `/api/v1/metrics` link, and **PII-Redacted JSON Log Stream**.

---

## Minute 4:30 → 5:00 — Tough Judge Q&A Cheat Sheet
- **"Why classical ML + statistical process control instead of an LLM/deep learning?"**
  - *CPU-only constraint + tiny starter dataset (17 metric rows) + zero hallucination tolerance in utility ops. Our 5-role stack (`CUSUM` + `IsolationForest` + `TF-IDF/LogReg` + `HistGradientBoosting` + schema-grounded templates) achieves `F1=0.9535`, `NDCG@3=0.9965`, `Brier=0.0116`, `ECE=0.0445`, trains in `<1s` on CPU, and serves hundreds of RPS inside Docker.*
- **"How do we know `ground_truth_tag` didn't leak into ranking?"**
  - *Stripped immediately in `ingest/normalize.py`, no SQLite column stores it, and `tests/test_firewall.py` greps all of `backend/app/**/*.py` on every test run to guarantee zero references outside `normalize.py`.*
- **"What if a report just says `Mirpur` without a sector?"**
  - *Our resolver refuses to guess—it sets `resolved_dma_id = None`, `geo_confidence = 0.40`, and `needs_review = True`, verified by unit test.*
- **"How does your system prevent punitive automation?"**
  - *`auto_dispatch` is locked `false`, `illegal_connection_review` is only a 0.20 admin weight, and `explainer.assert_safe()` blocks words like `theft`, `illegal use`, `চুরি`, `অবৈধ`, and `shut off` at runtime and in CI tests.*
