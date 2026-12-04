from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.intelligence.intent_model import INTENT_MODEL_PATH, train_intent_classifier  # noqa: E402


def main() -> None:
    bundle = train_intent_classifier(save_path=INTENT_MODEL_PATH)
    print(
        json.dumps(
            {
                "model_path": str(INTENT_MODEL_PATH),
                "model_version": bundle["model_version"],
                "classes": bundle["classes"],
                "train_samples": bundle["train_samples"],
                "train_accuracy": bundle["train_accuracy"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
