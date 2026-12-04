# NeuraHack 2026 Final: Water Loss & Leak Prioritization Command Platform — Solution Plan
Team: **NewFaces in AI-era** · 7 hours · CPU-only · Target 98–100/100

## 0. Status
| Phase | Scope | Status |
|---|---|---|
| 1 | Scaffold, SQLite WAL schema, strict ingest + quarantine, PII redaction, 28-day backfill, DATA_NOTE v1, 26 tests | ✅ Done (26/26 pass) |
| 2 | 5 intelligence roles (incl. trained BN/EN/Banglish TF-IDF+LogReg intent classifier & HistGradientBoosting impact ranker) + fusion + fallback + 240-day realistic validation & role ablation | ✅ Done (52/52 pass; F1=0.9535, NDCG@3=0.9965, 8/8 tagged, 2/2 holdout) |
| 3 | FastAPI `/api/v1`, cases + immutable audit + JSON/CSV export, scenario replay (A–E, B+C, invalid), chaos toggles, `/health`, Prometheus `/metrics` | ✅ Done (52/52 pass) |
| 4 | Operator Command Center UI — **Option 1 Civic Daylight** (Light SaaS, left sidebar, KPI strip, persistent inline inspector w/ বাংলা সতর্কবার্তা, Positron Leaflet map, Recharts 35d/24h, Cases & Audit, Observability) | ✅ Done (Vite build 0 errors + live at `http://localhost:8000`) |
| 5 | Multi-stage `Dockerfile`, `docker-compose.yml`, `k8s/` manifests, 3,600-req async load test against live Docker container, full docs (`README`, `ARCHITECTURE`, `DATA_NOTE`, `RESPONSIBLE_DESIGN`, `VALIDATION_REPORT`, `LOAD_TEST_REPORT`), live E2E verification, submission ZIP | ✅ Done (Docker `healthy`, up to 790.7 RPS, 0.00% err, 10/10 E2E, `neurahack2026_newfaces_submission.zip`) |

Environment: `.venv` runs Python 3.12.13 (via `uv`); `Dockerfile` builds multi-stage `node:20-alpine` → `python:3.11-slim`. Verified live via **`docker compose up --build -d`** on Docker Desktop `29.10.1` / Compose `v5.8.1` (`neurahack-water-command` `healthy` on `http://localhost:8000`).

## 1. Rubric → where each point is earned
| Dimension (weight) | Evidence we ship |
|---|---|
| Intelligence & fusion (25) | 5 named roles in `intelligence/`, each independently callable; `fusion.py` policy layer; agreement/conflict matrix; `confidence` + `review_required` on every item; role-down ablation shows rank change |
| Operator app & cases (20) | Ranked queue with visible factor bars, map, explainability drawer (EN + Bangla), case assign → ack → investigate → escalate/close, audit timeline + export |
| Ingest & scenarios (15) | 8 baseline files + geojson; jsonschema validation; quarantine log; replay A, B, C, B+C, D, E; 28-day labelled backfill |
| Resilience & safe behaviour (15) | Per-DMA degraded mode (C), fallback ranker toggle, role-down toggle, DB-failure snapshot, invalid ingest; no auto-dispatch; safe-wording guard + test |
| Deploy, observability, load test (15) | `docker compose up --build`; `/health` per component; Prometheus `/metrics`; redacted JSON logs; load test at concurrency 10/25/50 |
| Docs & understanding (10) | README, ARCHITECTURE, DATA_NOTE, RESPONSIBLE_DESIGN, LOAD_TEST_REPORT, VALIDATION_REPORT |

