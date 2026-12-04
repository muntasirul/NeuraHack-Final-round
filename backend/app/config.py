from __future__ import annotations

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_PACK_DIR = Path(os.environ.get("DATA_PACK_DIR", str(ROOT_DIR / "Data_Pack")))
DB_PATH = Path(os.environ.get("DB_PATH", str(ROOT_DIR / "data" / "neurahack.db")))
DEFAULT_AS_OF = os.environ.get("DEFAULT_AS_OF", "2025-12-01T18:00:00Z")
POLICY_VERSION = os.environ.get("POLICY_VERSION", "fusion-policy-1.0.0")
MODEL_VERSION = os.environ.get("MODEL_VERSION", "roles-1.0.0")
BACKFILL_DAYS = int(os.environ.get("BACKFILL_DAYS", "28"))
BACKFILL_SEED = int(os.environ.get("BACKFILL_SEED", "2026"))
MAPTILER_API_KEY = os.environ.get("MAPTILER_API_KEY", "").strip()
