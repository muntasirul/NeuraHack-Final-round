# Responsible Design & Operational Guardrails

Water utility decisions affect daily access to drinking water, public health at clinics and schools, road disruptions from excavation, and household trust. This platform is designed as a **transparent decision-support tool**, never an autonomous enforcement system.

---

## 1. Strict Human-in-the-Loop Boundaries

- **No Autonomous Field Dispatch (`auto_dispatch: false`):** Every ranked recommendation requires a control-room coordinator to open a case, verify shift availability, and explicitly assign a field crew.
- **No Physical Valve Control or Service Shutoffs:** The platform has no SCADA actuation interface and never recommends punitive shutoffs.
- **No Automated Billing or Account Actions:** Billing anomalies (such as Scenario A on `DMA-JTR-002` or starter `DMA-DHN-003` on 2025-11-30) trigger a `meter_billing_audit` review for an NRW analyst, never automated customer billing changes.
- **Immutable Accountability:** Every case creation, crew assignment (including capacity overrides), acknowledgement, investigation update, escalation, and closure is recorded in append-only `audit_log` with operator identity (`X-Operator`), simulated timestamp, before/after state snapshots, and JSON/CSV export.

---

## 2. Safe Wording & Non-Punitive Language (`assert_safe`)

Per Section 15 of the problem statement:
- All English decision cards, evidence bullets, caveats, and **Bangla alerts (`বাংলা সতর্কবার্তা`)** use calibrated operational language: **`suspected loss`**, **`needs verification`**, **`unusual pattern`**.
- `explainer.assert_safe()` enforces a runtime and unit-test guardrail blocking punitive or autonomous claims (`theft`, `steal`, `illegal use`, `fraud`, `চুরি`, `অবৈধ`, `shut off`, `valve close`, `auto-dispatch`, `billing change`).
- In `work_orders.csv`, the schema type `illegal_connection_review` is treated strictly as a low-weight administrative review category (`0.20`), never presented as proof or a verdict of illegal use.
- Verified automatically across all scenarios (Baseline, A, B, C, B+C, D, E, Fallback) by `tests/test_safe_wording.py`.

---

## 3. False-Positive Analysis & Mitigation

| False-Positive Risk | Operational Harm if Unchecked | Platform Mitigation |
|---|---|---|
| **Billing-Cycle Spikes (Scenario A)** | Wasting limited night acoustic/excavation crews on an administrative billing batch (e.g., `DMA-JTR-002` has a hospital + open leak WO) | Temporal role detects `billing_batch` flag AND negative apparent loss (`inflow - metered < 0` with flat inflow); Fusion Policy A suppresses excavation (`excavation_suppressed=true`), drops score by 70%, routes to `meter_billing_audit` |
| **Heat-Wave Demand Surges (Scenario D & 11-29)** | Confusing legitimate daytime hot-weather usage with underground leakage | Separates concurrent daytime `metered + inflow` rise (flat overnight DoD flow) from persistent overnight minimum flow uplift; emits explicit `multi_cause_narrative` when both co-occur |
| **Viral / Rumor Social Report Floods (Scenario B)** | Diverting emergency repair crews away from real leaks due to duplicated social posts | Deduplicates explicit `duplicate_of` + char(3–5) TF-IDF + cross-language intent clusters (10 raw → ≤3 unique / 1 incident), applies logarithmic viral dampening, flags `reports_vs_scada_conflict`, enforces `verification_first` + `review_required` |
| **Stale / Offline Pressure Sensors (Scenario C)** | Acting with false high certainty on outdated SCADA readings | Preserves last known metric values + original timestamps separately from overlay timestamps, caps confidence (`≤ 0.55` stale, `≤ 0.40` offline), displays exact lag minutes and degraded banner |
| **Ambiguous Location Mentions** | Dispatching crews to the wrong ward (e.g., bare `"Mirpur"` could mean `DMA-MDP-007` or `DMA-MDP-019`) | Flags ambiguous landmarks (`needs_review=true`, `geo_confidence=0.40`, `resolved_dma_id=None`) instead of guessing |

---

## 4. Privacy & PII Redaction

- All starter and scenario datasets use synthetic IDs and coordinates.
- `observability/redact.py` recursively masks Bangladesh phone numbers (`(?:\+?880|0)1[3-9]\d{8}` → `[PHONE]`), 9+ digit identifiers (`[NUMBER]`), email addresses (`[EMAIL]`), and sensitive keys (`name`, `reporter`, `reporter_name`, `phone`, `mobile`, `email`, `contact` → `[REDACTED]`) across:
  - Structured stdout JSON logs & the live 200-entry UI log buffer
  - Rejected rows stored in the `quarantine` table
  - Audit log notes and before/after snapshots

---

## 5. Honest Limitations

1. **Small Starter History:** Multi-week baselines are generated via a documented deterministic backfill anchored to each DMA's earliest starter reading; real utility deployment requires ingesting at least 28–90 days of verified SCADA history before relying on CUSUM/IsolationForest thresholds.
2. **No Weather/Rainfall Feed:** Daytime demand surges are inferred solely from meter/inflow co-movement rather than ambient temperature or rainfall APIs.
3. **Synthetic Ranker Calibration:** `HistGradientBoostingRegressor` in Role 4 is trained on 2,000 seeded synthetic operational scenarios and should be retrained on confirmed acoustic-survey repair logs once collected in production.
4. **Six Synthetic DMA Polygons:** Only `DMA-GUL-014` and `DMA-MDP-007` carry surveyed GeoJSON polygons in `Data_Pack/`; the other six DMAs display clearly labeled dashed centroid bounding boxes.