## 2. Key data facts the design relies on
- Simulated clock `as_of` (in `system_state`) defaults to `2025-12-01T18:00:00Z`. **Never use the wall clock** for ages, SLA or staleness.
- GUL-014: night flow 18.2 → 21.5 (+18% vs baseline), apparent loss 35 → 72. Open WO-8831 since 11-18 (about 13 days). Clinic SITE-001 and school SITE-002. Ongoing pressure event PE-4401.
- DHN-003: billing artifact on 11-30 (metered 520.8, inflow flat, apparent loss −129.3).
- MDP-007: heat on 11-29 (metered and inflow both +38, night flow flat). Leak from 11-30 (night flow 15.2 → 22.8, apparent loss about 155).
- Scenario A is **JTR-002** (apparent loss −150) and is a trap: JTR-002 has hospital SITE-005 and an open suspected-leak WO-9155.
- Scenario B: 10 Dhanmondi-27 reports. Only 4 have `duplicate_of`. Report 0003 is the English translation of 0001. 0005, 0007 and 0009 have no hint and no coordinates. The overlay is intraday (point-in-time) and flat.
- Scenario C: GUL is stale (last live 14:32, lag 208 min at 18:00). MDP is offline (last live 10:05, lag 475 min). DHN is live. Flags only, no values.
- Scenario D: MDP-007 on 12-02 (leak persists) and 12-03 (heat on top of the leak).
- Scenario E: close WO-8831 and keep `assignee_role=crew_lead_night`. GUL normalises to 707/18.9/745.
- Crews at 12-01 evening: only CREW-N1 (acoustic, max 2 jobs) is available. CREW-N2 is busy. Day crews are off shift.

## 3. Phase 2 — Intelligence (target ~10:20 → 12:30)
All roles return a common `RoleOutput` dataclass (`intelligence/base.py`):
- `role`, `dma_id`
- `score` (0–1), `confidence` (0–1)
- `status` (`ok` / `degraded` / `down`), `latency_ms`
- `features` dict, `evidence` list of `{text, field, value}`, `flags` list

Every role takes `(conn, as_of)` and returns `dict[dma_id, RoleOutput]`. Roles **never** read `ground_truth_tag`.

Shared helper `intelligence/series.py`, `daily_series(conn, dma_id, as_of)`:
- One row per date with `ts <= as_of`.
- Source priority when a date has several rows: scenario/api > starter > synthetic_backfill.
- Exclude `source='loadtest'`.
- Point-in-time rows are never baseline points; they are used only as "current" when newest.
- Baseline = the 28 days before the current day, excluding `billing_batch` rows.

### 3.1 Role 1 — Temporal / NRW anomaly (`temporal.py`)
- `nf_uplift_pct` = (current night flow − baseline median) / baseline median.
- Robust z = (current night flow − median) / (1.4826·MAD + ε).
- `al_excess_kl` = current apparent loss − baseline median apparent loss.
- Metered and inflow ratios vs their baseline medians.
- **CUSUM** on standardised night flow (k=0.5, h=4) over the last 35 days, giving `cusum_alarm` and `onset_date`.
- **Night-flow slope**: linear regression over the last 7 days, in kL/h per day.
- **IsolationForest**: sklearn, `random_state=0`, contamination 0.05. Fitted on pooled per-DMA *relative* features `[nf_ratio, al_ratio, metered_ratio, inflow_ratio]` from baseline rows. Gives `iso_score` (0–1) for the current row.
- **Billing artifact detector**: `billing_batch` flag OR (apparent loss < 0 AND metered ratio > 1.15 AND |inflow ratio − 1| < 0.05). Result: `billing_artifact=True`, leak score × 0.2.
- **Demand surge detector**: metered ratio > 1.05 AND inflow ratio > 1.05 AND night-flow day-over-day change < 3%.
  - Output `demand_excess_kl` = metered − baseline metered.
  - If a leak is also present, set `combined_heat_and_leak`.
- Score = 0.5·clip(nf_uplift/0.30) + 0.3·clip(al_excess/max(baseline_al·2, 20)) + 0.1·iso + 0.1·cusum_alarm.
- Confidence starts at 0.85. Multiply by 0.8 if fewer than 14 baseline days, and by 0.8 if the current row is flagged `estimated`.
- All thresholds are **relative to each DMA's own baseline**.

### 3.2 Role 2 — Hydraulic & asset stress (`hydraulic.py`)
- **Pressure events** in the 72 h before `as_of`: severity weights low 0.3, medium 0.6, high 1.0, × 1.2 if ongoing (`ts_end` null).
- **Pressure-vs-demand residual**: a pressure event while inflow/metered is widening supports a leak.
- **Open work orders**:
  - `age_days` measured from `as_of`.
  - Type weight: suspected_leak 1.0, pressure_survey 0.6, meter_audit 0.3, illegal_connection_review 0.2 (a review category, never a verdict).
  - `sla_now` = `sla_hours_remaining` − (as_of − 2025-12-01T18:00Z) hours.
  - SLA pressure = clip(1 − sla_now/72).
