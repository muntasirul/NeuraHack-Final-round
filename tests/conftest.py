from __future__ import annotations

from pathlib import Path
import sqlite3
import pytest

from app.config import DATA_PACK_DIR
from app.db import reset_db
from app.history.backfill import backfill
from app.ingest.loaders import load_baseline


@pytest.fixture()
def data_pack() -> Path:
    return DATA_PACK_DIR


@pytest.fixture()
def conn(tmp_path: Path, data_pack: Path) -> sqlite3.Connection:
    db_file = tmp_path / "test_neurahack.db"
    connection = reset_db(db_file)
    load_baseline(connection, data_pack)
    backfill(connection)
    yield connection
    connection.close()
