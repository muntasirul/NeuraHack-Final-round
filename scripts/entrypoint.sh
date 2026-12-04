#!/usr/bin/env bash
set -euo pipefail

DB_FILE="${DB_PATH:-/app/data/neurahack.db}"
mkdir -p "$(dirname "$DB_FILE")"

if [ ! -f "$DB_FILE" ]; then
  echo "[entrypoint] Initializing SQLite DB with Data_Pack baseline + 28-day backfill at $DB_FILE ..."
  python scripts/load_data.py --db "$DB_FILE" --reset
fi

if [ ! -f "/app/backend/app/intelligence/models/impact_ranker.joblib" ]; then
  echo "[entrypoint] Training impact_ranker model artifact ..."
  python scripts/train_ranker.py
fi

if [ ! -f "/app/backend/app/intelligence/models/intent_classifier.joblib" ]; then
  echo "[entrypoint] Training multilingual intent_classifier model artifact ..."
  python scripts/train_intent_classifier.py
fi

echo "[entrypoint] Starting Uvicorn (single worker for consistent in-process chaos/cache state) ..."
exec uvicorn app.main:app --app-dir /app/backend --host 0.0.0.0 --port 8000 --workers 1