- **Freshness**: from `sensor_status` + `dma_quality_overlay`, report `feed_state` (`live` / `stale` / `offline` / `no_sensor`), `lag_minutes`, `last_live_at`.
  - Confidence × 0.55 if stale, × 0.35 if offline, × 0.9 if no sensor.
- Score = 0.4·pressure + 0.35·WO backlog + 0.25·SLA pressure.

### 3.3 Role 3 — Citizen report NLP & dedup (`citizen_nlp.py`)
- **Language detection** ignores the source tag:
  - Bangla Unicode ratio > 0.3 → `bn`.
  - Otherwise, Banglish lexicon hits (pani, nai, nei, kom, chap, ase na, matro, e/te suffix) → `banglish`.
  - Otherwise `en`.
  - Record `tag_mismatch`.
- **Normalisation**: NFC, Bangla digits → ASCII, lowercase.
- **Intent lexicon** (BN/EN/Banglish): `no_water`, `low_pressure`, `leak_burst`, `waterlogging`, `general`.
  - Negation rule: "জলাবদ্ধতা না" means NOT waterlogging.
  - Intents act as cross-language concepts, so 0003 joins 0001.
- **Dedup clustering** (union-find):
  - Explicit `duplicate_of` links.
  - Plus pairs in the same resolved DMA within 60 min where char(3–5) TF-IDF cosine ≥ 0.6 OR intent set + landmark match.
  - Output `raw_count`, `unique_cluster_count`, `incident_count` (clusters merged within 6 h per DMA), `social_share`.
- **Viral dampening**: `effective_count` = unique + 0.5·log1p(raw − unique). Set an amplification flag if social share > 0.7.
- **Landmark → DMA resolver**, in priority order:
  1. Valid `dma_id_hint` (geo confidence 0.95).
  2. Gazetteer alias substring match on the landmark field + text, longest alias wins (0.85).
  3. Point-in-polygon on lat/lon: real polygon 0.8, synthetic polygon 0.6.
  4. Nearest centroid ≤ 1.5 km (0.5).
  5. Unresolved → `needs_review`.
  - If aliases match several DMAs, or a bare "Mirpur/মিরপুর" appears with no number, mark it ambiguous: confidence 0.4, `needs_review`, no guess.
- **Score per DMA**: time-decayed (half-life 6 h) `effective_count`/5 × mean geo confidence.

### 3.4 Role 4 — Constrained operational impact ranker (`impact_ranker.py`)
- **Features**:
  - Loss band kL/day = [min, max] of `al_excess` and `nf_excess`·20 h.
  - Nearest critical site distance (haversine from DMA centroid or report-cluster centroid), with type weight hospital 1.0 / clinic 0.9 / school 0.7, scored as exp(−d/500 m).
  - `population_est` normalised.
  - SLA pressure and WO age.
- **Model**: sklearn `HistGradientBoostingRegressor` trained by `scripts/train_ranker.py` on 2,000 seeded synthetic samples. The label is a documented utility function plus noise. Saved to `backend/app/intelligence/models/impact_ranker.joblib` together with `MODEL_VERSION`. If the file is missing at startup, train in-process (< 2 s). If prediction fails, use a deterministic weighted formula.
- **Crew constraint** (applied after fusion, see 3.6).

### 3.5 Role 5 — Grounded bilingual explainer (`explainer.py`)
- Template-based. Every number is formatted from a fused-result field, and each evidence bullet carries its `field` path. **No invented readings.**
- **Outputs**:
  - `pattern`, `headline`
  - `evidence[]` (uplift %, raw vs unique reports, WO id + age, loss band, site + distance, feed lag)
  - `impact`, `safe_next_step`, `caveats[]`, `alternatives_considered[]`, `human_decisions[]`
  - `multi_cause_narrative` (D)
  - `bangla_alert` (বাংলা সতর্কবার্তা, with Bangla numerals)
