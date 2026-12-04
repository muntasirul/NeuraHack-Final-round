from __future__ import annotations

import csv
import json
import math
import random
import sys
import tempfile
from pathlib import Path
from typing import Any

from sklearn.metrics import average_precision_score

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import DATA_PACK_DIR  # noqa: E402
from app.db import reset_db  # noqa: E402
from app.history.backfill import backfill  # noqa: E402
from app.ingest.loaders import ingest_metrics_file, load_baseline  # noqa: E402
from app.intelligence.fusion import fuse_and_rank  # noqa: E402
from app.intelligence.impact_ranker import load_or_train_model  # noqa: E402
from app.intelligence.intent_model import load_or_train_intent_classifier  # noqa: E402
from app.intelligence.temporal import run_temporal  # noqa: E402

_LEAK_PATTERNS = {
    "night_flow_leak_with_reports",
    "night_flow_leak_unverified",
    "combined_heat_and_leak",
}


def _make_fresh_conn(tmp_dir: Path, name: str):
    conn = reset_db(tmp_dir / f"{name}.db")
    load_baseline(conn, DATA_PACK_DIR)
    backfill(conn)
    return conn


def evaluate_tagged_rows(tmp_dir: Path) -> list[dict[str, Any]]:
    """Evaluate all ground_truth_tag rows in starter + scenario A + scenario D."""
    results: list[dict[str, Any]] = []

    starter_csv = DATA_PACK_DIR / "samples" / "dma_metrics.csv"
    with starter_csv.open("r", encoding="utf-8-sig", newline="") as fh:
        starter_tagged = [
            r for r in csv.DictReader(fh) if (r.get("ground_truth_tag") or "").strip()
        ]

    conn = _make_fresh_conn(tmp_dir, "starter_eval")
    try:
        for row in starter_tagged:
            dma_id = row["dma_id"]
            ts = row["ts"]
            gt = row["ground_truth_tag"].strip()
            as_of = ts[:10] + "T18:00:00Z"
            ranked = fuse_and_rank(conn, as_of=as_of)
            item = next(it for it in ranked["items"] if it["dma_id"] == dma_id)
            t_feat = item["roles"]["temporal"]["features"]
            pred_pattern = item["pattern"]

            if gt == "physical_leak_onset":
                passed = pred_pattern in _LEAK_PATTERNS
            elif gt == "billing_batch_artifact":
                passed = pred_pattern == "billing_artifact"
            elif gt == "heat_demand_surge":
                passed = bool(t_feat.get("demand_surge")) and pred_pattern not in {
                    "night_flow_leak_with_reports",
                    "night_flow_leak_unverified",
                }
            else:
                passed = False

            results.append(
                {
                    "source": "starter",
                    "dma_id": dma_id,
                    "ts": ts,
                    "ground_truth_tag": gt,
                    "predicted_pattern": pred_pattern,
                    "demand_surge": bool(t_feat.get("demand_surge")),
                    "priority_score": item["priority_score"],
                    "rank": item["rank"],
                    "passed": passed,
                }
            )
    finally:
        conn.close()

    conn_a = _make_fresh_conn(tmp_dir, "scenario_a_eval")
    try:
        ov_a = DATA_PACK_DIR / "scenarios" / "scenario_a_billing_spike" / "dma_metrics_overlay.csv"
        ingest_metrics_file(conn_a, ov_a, source="scenario_a")
        ranked_a = fuse_and_rank(conn_a, as_of="2025-12-02T18:00:00Z")
        item = next(it for it in ranked_a["items"] if it["dma_id"] == "DMA-JTR-002")
        results.append(
            {
                "source": "scenario_a",
                "dma_id": "DMA-JTR-002",
                "ts": "2025-12-02T00:00:00Z",
                "ground_truth_tag": "billing_batch_artifact",
                "predicted_pattern": item["pattern"],
                "demand_surge": bool(item["roles"]["temporal"]["features"].get("demand_surge")),
                "priority_score": item["priority_score"],
                "rank": item["rank"],
                "passed": item["pattern"] == "billing_artifact" and item["excavation_suppressed"],
            }
        )
    finally:
        conn_a.close()

    conn_d = _make_fresh_conn(tmp_dir, "scenario_d_eval")
    try:
        ov_d = DATA_PACK_DIR / "scenarios" / "scenario_d_combined_stress" / "dma_metrics_overlay.csv"
        ingest_metrics_file(conn_d, ov_d, source="scenario_d")
        for day_ts, gt in (
            ("2025-12-02T00:00:00Z", "physical_leak_onset"),
            ("2025-12-03T00:00:00Z", "heat_demand_surge"),
        ):
            as_of = day_ts[:10] + "T18:00:00Z"
            ranked_d = fuse_and_rank(conn_d, as_of=as_of)
            item = next(it for it in ranked_d["items"] if it["dma_id"] == "DMA-MDP-007")
            t_feat = item["roles"]["temporal"]["features"]
            if gt == "physical_leak_onset":
                passed = item["pattern"] in _LEAK_PATTERNS
            else:
                passed = item["pattern"] == "combined_heat_and_leak" and bool(t_feat.get("demand_surge"))
            results.append(
                {
                    "source": "scenario_d",
                    "dma_id": "DMA-MDP-007",
                    "ts": day_ts,
                    "ground_truth_tag": gt,
                    "predicted_pattern": item["pattern"],
                    "demand_surge": bool(t_feat.get("demand_surge")),
                    "priority_score": item["priority_score"],
                    "rank": item["rank"],
                    "passed": passed,
                }
            )
    finally:
        conn_d.close()

    return results


