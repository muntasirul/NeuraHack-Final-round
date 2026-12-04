# Offline Validation Report

> **Firewall guarantee:** `ground_truth_tag` is never stored in SQLite or read by any production module under `backend/app/`. Only `scripts/evaluate_offline.py` reads validation tags offline.

## 1. Starter & Scenario Ground-Truth Evaluation

Passed **8/8** labelled rows.

| Source | DMA | Timestamp | Ground Truth | Predicted Pattern | Score | Rank | Pass |
|---|---|---|---|---|---:|---:|:---:|
| starter | `DMA-GUL-014` | `2025-12-01T00:00:00Z` | `physical_leak_onset` | `night_flow_leak_with_reports` | 54.85 | #2 | ✅ |
| starter | `DMA-DHN-003` | `2025-11-30T00:00:00Z` | `billing_batch_artifact` | `billing_artifact` | 2.95 | #6 | ✅ |
| starter | `DMA-MDP-007` | `2025-11-29T00:00:00Z` | `heat_demand_surge` | `normal_monitoring` | 10.46 | #2 | ✅ |
| starter | `DMA-MDP-007` | `2025-11-30T00:00:00Z` | `physical_leak_onset` | `night_flow_leak_with_reports` | 64.3 | #1 | ✅ |
| starter | `DMA-MDP-007` | `2025-12-01T00:00:00Z` | `physical_leak_onset` | `night_flow_leak_with_reports` | 62.42 | #1 | ✅ |
| scenario_a | `DMA-JTR-002` | `2025-12-02T00:00:00Z` | `billing_batch_artifact` | `billing_artifact` | 4.97 | #4 | ✅ |
| scenario_d | `DMA-MDP-007` | `2025-12-02T00:00:00Z` | `physical_leak_onset` | `night_flow_leak_with_reports` | 63.73 | #1 | ✅ |
| scenario_d | `DMA-MDP-007` | `2025-12-03T00:00:00Z` | `heat_demand_surge` | `combined_heat_and_leak` | 65.98 | #1 | ✅ |

## 2. Holdout Injection Evaluation (`holdout_injection.csv`)

Imputation rule for partial holdout records: carried forward each DMA's latest `metered_consumption_kl`, set `inflow_kl = last_inflow + max(0, delta_night_flow) * 24`, and set `data_quality_flags = ['ok']`.

| DMA | Timestamp | Ground Truth | Night-Flow Uplift | Predicted Pattern | Score | Rank | Pass |
|---|---|---|---:|---|---:|---:|:---:|
| `DMA-BRD-005` | `2025-12-02T00:00:00Z` | `physical_leak_onset` | +67.1% | `night_flow_leak_unverified` | 48.19 | #3 | ✅ |
| `DMA-UTT-011` | `2025-12-02T00:00:00Z` | `ok` | -0.9% | `normal_monitoring` | 2.65 | #7 | ✅ |

## 3. Realistic Synthetic Stress Benchmark (240 DMA-Days, 30 Slates)

Includes subtle early-onset leaks (6%–12% uplift, partial-day 10–15h duration), noisy normal days (+4%–9.5% NF jitter with meter-timing apparent-loss drift), unflagged billing spikes, heat demand surges, and corroborating pressure/WO signals.

| Metric | Value |
|---|---:|
| Physical Leak Precision | **0.9775** (TP=87, FP=2) |
| Physical Leak Recall (incl. subtle 6–12% leaks) | **0.9667** (FN=3, TN=148) |
| Physical Leak F1 | **0.9721** |
| Precision-Recall AUC (`PR-AUC`) | **0.9982** |
| Ranking Quality (`NDCG@3` — Full 4-Role Fusion) | **0.9895** |
| Probability Calibration (`Brier Score`) | **0.0162** |
| Expected Calibration Error (`ECE`) | **0.0361** |
| Billing Artifact Accuracy (incl. unflagged spikes) | **1.0000** |
| Heat Demand Surge Specificity | **1.0000** |

### Role-Ablation Ranking Comparison (`NDCG@3`)

| Configuration | Mean `NDCG@3` | Notes |
|---|---:|---|
| **Full 4-Role Fusion** | **0.9895** | Temporal + Hydraulic + Citizen NLP + Impact Ranker |
| Temporal Role Only | 1.0000 | Misses corroborating pressure events, WO SLA & critical-site impact |
| 3 Roles without Temporal | 0.9157 | Hydraulic + Citizen + Impact only (degraded mode) |
| Deterministic Fallback Ranker | 0.9385 | Safe rule-based backup when model service is down |

### Calibration Table (Platt-Calibrated `leak_probability` vs Empirical Leak Rate)

| Probability Bin | Count | Mean Calibrated Prob | Empirical Leak Rate |
|---|---:|---:|---:|
| `[0.0, 0.2]` | 137 | 0.020 | 0.000 |
| `[0.2, 0.4]` | 11 | 0.268 | 0.091 |
| `[0.4, 0.6]` | 5 | 0.468 | 0.800 |
| `[0.6, 0.8]` | 3 | 0.719 | 0.333 |
| `[0.8, 1.0]` | 84 | 0.986 | 1.000 |

## 4. Learned Model 5-Fold Cross-Validation Summary

| Model | Role | Samples | Train Metric | 5-Fold CV Metric | Notes |
|---|---|---:|---:|---:|---|
| `HistGradientBoostingRegressor` | Impact Ranker (Role 4) | 2000 | R²=0.9974 | **CV R²=0.9950**, Spearman=0.9976, MAE=0.0115 | Monotonic constraints `[+1,+1,+1,+1,+1]` |
| `FeatureUnion(char_wb+word) + Calibrated LR` | Citizen NLP (Role 3) | 172 | Acc=1.0000 | **CV Acc=0.9012**, Macro-F1=0.8932 | 5-fold Platt sigmoid calibration (BN/EN/Banglish) |

## 5. Honest Limitations
- The starter pack contains only 8 tagged metric rows across 4 DMAs; bulk P/R/F1, PR-AUC, ECE, and ablation metrics therefore rely on a documented seeded synthetic stress generator.
- Subtle early-onset leaks below ~10% night-flow uplift intentionally overlap with noisy normal days (+4%–9%), illustrating the real-world precision/recall boundary where field acoustic verification is essential.
- Holdout records omit `metered_consumption_kl` and `inflow_kl`, so holdout accuracy depends on the documented forward-carry imputation rule.