- **Safe-wording guard** `assert_safe(text)` forbids: theft, steal, illegal use, fraud, চুরি, অবৈধ, shut off, valve close, auto-dispatch, billing change. Required vocabulary: "suspected loss", "needs verification", "unusual pattern".

### 3.6 Fusion policy (`fusion.py`)
- **Base weights**: temporal 0.35, hydraulic 0.20, citizen 0.20, impact 0.25. Re-normalise over roles that are up. `priority_score` = 100·Σwᵢsᵢ / Σwᵢ, then policy multipliers.
- **Agreement matrix**: each role is "elevated" if its score ≥ 0.4. Matrix cells are `agree` / `conflict` / `neutral`.
  - `reports_vs_scada_conflict` = citizen elevated while temporal AND hydraulic are not.
- **Patterns** (first match wins; `underlying_pattern` is kept):
  1. `billing_artifact`
  2. `combined_heat_and_leak`
  3. `degraded_stale_pressure` (feed stale/offline)
  4. `night_flow_leak_with_reports`
  5. `night_flow_leak_unverified`
  6. `report_driven_unverified`
  7. `normal_monitoring`
- **Policies**:
  - **A**: billing artifact → score × 0.3. `next_step=meter_billing_audit`. `excavation_suppressed=true`. Confidence adjusted.
  - **B**: conflict → `next_step=verification_first`, hydraulic confidence × 0.6, `review_required=true`.
  - **C**: stale → confidence ≤ 0.55, offline → ≤ 0.40. `review_required`. Caveat "Pressure feed delayed N min (rank frozen HH:MM)". Last readings and their original `ts` are shown; the overlay `ts` is shown separately.
  - **B+C**: the policies stack per DMA (DHN = B, GUL/MDP = C).
  - **D**: `multi_cause_narrative` gives `demand_excess_kl` vs `al_excess_kl` / night-flow uplift.
  - **E**: a closed WO plus normalised metrics → the score drops.
- **Confidence** = mean of the confidences of roles that are up × (0.9 if agree / 0.7 if conflict) × (n_up/4)^0.5, then caps.
- **`review_required`** if: conflict, degraded, fallback, role down, confidence < 0.6, or billing artifact.
- **`auto_dispatch` is always `false`.**
- **Crew allocation**:
  - Map `next_step` → crew_type: acoustic_survey for leak steps, meter_audit for billing, pressure_survey for degraded.
  - Available = status `available` AND as_of within the shift window. Capacity = Σ `max_jobs_per_shift`.
  - The top-ranked items get `crew_recommendation`; the rest get "queued — no crew available (next shift not in data)".
- Ties broken by `dma_id`. Every ranked response carries `policy_version` and `model_version`.

### 3.7 Fallback (`fallback.py`)
- Deterministic rules on stored metrics only: 50·clip(nf_uplift/0.3) + 20·min(unique_reports, 5)/5 + 15·clip(WO age/14) + 15·critical-site flag.
- Sets `fallback_active=true`, `review_required=true`, confidence cap 0.5.
- Used when the model toggle is down or the ranker raises.

### 3.8 Offline validation (`scripts/evaluate_offline.py`)
This is the only place that reads `ground_truth_tag`, and it lives outside `backend/app`.
1. **Starter + scenario tags**: replay `as_of` to each tagged day and check the pattern mapping:
   - `physical_leak_onset` → a leak pattern
   - `billing_batch_artifact` → `billing_artifact`
   - `heat_demand_surge` → demand surge, not leak-only
2. **Holdout**: inject BRD-005 (14.2 vs 8.5) and UTT-011 (11.1). Fill missing fields by carrying metered forward and setting inflow = last + Δnf·24. BRD must be flagged and UTT must not.
3. **Synthetic stress set**: 200 seeded DMA-days (leak 5–60%, billing, heat, normal). Report Precision / Recall / F1, NDCG@3, Brier score, and a calibration table.

Outputs: `docs/VALIDATION_REPORT.md` and `docs/validation_results.json`.

### 3.9 Phase 2 tests
- **test_temporal**: GUL uplift 18% ± 2. MDP uplift > 40%. DHN at 11-30 → billing artifact. JTR after A → billing artifact.
- **test_citizen_nlp**: RPT-1003 → bn, RPT-1010 → banglish. B: raw 10, unique ≤ 3, all resolved to DHN-003. Bare "Mirpur" → `needs_review`.
- **test_fusion**: patterns and policies for A, B, C, B+C, D (as above).
- **test_fallback**, **test_role_down** (weights re-normalised, missing role listed, confidence lower).
- **test_safe_wording** across all scenario outputs.

