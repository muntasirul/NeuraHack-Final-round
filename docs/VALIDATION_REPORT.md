# Offline Validation Report

> **Firewall guarantee:** `ground_truth_tag` is never stored in SQLite or read by any production module under `backend/app/`. Only `scripts/evaluate_offline.py` reads validation tags offline.

## 1. Starter & Scenario Ground-Truth Evaluation

Passed **8/8** labelled rows.

| Source | DMA | Timestamp | Ground Truth | Predicted Pattern | Score | Rank | Pass |
|---|---|---|---|---|---:|---:|:---:|
| starter | `DMA-GUL-014` | `2025-12-01T00:00:00Z` | `physical_leak_onset` | `night_flow_leak_with_reports` | 54.31 | #2 | ✅ |
| starter | `DMA-DHN-003` | `2025-11-30T00:00:00Z` | `billing_batch_artifact` | `billing_artifact` | 2.92 | #7 | ✅ |
| starter | `DMA-MDP-007` | `2025-11-29T00:00:00Z` | `heat_demand_surge` | `normal_monitoring` | 10.45 | #2 | ✅ |
| starter | `DMA-MDP-007` | `2025-11-30T00:00:00Z` | `physical_leak_onset` | `night_flow_leak_with_reports` | 64.45 | #1 | ✅ |
| starter | `DMA-MDP-007` | `2025-12-01T00:00:00Z` | `physical_leak_onset` | `night_flow_leak_with_reports` | 62.45 | #1 | ✅ |
| scenario_a | `DMA-JTR-002` | `2025-12-02T00:00:00Z` | `billing_batch_artifact` | `billing_artifact` | 4.95 | #4 | ✅ |
| scenario_d | `DMA-MDP-007` | `2025-12-02T00:00:00Z` | `physical_leak_onset` | `night_flow_leak_with_reports` | 63.73 | #1 | ✅ |
| scenario_d | `DMA-MDP-007` | `2025-12-03T00:00:00Z` | `heat_demand_surge` | `combined_heat_and_leak` | 66.05 | #1 | ✅ |

## 2. Holdout Injection Evaluation (`holdout_injection.csv`)

Imputation rule for partial holdout records: carried forward each DMA's latest `metered_consumption_kl`, set `inflow_kl = last_inflow + max(0, delta_night_flow) * 24`, and set `data_quality_flags = ['ok']`.

| DMA | Timestamp | Ground Truth | Night-Flow Uplift | Predicted Pattern | Score | Rank | Pass |
|---|---|---|---:|---|---:|---:|:---:|
| `DMA-BRD-005` | `2025-12-02T00:00:00Z` | `physical_leak_onset` | +67.1% | `night_flow_leak_unverified` | 47.98 | #3 | ✅ |
| `DMA-UTT-011` | `2025-12-02T00:00:00Z` | `ok` | -0.9% | `normal_monitoring` | 3.07 | #7 | ✅ |

## 3. Seeded Synthetic Stress Benchmark (200 DMA-Days, 25 Slates)

| Metric | Value |
|---|---:|
| Physical Leak Precision | **1.0000** (TP=75, FP=0) |
| Physical Leak Recall | **1.0000** (FN=0, TN=125) |
| Physical Leak F1 | **1.0000** |
| Ranking Quality (`NDCG@3`) | **0.9906** |
| Probability Calibration (`Brier Score`) | **0.0057** |
| Billing Artifact Accuracy | **1.0000** |
| Heat Demand Surge Specificity | **1.0000** |

### Calibration Table (Temporal Score vs Empirical Leak Rate)

| Score Bin | Count | Mean Predicted Score | Empirical Leak Rate |
|---|---:|---:|---:|
| `[0.0, 0.2]` | 125 | 0.042 | 0.000 |
| `[0.2, 0.4]` | 0 | — | — |
| `[0.4, 0.6]` | 0 | — | — |
| `[0.6, 0.8]` | 8 | 0.752 | 1.000 |
| `[0.8, 1.0]` | 67 | 0.951 | 1.000 |

## 4. Honest Limitations
- The starter pack contains only 8 tagged metric rows across 4 DMAs; therefore bulk P/R/F1 and calibration metrics rely on a documented seeded synthetic generator.
- Holdout records omit `metered_consumption_kl` and `inflow_kl`, so holdout accuracy depends on the forward-carry imputation assumption.
- Real utility deployments should recalibrate probability bins with confirmed acoustic-survey repair logs over several billing cycles.
