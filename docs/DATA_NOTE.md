# Data Methodology & Quirk Handling Note

## 1. Sources

All baseline entities and scenario bundles are loaded from `Data_Pack/`:

- `samples/dma_master.csv` (8 synthetic DMAs)
- `samples/dma_metrics.csv` (17 starter daily DMA readings: 4 days for `DMA-GUL-014`, `DMA-DHN-003`, `DMA-MDP-007`; 1 day for the remaining 5 DMAs)
- `samples/citizen_reports.csv` (5 baseline reports across Bangla, English, and Banglish)
- `samples/work_orders.csv` (4 baseline work orders)
- `samples/pressure_events.csv` (3 pressure events across 3 sensors)
- `samples/critical_sites.csv` (5 clinics, schools, and hospitals)
- `samples/crews.csv` (5 field crews with shift windows and availability)
- `samples/landmark_gazetteer.csv` (8 landmark entries with pipe-separated Bangla/English/Banglish aliases)
- `samples/dma_boundaries.geojson` (2 real GeoJSON polygons: `DMA-GUL-014`, `DMA-MDP-007`)
- `samples/invalid_ingest.csv` (6 deliberately malformed rows for rejection/quarantine verification)
- `samples/holdout_injection.csv` (2 partial records for offline validation only)
- `scenarios/scenario_{a,b,c,d,e}_*` (replay bundles)
- `schemas/*.schema.json` (10 JSON Schema Draft 2020-12 definitions)

---

## 2. Known Data Quirks & Handling

| Quirk | Handling in Ingest | Verification Test |
|---|---|---|
| `data_quality_flags` is a pipe-delimited string in CSV (`ok`, `stale\|estimated`) but an array in JSON schemas & Scenario C | `parse_flags()` accepts both `str` (split on `\|`) and `list`, lowercases and deduplicates while preserving order, rejects empty | `tests/test_normalize.py`, `tests/test_scenario_files.py` |
| Literal `"null"` string in `work_orders.csv` (`assignee_role`) and empty CSV cells (`ts_end`, `parent_dma_id`, `lat`, `lon`, `duplicate_of`) | `coerce_null()` converts empty strings and case-insensitive `"null"` / `"none"` to `None` before schema validation | `tests/test_normalize.py`, `tests/test_baseline_load.py` |
| `inflow_kl` is optional in `dma_metrics.schema.json` (non-nullable number) while CSV may omit optional fields | Optional fields omitted (`None`) are kept as `None` in clean records and excluded from non-nullable type checks unless required | `tests/test_scenario_files.py` |
| `invalid_ingest.csv` contains negative values, non-timestamps, unknown DMA (`DMA-XXX-999` passing regex), invalid enum flags, non-numeric strings, and empty `dma_id` | Strict `parse_ts_strict()`, JSON Schema validation, numeric coercion, and referential check against `dma_master`; rejected rows go to `quarantine` with PII redacted | `tests/test_invalid_ingest.py`, `tests/test_redact.py` |
| `citizen_reports.csv` has wrong `language` tags (e.g., Bangla script tagged `mixed`, Banglish tagged `en`) and missing `dma_id_hint` / coordinates | Stored faithfully in `language_tag`; downstream NLP detects actual script/language independently | `tests/test_baseline_load.py` |
| Unicode Bangla text and pipe-separated aliases (e.g., `বেড়িবাধ` decomposed nukta) | `normalize_text()` applies Unicode NFC normalization and collapses whitespace without altering Bangla characters; gazetteer aliases split on `\|` into JSON arrays | `tests/test_baseline_load.py` |
| Scenario B intraday metric overlay (`2025-12-01T18:00:00Z`) | Flagged `is_point_in_time = True` (`ts` time != `00:00:00`) so point-in-time checks do not corrupt daily rolling baselines | `tests/test_scenario_files.py` |
| Scenario C `pressure_feed_status.json` carries flags only without metric readings | Validated via `parse_pressure_feed_status()`; last known metric values and original observation timestamps are retained alongside separate `dma_quality_overlay` flags | `tests/test_scenario_files.py` |

---

## 3. 28-Day Baseline History Extension (`history/backfill.py`)

