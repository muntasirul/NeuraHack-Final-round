from __future__ import annotations

import math
from pathlib import Path
import sqlite3
import time
from typing import Any

import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import KFold, cross_val_predict

from app.config import MODEL_VERSION
from app.intelligence.base import RoleOutput, clip01, haversine_m

MODEL_PATH = (
    Path(__file__).resolve().parent / "models" / "impact_ranker.joblib"
)

FEATURE_NAMES = (
    "estimated_loss_mid",
    "critical_site_score",
    "population_norm",
    "sla_pressure",
    "wo_age_norm",
)

_SITE_TYPE_WEIGHTS = {
    "hospital": 1.00,
    "clinic": 0.90,
    "school": 0.70,
    "other": 0.50,
}

_MODEL_CACHE: dict[str, Any] = {}


def deterministic_impact_utility(
    estimated_loss_mid: float,
    critical_site_score: float,
    population_norm: float,
    sla_pressure: float,
    wo_age_norm: float,
) -> float:
    """Documented operational utility formula used both to generate training targets and as fallback."""
    loss_term = clip01(estimated_loss_mid / 120.0)
    raw = (
        0.45 * loss_term
        + 0.25 * clip01(critical_site_score)
        + 0.10 * clip01(population_norm)
        + 0.12 * clip01(sla_pressure)
        + 0.08 * clip01(wo_age_norm)
    )
    return clip01(raw)


def train_impact_model(
    save_path: Path | None = MODEL_PATH,
    n_samples: int = 2000,
    seed: int = 2026,
) -> dict[str, Any]:
    """Train a CPU-fast HistGradientBoostingRegressor on seeded synthetic operational scenarios."""
    rng = np.random.default_rng(seed)
    loss_mid = rng.uniform(0.0, 200.0, size=n_samples)
    # Mix of zero-loss normal days and active-loss days.
    zero_mask = rng.random(n_samples) < 0.35
    loss_mid[zero_mask] = rng.uniform(0.0, 5.0, size=int(zero_mask.sum()))
    site_score = rng.uniform(0.0, 1.0, size=n_samples)
    pop_norm = rng.uniform(0.15, 1.0, size=n_samples)
    sla_p = rng.uniform(0.0, 1.0, size=n_samples)
    wo_age = rng.uniform(0.0, 1.0, size=n_samples)

    X = np.column_stack([loss_mid, site_score, pop_norm, sla_p, wo_age])
    y = np.array(
        [
            deterministic_impact_utility(
                float(loss_mid[i]),
                float(site_score[i]),
                float(pop_norm[i]),
                float(sla_p[i]),
                float(wo_age[i]),
            )
            for i in range(n_samples)
        ],
        dtype=float,
    )
    # Add small operational calibration noise clipped to [0, 1].
    y_noisy = np.clip(y + rng.normal(0.0, 0.015, size=n_samples), 0.0, 1.0)

    def _make_model() -> HistGradientBoostingRegressor:
        return HistGradientBoostingRegressor(
            max_depth=4,
            max_iter=100,
            learning_rate=0.07,
            monotonic_cst=[1, 1, 1, 1, 1],
            random_state=seed,
        )

    kf = KFold(n_splits=5, shuffle=True, random_state=seed)
    oof_preds = np.clip(cross_val_predict(_make_model(), X, y_noisy, cv=kf), 0.0, 1.0)
    cv5_r2 = float(r2_score(y, oof_preds))
    cv5_mae = float(mean_absolute_error(y, oof_preds))
    # Spearman rank correlation via rank-transformed Pearson correlation (no scipy dependency needed).
    y_ranks = np.argsort(np.argsort(y)).astype(float)
    p_ranks = np.argsort(np.argsort(oof_preds)).astype(float)
    cv5_spearman = float(np.corrcoef(y_ranks, p_ranks)[0, 1])

    model = _make_model()
    model.fit(X, y_noisy)
    r2 = float(model.score(X, y))

    bundle = {
        "model": model,
        "model_version": MODEL_VERSION,
        "feature_names": list(FEATURE_NAMES),
        "monotonic_cst": [1, 1, 1, 1, 1],
        "train_samples": n_samples,
        "seed": seed,
        "train_r2": round(r2, 4),
        "cv5_r2": round(cv5_r2, 4),
        "cv5_mae": round(cv5_mae, 4),
        "cv5_spearman": round(cv5_spearman, 4),
    }

    if save_path is not None:
        save_path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(bundle, save_path)

    _MODEL_CACHE["bundle"] = bundle
    return bundle


