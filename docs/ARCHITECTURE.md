# System Architecture & Failure Modes

## 1. End-to-End Pipeline (`ingest → 5 roles → fusion → app → monitoring`)

```mermaid
flowchart LR
  subgraph INGEST["1. Data Ingest & Quarantine (ingest/ + history/)"]
    DP["Data_Pack CSV/JSON/GeoJSON"] --> VAL["Schema & Referential Validator<br/>(JSON Schema 2020-12 + Strict UTC + Quirks)"]
    VAL -->|Valid| DB[("SQLite WAL State<br/>(+ 28d Labelled Backfill)")]
    VAL -->|Invalid| Q["Quarantine Log<br/>(PII-Redacted)"]
    VAL -.->|Firewall strips| GT["ground_truth_tag<br/>(Offline Eval Only)"]
  end

  subgraph ROLES["2. Five Distinct Intelligence Roles (intelligence/)"]
    DB --> R1["Role 1: Temporal / NRW<br/>(28d Baseline + CUSUM + OLS + IsoForest + Billing/Heat)"]
    DB --> R2["Role 2: Hydraulic & Asset<br/>(Pressure Events + WO Backlog + SLA + Freshness)"]
    DB --> R3["Role 3: Citizen NLP & Dedup<br/>(BN/EN/Banglish + TF-IDF + Union-Find + Gazetteer/PIP)"]
    R1 & R2 & R3 --> R4["Role 4: Constrained Impact Ranker<br/>(HistGradientBoosting + Sites + Loss Band + SLA)"]
  end

  subgraph FUSION["3. Dedicated Fusion & Safety Policy (fusion.py + fallback.py)"]
    R1 & R2 & R3 & R4 --> FP["Fusion Policy Layer<br/>(Agreement/Conflict Matrix + Scenarios A–E + Caps + Crews)"]
    FP --> R5["Role 5: Grounded Bilingual Explainer<br/>(EN Decision Card + বাংলা সতর্কবার্তা + assert_safe)"]
    DB -.->|Model Service Down| FB["Deterministic Fallback Ranker<br/>(Conf <= 0.50 + review_required)"]
    FB --> R5
  end

  subgraph APP["4. Operator Command App (FastAPI + React/Leaflet/Recharts)"]
    R5 --> CACHE["state_version Cache +<br/>Atomic snapshot.json"]
    CACHE --> API["FastAPI /api/v1<br/>(Queue, GeoJSON, Cases, Audit, Scenarios, Chaos)"]
    API --> UI["Operator Command Center UI<br/>(Queue + Map + Drawer + Cases + Obs)"]
  end

  subgraph OBS["5. Observability & Resilience (observability/)"]
    API --> HEALTH["/api/v1/health (Component Status)"]
    API --> PROM["/api/v1/metrics (Prometheus Text)"]
    API --> LOGS["Redacted JSON Logs (200-entry Ring)"]
    Q --> OBS
  end
```

---

## 2. Core Design Principles

1. **Simulated `as_of` Clock:** All work-order ages, SLA remaining hours, report time-decay, shift windows, and pressure lag minutes are calculated strictly against `system_state.as_of` (default `2025-12-01T18:00:00Z`), never wall-clock time.
2. **Per-DMA Relative Normalization:** Every temporal threshold (`nf_uplift_pct`, MAD z-score, CUSUM, pooled relative `IsolationForest`) is anchored to each DMA's own 28-day baseline—no hardcoded global night-flow thresholds exist.
3. **Ground-Truth Firewall:** `ground_truth_tag` and `notes_for_team_validation` are stripped at ingest (`ingest/normalize.py`) and never stored in SQLite or imported by `backend/app/intelligence/`. Verified automatically by `tests/test_firewall.py`.
4. **Constrained Human-in-the-Loop Decisions:** `auto_dispatch` is hard-locked to `false`. Live crew capacity (`crews.csv`) limits recommendations (e.g. `CREW-N1` max 2 jobs on Dec 1 evening) and enforces HTTP `409` on over-assignment unless an operator records an explicit `override_reason` in `audit_log`.
5. **Single-Worker Consistency:** Uvicorn runs with `--workers 1` so in-process chaos toggles, the `state_version` priority cache, and the Prometheus custom registry remain strictly consistent across requests.

---

## 3. Failure Modes & Resilience Guarantees

| Failure Condition | Detection / Trigger | Degraded Behavior | Recovery Path |
|---|---|---|---|
| **Stale / Offline Pressure Feed (Scenario C)** | `sensor_status.feed_status` in `{stale, offline}` or `dma_quality_overlay` has `stale` | Retains last known metrics & original `observation_ts` separately from `overlay_ts`; caps confidence (`≤ 0.55` stale, `≤ 0.40` offline); sets `degraded_mode=true`, `review_required=true`, and explicit lag caveat (`208 min` / `475 min`) | Live sensor telemetry or `Reset Baseline` restores `live` status |
| **Model Service Unavailable** | `POST /api/v1/chaos/model-service {"down": true}` or ranker runtime exception | Activates deterministic `fallback.py` rule ranker; sets `fallback_active=true`, `review_required=true`, confidence cap `≤ 0.50`; surfaces amber UI banner and increments `fallback_triggers_total` | Toggle `down: false` restores learned `HistGradientBoostingRegressor` |
| **Single Intelligence Role Down** | `POST /api/v1/chaos/role {"role": "...", "disabled": true}` | Marks role `status="down"`, re-normalizes remaining active weights to 100%, penalizes aggregate confidence by `(n_up/4)^0.5`, sets `review_required=true`, surfaces exact missing-role caveat in UI & `/health` | Re-enable role restores full 4-role fusion |
| **Invalid / Malformed Ingest** | `invalid_ingest.csv` or malformed API JSON/CSV | Rejects invalid rows without crashing; logs exact per-row reasons (`below_minimum`, `invalid_timestamp`, `unknown_dma`, `invalid_enum`, `invalid_number`, `missing_required`) into `quarantine` with PII redacted; increments `ingest_rejections_total` | Operator inspects quarantine log in Observability view |
| **Database Outage / Lock Failure** | `POST /api/v1/chaos/db {"fail": true}` | Read endpoints (`GET /priorities`, `GET /priorities/{dma_id}`) serve last-good cached `data/snapshot.json` with `degraded_read_only=true`; all write endpoints return HTTP `503` cleanly without corrupting state | Toggle `fail: false` (or `Reset`) restores read-write SQLite WAL |
| **Viral Duplicate Citizen Report Flood (Scenario B)** | High social volume with flat SCADA | Union-Find + char(3–5) TF-IDF + cross-language intent dedup collapses 10 raw posts into ≤3 clusters / 1 incident; viral dampening lowers effective count; detects `reports_vs_scada_conflict`, forces `verification_first`, lowers hydraulic confidence by 40%, sets `review_required=true` | Field verification resolves or dismisses alert in case audit |