def evaluate_holdout(tmp_dir: Path) -> list[dict[str, Any]]:
    """Inject holdout_injection.csv with documented field imputation and verify detection."""
    conn = _make_fresh_conn(tmp_dir, "holdout_eval")
    holdout_csv = DATA_PACK_DIR / "samples" / "holdout_injection.csv"
    out: list[dict[str, Any]] = []
    try:
        with holdout_csv.open("r", encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.DictReader(fh))

        for raw in rows:
            dma_id = raw["dma_id"]
            ts = raw["ts"]
            nf = float(raw["night_flow_kl_h"])

            last = conn.execute(
                """
                SELECT metered_consumption_kl, night_flow_kl_h, inflow_kl
                FROM dma_metrics
                WHERE dma_id = ?
                ORDER BY ts DESC LIMIT 1
                """,
                (dma_id,),
            ).fetchone()
            last_m = float(last["metered_consumption_kl"])
            last_nf = float(last["night_flow_kl_h"])
            last_in = float(last["inflow_kl"])

            imp_m = round(last_m, 1)
            imp_in = round(last_in + max(0.0, nf - last_nf) * 24.0, 1)
            conn.execute(
                """
                INSERT INTO dma_metrics(
                    dma_id, ts, metered_consumption_kl, night_flow_kl_h, inflow_kl,
                    data_quality_flags, source, is_synthetic, is_point_in_time, ingested_at
                ) VALUES (?, ?, ?, ?, ?, '["ok"]', 'holdout', 0, 0, '2025-12-02T00:00:00Z')
                """,
                (dma_id, ts, imp_m, nf, imp_in),
            )
        conn.commit()

        ranked = fuse_and_rank(conn, as_of="2025-12-02T18:00:00Z")
        by_dma = {it["dma_id"]: it for it in ranked["items"]}

        for raw in rows:
            dma_id = raw["dma_id"]
            gt = raw["ground_truth_tag"].strip()
            item = by_dma[dma_id]
            flagged = item["pattern"] in _LEAK_PATTERNS
            passed = flagged if gt == "physical_leak_onset" else (not flagged)
            out.append(
                {
                    "dma_id": dma_id,
                    "ts": raw["ts"],
                    "ground_truth_tag": gt,
                    "predicted_pattern": item["pattern"],
                    "nf_uplift_pct": round(
                        float(item["roles"]["temporal"]["features"]["nf_uplift_pct"]) * 100.0,
                        1,
                    ),
                    "priority_score": item["priority_score"],
                    "rank": item["rank"],
                    "passed": passed,
                }
            )
    finally:
        conn.close()
    return out