## 4. Phase 3 — Backend (~12:30 → 13:30)
**DB additions**:
- `cases(case_id, dma_id, wo_id, status, owner_crew_id, assignee_role, created_at, updated_at, sim_ts, pattern, next_step, rank_at_open, resolution_code, notes)`
- `audit_log` gains a `sim_ts` column.
- `system_state` gains keys `state_version`, `global_ingest_status`, and the chaos flags.

**Case state machine**: `new → assigned → acknowledged → investigating → escalated | closed`; escalated → investigating | closed.
- Assign requires an available crew with spare capacity; otherwise 409 unless `override_reason` is given.
- Every transition appends to `audit_log` (actor from the `X-Operator` header, before/after JSON). The log is append-only.

**Scenario engine** (`scenarios/replay.py`, lock-protected):
- `reset`: reset_db + load_baseline + backfill.
- `a`, `b`, `c`, `bc`, `d`, `e`, `invalid`.
- Each replay sets as_of = max(as_of, newest scenario ts).
- C updates `sensor_status` + inserts `dma_quality_overlay` rows only; metric rows are untouched.
- E merges by `wo_id` (keeps the owner), audits status/closed_at/resolution/notes, closes the linked case, and inserts the normalising metric.
- Each replay bumps `state_version`.

**API** (`/api/v1`):

| Group | Endpoints |
|---|---|
| Priorities | `GET /priorities`, `GET /priorities/{dma_id}` (roles, matrix, explanation, 35-day series with `is_synthetic` + staleness marker) |
| Geo | `GET /geo/dmas` (GeoJSON with risk/staleness), `GET /critical-sites`, `GET /crews`, `GET /reports/clusters` |
| Ingest | `POST /ingest/metrics` (JSON rows), `POST /ingest/file` (CSV upload), `GET /ingest/quarantine` |
| Cases | `POST /cases`, `GET /cases`, `GET /cases/{id}`, `POST /cases/{id}/{assign\|acknowledge\|investigate\|escalate\|close}`, `GET /audit`, `GET /audit/export?format=json\|csv` |
| Scenarios | `POST /scenarios/{name}/replay`, `GET /scenarios/state` |
| Chaos | `POST /chaos/model-service`, `POST /chaos/role`, `POST /chaos/db`, `GET /chaos` |
| Ops | `GET /health` (db, each role, model, ingest, cache), `GET /metrics` (Prometheus), `GET /observability/logs` (ring buffer of 200 redacted lines), `GET /observability/summary`, `GET /loadtest/latest` |

- **Priority cache**: keyed by `state_version`. Last-good snapshot kept in memory + `data/snapshot.json`.
- **DB-fail toggle**: reads are served from the snapshot with `degraded_read_only=true`; writes return 503.
- **Metrics** (prometheus-client, custom registry): `http_requests_total`, `http_request_duration_seconds`, `ingest_rejections_total`, `degraded_dmas`, `fallback_triggers_total`, `role_latency_seconds{role}`, `role_up{role}`, `fusion_policy_events_total{policy}`, `case_transitions_total`.
- **Middleware**: request id, latency, redacted JSON access log.
- **Tests**: test_cases, test_api, test_scenarios (A–E, B+C, invalid), test_db_failure_snapshot. 100% must pass.

## 5. Phase 4 — Operator UI (~13:30 → 15:15)
Stack: Vite + React + TS + Tailwind + react-leaflet + Recharts. Built into `frontend/dist` and served by FastAPI at `/`. Polls every 5 s.
- **Persistent control bar**:
  - Scenario buttons: Reset, A, B, C, B+C, D, E, Invalid ingest.
  - Chaos buttons: model down, disable role (select), DB fail.
  - Banners: degraded / fallback / read-only.
- **View 1 — Command**:
  - Ranked queue: rank, DMA, pattern chip, score bar with stacked role contributions, confidence, review badge, crew recommendation.
  - Leaflet map: polygons coloured by score, hatched/grey when stale, synthetic geometry dashed. Critical-site pins. Clustered report markers.
  - Crew availability bar.
