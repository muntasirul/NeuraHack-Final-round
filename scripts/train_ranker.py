from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.intelligence.impact_ranker import MODEL_PATH, train_impact_model  # noqa: E402


def main() -> None:
    bundle = train_impact_model(save_path=MODEL_PATH, n_samples=2000, seed=2026)
    summary = {
        "model_path": str(MODEL_PATH),
        "model_version": bundle["model_version"],
        "feature_names": bundle["feature_names"],
        "train_samples": bundle["train_samples"],
        "seed": bundle["seed"],
        "train_r2": bundle["train_r2"],
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