Because the starter pack contains only 1–4 days per DMA, `backfill()` generates **28 days of pre-starter synthetic history** (`8 × 28 = 224` rows) so temporal anomaly detectors have a 4-week rolling baseline:

- **Anchor selection:** Uses each DMA's **earliest** starter row (`ORDER BY ts ASC LIMIT 1`), which is pre-onset for `DMA-GUL-014`, `DMA-DHN-003`, and `DMA-MDP-007`, chosen purely chronologically without reading any validation labels.
- **Window:** Strictly the 28 calendar days preceding each DMA's earliest starter date (`2025-10-31`–`2025-11-27` for the 3 multi-day DMAs; `2025-11-03`–`2025-11-30` for the other 5), never colliding with starter dates.
- **Weekly seasonality:** Bangladesh weekend adjustment (`Fri = 0.94`, `Sat = 0.97`, `Sun–Thu = 1.00`), normalized by the anchor date's factor so the anchor scale is preserved.
- **Stochastic model:** Deterministic per-DMA PRNG (`BACKFILL_SEED ^ crc32(dma_id)`, default seed `2026`):
  - `metered_consumption_kl`: `m0 * weekly_factor * (1 + N(0, 0.015))`
  - `apparent_loss`: `max(0.3 * al0, al0 * (1 + N(0, 0.08)))` (falls back to `0.04 * m0` if `inflow_kl` is missing)
  - `inflow_kl`: `metered_consumption_kl + apparent_loss`
  - `night_flow_kl_h`: `nf0 * (1 + N(0, 0.02))`, clipped to `<= 0.9 * inflow_kl / 24` so night flow never exceeds average hourly inflow
- **Quality quirk injection:** One random interior day per DMA is flagged `["estimated"]` with metrics interpolated as the mean of adjacent days. No synthetic leaks or billing artifacts are injected into the baseline backfill.
- **Provenance labeling:** All generated rows are explicitly tagged `source = "synthetic_backfill"` and `is_synthetic = 1`. All 17 original rows remain untouched (`source = "starter"`, `is_synthetic = 0`).

---

## 4. Diurnal Profile Assumption

`diurnal_profile(inflow_kl, night_flow_kl_h)` derives a 24-hour UTC-indexed flow curve on the fly (never persisted) by setting the minimum at **03:00 local time (UTC+6, i.e., 21:00 UTC)** equal to `night_flow_kl_h` and distributing remaining daily volume across a bimodal morning peak (~07:00 local) and evening peak (~19:00 local) such that the 24-hour sum equals `inflow_kl`.

---

## 5. Synthetic Map Geometry

`Data_Pack/samples/dma_boundaries.geojson` supplies polygons for 2 of 8 DMAs (`DMA-GUL-014`, `DMA-MDP-007`). For the remaining 6 DMAs, `load_baseline()` generates a ±0.0025° bounding square around `(centroid_lat, centroid_lon)` and explicitly flags `is_synthetic = 1` in `dma_boundaries`.

---

## 6. Simulated Clock (`as_of`)

Starter data spans late November through `2025-12-01`. To avoid wall-clock drift breaking SLA remaining hours, work-order age, and sensor staleness calculations, `system_state.as_of` defaults to `2025-12-01T18:00:00Z` and advances only when replaying later scenarios.

---

## 7. Ground-Truth Firewall

`ground_truth_tag` and `notes_for_team_validation` are stripped in `ingest/normalize.py` (`FIREWALL_FIELDS`) immediately after schema validation. No SQLite table stores `ground_truth_tag`, and no production intelligence, fusion, or ranking module imports or references it.

---

## 8. Limitations

- **Thin labelled baseline:** Only a handful of starter rows carry validation tags; multi-week history is synthetic stationary noise around each DMA's earliest starter point.
- **No external weather/rainfall feed:** Heat demand surges are inferred from concurrent inflow + metered consumption rises with flat night flow rather than external temperature sensors.
- **Simplified geometry:** Six DMA boundaries are synthetic centroid squares rather than surveyed municipal pipe polygons.
- **Partial holdout records:** `holdout_injection.csv` omits `metered_consumption_kl`, `inflow_kl`, and `data_quality_flags`, requiring explicit imputation assumptions during offline validation.