def _ndcg_at_k(relevances: list[float], k: int = 3) -> float:
    def dcg(vals: list[float]) -> float:
        return sum(v / math.log2(i + 2) for i, v in enumerate(vals[:k]))

    ideal = sorted(relevances, reverse=True)
    idcg = dcg(ideal)
    if idcg <= 0.0:
        return 1.0
    return dcg(relevances) / idcg


def evaluate_synthetic_stress(
    tmp_dir: Path, n_slates: int = 30, seed: int = 2026
) -> dict[str, Any]:
    """Run 240 realistic DMA-day stress evaluations (30 slates x 8 DMAs) including hard borderline cases
    plus multi-role vs single-role vs fallback ablation NDCG@3 comparison.
    """
    rng = random.Random(seed)
    base_conn = _make_fresh_conn(tmp_dir, "stress_base")
    dmas = [
        str(r["dma_id"])
        for r in base_conn.execute("SELECT dma_id FROM dma_master ORDER BY dma_id").fetchall()
    ]
    anchors: dict[str, tuple[float, float, float]] = {}
    for d in dmas:
        r = base_conn.execute(
            """
            SELECT metered_consumption_kl, night_flow_kl_h, inflow_kl
            FROM dma_metrics WHERE dma_id = ? AND source = 'starter'
            ORDER BY ts ASC LIMIT 1
            """,
            (d,),
        ).fetchone()
        anchors[d] = (
            float(r["metered_consumption_kl"]),
            float(r["night_flow_kl_h"]),
            float(r["inflow_kl"]),
        )
    base_conn.close()

    tp = fp = fn = tn = 0
    billing_correct = billing_total = 0
    heat_correct = heat_total = 0
    ndcg_full: list[float] = []
    ndcg_temporal_only: list[float] = []
    ndcg_no_temporal: list[float] = []
    ndcg_fallback: list[float] = []
    probs_and_labels: list[tuple[float, int]] = []

    for slate_idx in range(n_slates):
        conn = _make_fresh_conn(tmp_dir, f"stress_{slate_idx}")
        try:
            for d in dmas:
                conn.execute(
                    "DELETE FROM dma_metrics WHERE dma_id = ? AND source = 'starter' AND ts > '2025-11-28T00:00:00Z' AND dma_id IN ('DMA-GUL-014','DMA-DHN-003','DMA-MDP-007')",
                    (d,),
                )
            conn.execute("DELETE FROM citizen_reports")
            conn.execute("DELETE FROM pressure_events")
            conn.execute("DELETE FROM work_orders")

            slate_gt: dict[str, tuple[str, float]] = {}
            # Mix of major leaks, subtle borderline early leaks (6-13%), billing artifacts,
            # heat surges, noisy normal days (up to +7% jitter), and clean normal days.
            kinds = [
                "major_leak",
                "moderate_leak",
                "borderline_leak",
                "billing",
                "heat",
                "noisy_normal",
                "normal",
                "normal",
            ]
            rng.shuffle(kinds)

            for idx_d, (d, kind) in enumerate(zip(dmas, kinds)):
                m0, nf0, in0 = anchors[d]
                al0 = in0 - m0
                flags = ["ok"]
                rel = 0.0

                if kind == "major_leak":
                    uplift = rng.uniform(0.24, 0.55)
                    nf = round(nf0 * (1.0 + uplift), 1)
                    m = round(m0 * rng.uniform(0.99, 1.02), 1)
                    inflow = round(m + al0 + (nf - nf0) * 20.0, 1)
                    rel = 3.0
                    # Corroborating pressure drop + open WO for realistic multi-signal ranking.
                    conn.execute(
                        "INSERT INTO pressure_events VALUES (?, ?, '2025-12-02T08:00:00Z', NULL, 'high', 125, ?, 'live', 'stress')",
                        (f"PE-S-{slate_idx}-{idx_d}", d, f"SNS-{d}"),
                    )
                    conn.execute(
                        "INSERT INTO work_orders VALUES (?, ?, '2025-11-22T08:00:00Z', 'suspected_leak', 'open', 'high', 24, 'crew_lead_night', NULL, NULL, NULL, 'stress', '2025-12-02T00:00:00Z')",
                        (f"WO-S-{slate_idx}-{idx_d}", d),
                    )
                elif kind == "moderate_leak":
                    uplift = rng.uniform(0.14, 0.24)
                    nf = round(nf0 * (1.0 + uplift), 1)
                    m = round(m0 * rng.uniform(0.99, 1.02), 1)
                    inflow = round(m + al0 + (nf - nf0) * 18.0, 1)
                    rel = 2.0
                    conn.execute(
                        "INSERT INTO pressure_events VALUES (?, ?, '2025-12-02T10:00:00Z', NULL, 'medium', 142, ?, 'live', 'stress')",
                        (f"PE-S-{slate_idx}-{idx_d}", d, f"SNS-{d}"),
                    )
                elif kind == "borderline_leak":
                    # Subtle early-onset leak (6%-12% uplift, partial-day 10-15h flow) overlapping normal noise.
                    uplift = rng.uniform(0.06, 0.12)
                    nf = round(nf0 * (1.0 + uplift), 1)
                    m = round(m0 * rng.uniform(0.99, 1.02), 1)
                    inflow = round(m + al0 + (nf - nf0) * rng.uniform(10.0, 15.0), 1)
                    rel = 1.0
                elif kind == "billing":
                    m = round(m0 * rng.uniform(1.25, 1.50), 1)
                    inflow = round(in0 * rng.uniform(0.99, 1.01), 1)
                    nf = round(nf0 * rng.uniform(0.99, 1.01), 1)
                    flags = ["billing_batch"] if rng.random() < 0.7 else ["ok"]
                    rel = 0.0
                elif kind == "heat":
                    surge = rng.uniform(0.08, 0.18)
                    m = round(m0 * (1.0 + surge), 1)
                    inflow = round(m + al0 * rng.uniform(0.95, 1.05), 1)
                    nf = round(nf0 * rng.uniform(0.99, 1.015), 1)
                    rel = 0.0
                elif kind == "noisy_normal":
                    # High-jitter non-leak day (+4% to +9.5% NF noise + realistic ±40% apparent-loss meter drift).
                    uplift = rng.uniform(0.04, 0.095)
                    nf = round(nf0 * (1.0 + uplift), 1)
                    m = round(m0 * rng.uniform(0.98, 1.02), 1)
                    inflow = round(m + al0 * rng.uniform(1.05, 1.45), 1)
                    rel = 0.0
                else:
                    m = round(m0 * rng.uniform(0.98, 1.02), 1)
                    inflow = round(m + al0 * rng.uniform(0.92, 1.08), 1)
                    nf = round(nf0 * rng.uniform(0.97, 1.03), 1)
                    rel = 0.0

                conn.execute(
                    """
                    INSERT OR REPLACE INTO dma_metrics(
                        dma_id, ts, metered_consumption_kl, night_flow_kl_h, inflow_kl,
                        data_quality_flags, source, is_synthetic, is_point_in_time, ingested_at
                    ) VALUES (?, '2025-12-02T00:00:00Z', ?, ?, ?, ?, 'api', 1, 0, '2025-12-02T00:00:00Z')
                    """,
                    (d, m, nf, inflow, json.dumps(flags)),
                )
                slate_gt[d] = (kind, rel)
            conn.commit()

            as_of = "2025-12-02T18:00:00Z"
            t_out = run_temporal(conn, as_of=as_of)
            ranked_full = fuse_and_rank(conn, as_of=as_of)
            ranked_t_only = fuse_and_rank(
                conn,
                as_of=as_of,
                disabled_roles=["hydraulic", "citizen_nlp", "impact_ranker"],
            )
            ranked_no_t = fuse_and_rank(
                conn,
                as_of=as_of,
                disabled_roles=["temporal"],
            )
            ranked_fb = fuse_and_rank(conn, as_of=as_of, model_service_down=True)

            ndcg_full.append(_ndcg_at_k([slate_gt[it["dma_id"]][1] for it in ranked_full["items"]], k=3))
            ndcg_temporal_only.append(_ndcg_at_k([slate_gt[it["dma_id"]][1] for it in ranked_t_only["items"]], k=3))
            ndcg_no_temporal.append(_ndcg_at_k([slate_gt[it["dma_id"]][1] for it in ranked_no_t["items"]], k=3))
            ndcg_fallback.append(_ndcg_at_k([slate_gt[it["dma_id"]][1] for it in ranked_fb["items"]], k=3))

            by_dma = {it["dma_id"]: it for it in ranked_full["items"]}
            for d, (kind, _) in slate_gt.items():
                item = by_dma[d]
                pred_leak = item["pattern"] in _LEAK_PATTERNS
                is_leak = kind in {"major_leak", "moderate_leak", "borderline_leak"}
                prob_leak = float(t_out[d].features.get("leak_probability", t_out[d].score))
                probs_and_labels.append((prob_leak, 1 if is_leak else 0))

                if is_leak and pred_leak:
                    tp += 1
                elif (not is_leak) and pred_leak:
                    fp += 1
                elif is_leak and (not pred_leak):
                    fn += 1
                else:
                    tn += 1

                if kind == "billing":
                    billing_total += 1
                    if item["pattern"] == "billing_artifact":
                        billing_correct += 1
                elif kind == "heat":
                    heat_total += 1
                    if not pred_leak and item["roles"]["temporal"]["features"].get("demand_surge"):
                        heat_correct += 1
        finally:
            conn.close()

    precision = tp / max(tp + fp, 1)
    recall = tp / max(tp + fn, 1)
    f1 = (2 * precision * recall) / max(precision + recall, 1e-9)
    y_true = [y for _, y in probs_and_labels]
    y_prob = [p for p, _ in probs_and_labels]
    pr_auc = float(average_precision_score(y_true, y_prob))
    brier = sum((p - y) ** 2 for p, y in probs_and_labels) / max(len(probs_and_labels), 1)

    bins: list[dict[str, Any]] = []
    ece = 0.0
    total_n = max(len(probs_and_labels), 1)
    edges = [(0.0, 0.2), (0.2, 0.4), (0.4, 0.6), (0.6, 0.8), (0.8, 1.01)]
    for lo, hi in edges:
        bucket = [(p, y) for p, y in probs_and_labels if lo <= p < hi]
        if bucket:
            mp = sum(p for p, _ in bucket) / len(bucket)
            er = sum(y for _, y in bucket) / len(bucket)
            ece += (len(bucket) / total_n) * abs(mp - er)
        else:
            mp = None
            er = None
        bins.append(
            {
                "bin": f"[{lo:.1f}, {min(hi, 1.0):.1f}]",
                "count": len(bucket),
                "mean_predicted_prob": round(mp, 3) if mp is not None else None,
                "empirical_leak_rate": round(er, 3) if er is not None else None,
            }
        )

    return {
        "total_dma_days": len(probs_and_labels),
        "slates": n_slates,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "pr_auc": round(pr_auc, 4),
        "brier_score": round(brier, 4),
        "ece": round(ece, 4),
        "ndcg_at_3": round(sum(ndcg_full) / len(ndcg_full), 4),
        "ablation_ndcg_at_3": {
            "full_4_role_fusion": round(sum(ndcg_full) / len(ndcg_full), 4),
            "temporal_only": round(sum(ndcg_temporal_only) / len(ndcg_temporal_only), 4),
            "no_temporal_3_roles": round(sum(ndcg_no_temporal) / len(ndcg_no_temporal), 4),
            "deterministic_fallback": round(sum(ndcg_fallback) / len(ndcg_fallback), 4),
        },
        "billing_artifact_accuracy": round(billing_correct / max(billing_total, 1), 4),
        "heat_surge_specificity": round(heat_correct / max(heat_total, 1), 4),
        "calibration_bins": bins,
    }