- **View 2 — Drawer**:
  - 4 sub-scores + weights, agreement/conflict matrix.
  - 28-day baseline vs current chart with a staleness gap marker and synthetic shading.
  - Evidence, alternatives, human decisions, caveats, EN card + বাংলা সতর্কবার্তা.
  - "Open case" button.
- **View 3 — Cases**: list, actions (assign to crew dropdown, ack, investigate, escalate, close with resolution code + notes), audit timeline, JSON/CSV export.
- **View 4**: the scenario/chaos bar plus a scenario state panel (as_of, applied scenarios, global ingest status).
- **View 5 — Observability**: health tiles, per-role latency/status, request p50/p95, quarantine log table, live redacted log tail, load-test results table/chart.
- Map tiles fall back to a blank background when offline.

## 6. Phase 5 — Deploy, load test, docs (~15:15 → 16:15)
- **Dockerfile** (multi-stage): `node:20-alpine` builds the frontend → `python:3.11-slim` runs it.
- **Entrypoint**: if the DB is missing, run `scripts/load_data.py --reset`; then start `uvicorn app.main:app --workers 1` (single worker because chaos/cache state is in-process; this is documented).
- **docker-compose.yml**: service `app`, port 8000, volume `./data`, read-only mount of `Data_Pack`, healthcheck on `/api/v1/health`. No secrets.
- **Optional**: `k8s/` deployment + service manifests, only if there is time.
- **Load test** (`scripts/load_test.py`, httpx async):
  - `GET /api/v1/priorities` and `POST /api/v1/ingest/metrics` at concurrency 10/25/50, 600 requests each.
  - Report RPS, p50/p95/p99, error rate.
  - Ingest rows use `source='loadtest'`, which intelligence excludes and Reset clears.
  - Writes `docs/load_test_results.json` + `docs/LOAD_TEST_REPORT.md`, stating whether it ran against the container or local uvicorn.
- **Docs**:
  - `README.md`: prerequisites, one-command deploy, Mermaid architecture, endpoints, scenario guide, verification checklist.
  - `docs/ARCHITECTURE.md`: ingest → 5 roles → fusion → app → monitoring, plus failure modes.
  - `docs/DATA_NOTE.md`: final version.
  - `docs/RESPONSIBLE_DESIGN.md`: human-in-the-loop boundaries, false positives (billing, heat, viral reports), no punitive automation, PII.
  - `docs/LOAD_TEST_REPORT.md`, `docs/VALIDATION_REPORT.md`.

## 7. Final hour — rehearsal (~16:15 → 17:00)
Pre-demo checklist (section 14 of the problem statement), each item ticked live:
1. Reset → queue shows GUL / MDP at the top, with CREW-N1 recommended for the top 2.
2. **B**: DHN-003 shows `report_driven_unverified`, raw 10 → unique ≤ 3, verification first, review required.
3. **C**: GUL/MDP degraded, confidence ≤ 0.55/0.40, lag 208/475 min, last readings and original timestamps kept.
4. **B+C** together.
5. Case lifecycle on GUL-014 (assign CREW-N1 → ack → investigate), then **E** closes it in the audit log and the rank drops.
6. Invalid ingest → 6 rows quarantined.
7. Model down → fallback banner. Disable NLP → gap surfaced.
8. Observability tab + load-test report.

Then a clean `git` commit and a ZIP excluding `.venv`, `node_modules`, `data/*.db`.

## 8. Risks & mitigations
| Risk | Mitigation |
|---|---|
| Docker not installed locally | Install Docker Desktop early. The load test can run against local uvicorn as a fallback, labelled honestly |
| Wall-clock misuse | Simulated `as_of` everywhere; tests assert ages (WO-8831 ≈ 13 d) |
| Ground-truth leakage | Stripped at ingest; grep test; only `scripts/evaluate_offline.py` reads it |
| Over-certainty on stale/viral data | Confidence caps + `review_required` + tests for B and C |
| Unsafe wording | `assert_safe` guard + test over all scenario outputs |
| Time overrun on UI | Build queue + drawer + cases first, then map, then observability polish |