def load_or_train_model(model_path: Path = MODEL_PATH) -> dict[str, Any]:
    """Load persisted HistGradientBoosting ranker, or train in-process if absent."""
    cached = _MODEL_CACHE.get("bundle")
    if cached is not None:
        return cached
    if model_path.exists():
        bundle = joblib.load(model_path)
        _MODEL_CACHE["bundle"] = bundle
        return bundle
    return train_impact_model(save_path=model_path)


def run_impact_ranker(
    conn: sqlite3.Connection,
    as_of: str,
    temporal_outputs: dict[str, RoleOutput] | None = None,
    hydraulic_outputs: dict[str, RoleOutput] | None = None,
    citizen_outputs: dict[str, RoleOutput] | None = None,
) -> dict[str, RoleOutput]:
    """Role 4: Constrained operational impact ranker combining learned HGB + site/SLA/loss factors."""
    _ = as_of
    t0 = time.perf_counter()

    dmas = conn.execute("SELECT * FROM dma_master ORDER BY dma_id").fetchall()
    sites = conn.execute("SELECT * FROM critical_sites").fetchall()

    sites_by_dma: dict[str, list[sqlite3.Row]] = {}
    for s in sites:
        sites_by_dma.setdefault(str(s["dma_id"]), []).append(s)

    model_bundle: dict[str, Any] | None = None
    used_learned = True
    try:
        model_bundle = load_or_train_model()
    except Exception:
        used_learned = False

    outputs: dict[str, RoleOutput] = {}

    for dma in dmas:
        t_dma = time.perf_counter()
        dma_id = str(dma["dma_id"])
        clat = float(dma["centroid_lat"])
        clon = float(dma["centroid_lon"])
        pop = int(dma["population_est"] or 30000)
        pop_norm = clip01(pop / 65000.0)

        t_out = temporal_outputs.get(dma_id) if temporal_outputs else None
        h_out = hydraulic_outputs.get(dma_id) if hydraulic_outputs else None
        c_out = citizen_outputs.get(dma_id) if citizen_outputs else None

        # Reference point: citizen cluster centroid if available, else DMA centroid.
        ref_lat, ref_lon = clat, clon
        if c_out and c_out.status != "down":
            cc = c_out.features.get("cluster_centroid")
            if cc and cc.get("lat") is not None and cc.get("lon") is not None:
                ref_lat = float(cc["lat"])
                ref_lon = float(cc["lon"])

        # Loss band kL/day from temporal features (suppressed to 0 on billing artifact).
        al_excess = 0.0
        nf_excess_20h = 0.0
        is_billing = False
        if t_out and t_out.status != "down":
            is_billing = bool(t_out.features.get("billing_artifact", False))
            if not is_billing:
                al_excess = max(0.0, float(t_out.features.get("al_excess_kl", 0.0)))
                nf_excess_20h = max(
                    0.0, float(t_out.features.get("nf_excess_kl_h", 0.0)) * 20.0
                )

        if al_excess == 0.0 and nf_excess_20h == 0.0:
            loss_min, loss_max = 0.0, 0.0
        elif al_excess == 0.0:
            loss_min, loss_max = round(nf_excess_20h * 0.8, 1), round(nf_excess_20h * 1.1, 1)
        elif nf_excess_20h == 0.0:
            loss_min, loss_max = round(al_excess * 0.8, 1), round(al_excess * 1.1, 1)
        else:
            loss_min = round(min(al_excess, nf_excess_20h), 1)
            loss_max = round(max(al_excess, nf_excess_20h), 1)
        loss_mid = 0.5 * (loss_min + loss_max)

        # Nearest critical site distance & weighted proximity score.
        candidate_sites = sites_by_dma.get(dma_id) or list(sites)
        nearest_site: dict[str, Any] | None = None
        best_site_score = 0.0
        best_dist = float("inf")
        for s in candidate_sites:
            dist = haversine_m(ref_lat, ref_lon, float(s["lat"]), float(s["lon"]))
            w = _SITE_TYPE_WEIGHTS.get(str(s["site_type"]), 0.50)
            s_score = w * math.exp(-dist / 500.0)
            # Only apply proximity weight strongly for sites inside the DMA or within 1.5km.
            if str(s["dma_id"]) != dma_id and dist > 1500.0:
                s_score = 0.0
            if s_score > best_site_score:
                best_site_score = s_score
            if dist < best_dist:
                best_dist = dist
                nearest_site = {
                    "site_id": str(s["site_id"]),
                    "name": str(s["name"]),
                    "site_type": str(s["site_type"]),
                    "dma_id": str(s["dma_id"]),
                    "distance_m": int(round(dist)),
                }

        sla_pressure = 0.0
        wo_age_norm = 0.0
        if h_out and h_out.status != "down":
            sla_pressure = float(h_out.features.get("sla_pressure", 0.0))
            wo_age_norm = clip01(float(h_out.features.get("max_wo_age_days", 0.0)) / 14.0)

        # Predict with learned HistGradientBoostingRegressor; deterministic fallback on failure.
        model_used = "deterministic_fallback"
        if used_learned and model_bundle is not None:
            try:
                x = np.asarray(
                    [[loss_mid, best_site_score, pop_norm, sla_pressure, wo_age_norm]],
                    dtype=float,
                )
                pred = float(model_bundle["model"].predict(x)[0])
                score = clip01(pred)
                model_used = "HistGradientBoostingRegressor"
            except Exception:
                score = deterministic_impact_utility(
                    loss_mid, best_site_score, pop_norm, sla_pressure, wo_age_norm
                )
        else:
            score = deterministic_impact_utility(
                loss_mid, best_site_score, pop_norm, sla_pressure, wo_age_norm
            )

        confidence = 0.92 if model_used == "HistGradientBoostingRegressor" else 0.75
        flags: list[str] = []
        if nearest_site and nearest_site["distance_m"] <= 500:
            flags.append("critical_site_within_500m")
        if loss_max >= 40.0:
            flags.append("high_estimated_nrw_loss")
        if is_billing:
            flags.append("loss_zeroed_billing_artifact")

        evidence: list[dict[str, Any]] = [
            {
                "text": f"Estimated NRW loss band {loss_min:.0f}-{loss_max:.0f} kL/day (pop ~{pop:,})",
                "field": "impact_ranker.features.loss_band_kl_day",
                "value": [loss_min, loss_max],
            }
        ]
        if nearest_site and nearest_site["dma_id"] == dma_id:
            evidence.append(
                {
                    "text": f"{nearest_site['site_type'].title()} ({nearest_site['name']}) within {nearest_site['distance_m']}m",
                    "field": "impact_ranker.features.nearest_site.distance_m",
                    "value": nearest_site["distance_m"],
                }
            )

        features: dict[str, Any] = {
            "loss_band_kl_day": [loss_min, loss_max],
            "estimated_loss_mid_kl_day": round(loss_mid, 1),
            "nearest_site": nearest_site,
            "critical_site_score": round(best_site_score, 4),
            "population_est": pop,
            "population_norm": round(pop_norm, 4),
            "sla_pressure": round(sla_pressure, 4),
            "wo_age_norm": round(wo_age_norm, 4),
            "model_used": model_used,
            "model_version": (
                model_bundle.get("model_version", MODEL_VERSION)
                if model_bundle
                else MODEL_VERSION
            ),
        }

        outputs[dma_id] = RoleOutput(
            role="impact_ranker",
            dma_id=dma_id,
            score=score,
            confidence=confidence,
            status="ok",
            latency_ms=(time.perf_counter() - t_dma) * 1000.0,
            features=features,
            evidence=evidence,
            flags=flags,
        )

    _ = t0
    return outputs