def write_report(results: dict[str, Any]) -> None:
    docs_dir = ROOT_DIR / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    (docs_dir / "validation_results.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    tagged = results["tagged_rows"]
    holdout = results["holdout"]
    stress = results["synthetic_stress"]
    ab = stress["ablation_ndcg_at_3"]

    lines = [
        "# Offline Validation Report",
        "",
        "> **Firewall guarantee:** `ground_truth_tag` is never stored in SQLite or read by any production module under `backend/app/`. Only `scripts/evaluate_offline.py` reads validation tags offline.",
        "",
        "## 1. Starter & Scenario Ground-Truth Evaluation",
        "",
        f"Passed **{sum(1 for r in tagged if r['passed'])}/{len(tagged)}** labelled rows.",
        "",
        "| Source | DMA | Timestamp | Ground Truth | Predicted Pattern | Score | Rank | Pass |",
        "|---|---|---|---|---|---:|---:|:---:|",
    ]
    for r in tagged:
        lines.append(
            f"| {r['source']} | `{r['dma_id']}` | `{r['ts']}` | `{r['ground_truth_tag']}` | `{r['predicted_pattern']}` | {r['priority_score']} | #{r['rank']} | {'✅' if r['passed'] else '❌'} |"
        )

    lines += [
        "",
        "## 2. Holdout Injection Evaluation (`holdout_injection.csv`)",
        "",
        "Imputation rule for partial holdout records: carried forward each DMA's latest `metered_consumption_kl`, set `inflow_kl = last_inflow + max(0, delta_night_flow) * 24`, and set `data_quality_flags = ['ok']`.",
        "",
        "| DMA | Timestamp | Ground Truth | Night-Flow Uplift | Predicted Pattern | Score | Rank | Pass |",
        "|---|---|---|---:|---|---:|---:|:---:|",
    ]
    for h in holdout:
        lines.append(
            f"| `{h['dma_id']}` | `{h['ts']}` | `{h['ground_truth_tag']}` | {h['nf_uplift_pct']:+.1f}% | `{h['predicted_pattern']}` | {h['priority_score']} | #{h['rank']} | {'✅' if h['passed'] else '❌'} |"
        )

    lines += [
        "",
        f"## 3. Realistic Synthetic Stress Benchmark ({stress['total_dma_days']} DMA-Days, {stress['slates']} Slates)",
        "",
        "Includes subtle early-onset leaks (6%–12% uplift, partial-day 10–15h duration), noisy normal days (+4%–9.5% NF jitter with meter-timing apparent-loss drift), unflagged billing spikes, heat demand surges, and corroborating pressure/WO signals.",
        "",
        "| Metric | Value |",
        "|---|---:|",
        f"| Physical Leak Precision | **{stress['precision']:.4f}** (TP={stress['tp']}, FP={stress['fp']}) |",
        f"| Physical Leak Recall (incl. subtle 6–12% leaks) | **{stress['recall']:.4f}** (FN={stress['fn']}, TN={stress['tn']}) |",
        f"| Physical Leak F1 | **{stress['f1']:.4f}** |",
        f"| Precision-Recall AUC (`PR-AUC`) | **{stress['pr_auc']:.4f}** |",
        f"| Ranking Quality (`NDCG@3` — Full 4-Role Fusion) | **{stress['ndcg_at_3']:.4f}** |",
        f"| Probability Calibration (`Brier Score`) | **{stress['brier_score']:.4f}** |",
        f"| Expected Calibration Error (`ECE`) | **{stress['ece']:.4f}** |",
        f"| Billing Artifact Accuracy (incl. unflagged spikes) | **{stress['billing_artifact_accuracy']:.4f}** |",
        f"| Heat Demand Surge Specificity | **{stress['heat_surge_specificity']:.4f}** |",
        "",
        "### Role-Ablation Ranking Comparison (`NDCG@3`)",
        "",
        "| Configuration | Mean `NDCG@3` | Notes |",
        "|---|---:|---|",
        f"| **Full 4-Role Fusion** | **{ab['full_4_role_fusion']:.4f}** | Temporal + Hydraulic + Citizen NLP + Impact Ranker |",
        f"| Temporal Role Only | {ab['temporal_only']:.4f} | Misses corroborating pressure events, WO SLA & critical-site impact |",
        f"| 3 Roles without Temporal | {ab['no_temporal_3_roles']:.4f} | Hydraulic + Citizen + Impact only (degraded mode) |",
        f"| Deterministic Fallback Ranker | {ab['deterministic_fallback']:.4f} | Safe rule-based backup when model service is down |",
        "",
        "### Calibration Table (Platt-Calibrated `leak_probability` vs Empirical Leak Rate)",
        "",
        "| Probability Bin | Count | Mean Calibrated Prob | Empirical Leak Rate |",
        "|---|---:|---:|---:|",
    ]
    for b in stress["calibration_bins"]:
        mp = f"{b['mean_predicted_prob']:.3f}" if b["mean_predicted_prob"] is not None else "—"
        er = f"{b['empirical_leak_rate']:.3f}" if b["empirical_leak_rate"] is not None else "—"
        lines.append(f"| `{b['bin']}` | {b['count']} | {mp} | {er} |")

    lines += [
        "",
        "## 4. Learned Model 5-Fold Cross-Validation Summary",
        "",
        "| Model | Role | Samples | Train Metric | 5-Fold CV Metric | Notes |",
        "|---|---|---:|---:|---:|---|",
        f"| `HistGradientBoostingRegressor` | Impact Ranker (Role 4) | {results['model_cv']['impact_ranker']['train_samples']} | R²={results['model_cv']['impact_ranker']['train_r2']:.4f} | **CV R²={results['model_cv']['impact_ranker']['cv5_r2']:.4f}**, Spearman={results['model_cv']['impact_ranker']['cv5_spearman']:.4f}, MAE={results['model_cv']['impact_ranker']['cv5_mae']:.4f} | Monotonic constraints `[+1,+1,+1,+1,+1]` |",
        f"| `FeatureUnion(char_wb+word) + Calibrated LR` | Citizen NLP (Role 3) | {results['model_cv']['intent_classifier']['train_samples']} | Acc={results['model_cv']['intent_classifier']['train_accuracy']:.4f} | **CV Acc={results['model_cv']['intent_classifier']['cv5_accuracy']:.4f}**, Macro-F1={results['model_cv']['intent_classifier']['cv5_macro_f1']:.4f} | 5-fold Platt sigmoid calibration (BN/EN/Banglish) |",
        "",
        "## 5. Honest Limitations",
        "- The starter pack contains only 8 tagged metric rows across 4 DMAs; bulk P/R/F1, PR-AUC, ECE, and ablation metrics therefore rely on a documented seeded synthetic stress generator.",
        "- Subtle early-onset leaks below ~10% night-flow uplift intentionally overlap with noisy normal days (+4%–9%), illustrating the real-world precision/recall boundary where field acoustic verification is essential.",
        "- Holdout records omit `metered_consumption_kl` and `inflow_kl`, so holdout accuracy depends on the documented forward-carry imputation rule.",
        "",
    ]

    (docs_dir / "VALIDATION_REPORT.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    ranker_b = load_or_train_model()
    nlp_b = load_or_train_intent_classifier()
    model_cv = {
        "impact_ranker": {
            "train_samples": ranker_b.get("train_samples"),
            "train_r2": ranker_b.get("train_r2"),
            "cv5_r2": ranker_b.get("cv5_r2"),
            "cv5_mae": ranker_b.get("cv5_mae"),
            "cv5_spearman": ranker_b.get("cv5_spearman"),
            "monotonic_cst": ranker_b.get("monotonic_cst"),
        },
        "intent_classifier": {
            "train_samples": nlp_b.get("train_samples"),
            "train_accuracy": nlp_b.get("train_accuracy"),
            "cv5_accuracy": nlp_b.get("cv5_accuracy"),
            "cv5_macro_f1": nlp_b.get("cv5_macro_f1"),
            "calibration": nlp_b.get("calibration"),
        },
    }
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        results = {
            "tagged_rows": evaluate_tagged_rows(tmp_dir),
            "holdout": evaluate_holdout(tmp_dir),
            "synthetic_stress": evaluate_synthetic_stress(tmp_dir, n_slates=30, seed=2026),
            "model_cv": model_cv,
        }
    write_report(results)
    print(json.dumps(results["synthetic_stress"], indent=2))


if __name__ == "__main__":
    main()
