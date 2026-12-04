from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.intelligence.impact_ranker import MODEL_PATH, train_impact_model  # noqa: E402
from app.intelligence.intent_model import (  # noqa: E402
    INTENT_MODEL_PATH,
    train_intent_classifier,
)


def main() -> None:
    ranker = train_impact_model(save_path=MODEL_PATH, n_samples=2000, seed=2026)
    nlp = train_intent_classifier(save_path=INTENT_MODEL_PATH)
    summary = {
        "impact_ranker": {
            "model_path": str(MODEL_PATH),
            "model_version": ranker["model_version"],
            "feature_names": ranker["feature_names"],
            "monotonic_cst": ranker["monotonic_cst"],
            "train_samples": ranker["train_samples"],
            "seed": ranker["seed"],
            "train_r2": ranker["train_r2"],
            "cv5_r2": ranker["cv5_r2"],
            "cv5_mae": ranker["cv5_mae"],
            "cv5_spearman": ranker["cv5_spearman"],
        },
        "intent_classifier": {
            "model_path": str(INTENT_MODEL_PATH),
            "model_version": nlp["model_version"],
            "train_samples": nlp["train_samples"],
            "train_accuracy": nlp["train_accuracy"],
            "cv5_accuracy": nlp["cv5_accuracy"],
            "cv5_macro_f1": nlp["cv5_macro_f1"],
            "calibration": nlp["calibration"],
        },
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
