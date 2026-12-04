from __future__ import annotations

import sqlite3
from pathlib import Path

from app.config import DEFAULT_AS_OF

SCHEMA_DDL = """
CREATE TABLE IF NOT EXISTS dma_master (
    dma_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    zone_code TEXT NOT NULL,
    centroid_lat REAL NOT NULL,
    centroid_lon REAL NOT NULL,
    population_est INTEGER,
    pipe_km_est REAL,
    parent_dma_id TEXT
);

CREATE TABLE IF NOT EXISTS dma_metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dma_id TEXT NOT NULL REFERENCES dma_master(dma_id),
    ts TEXT NOT NULL,
    metered_consumption_kl REAL NOT NULL,
    night_flow_kl_h REAL NOT NULL,
    inflow_kl REAL,
    data_quality_flags TEXT NOT NULL,
    source TEXT NOT NULL,
    is_synthetic INTEGER NOT NULL DEFAULT 0,
    is_point_in_time INTEGER NOT NULL DEFAULT 0,
    ingested_at TEXT NOT NULL,
    UNIQUE(dma_id, ts, source)
);

CREATE INDEX IF NOT EXISTS idx_dma_metrics_dma_ts ON dma_metrics(dma_id, ts);

CREATE TABLE IF NOT EXISTS dma_quality_overlay (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dma_id TEXT NOT NULL REFERENCES dma_master(dma_id),
    overlay_ts TEXT NOT NULL,
    data_quality_flags TEXT NOT NULL,
    source TEXT NOT NULL,
    ingested_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sensor_status (
    sensor_id TEXT PRIMARY KEY,
    dma_id TEXT NOT NULL REFERENCES dma_master(dma_id),
    feed_status TEXT NOT NULL,
    last_live_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    source TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS citizen_reports (
    report_id TEXT PRIMARY KEY,
    ts TEXT NOT NULL,
    channel TEXT NOT NULL,
    text TEXT NOT NULL,
    language_tag TEXT NOT NULL,
    landmark TEXT,
    dma_id_hint TEXT REFERENCES dma_master(dma_id),
    lat REAL,
    lon REAL,
    duplicate_of TEXT,
    source TEXT NOT NULL,
    ingested_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS work_orders (
    wo_id TEXT PRIMARY KEY,
    dma_id TEXT NOT NULL REFERENCES dma_master(dma_id),
    opened_at TEXT NOT NULL,
    type TEXT NOT NULL,
    status TEXT NOT NULL,
    priority_hint TEXT,
    sla_hours_remaining REAL,
    assignee_role TEXT,
    closed_at TEXT,
    resolution_code TEXT,
    notes TEXT,
    source TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pressure_events (
    event_id TEXT PRIMARY KEY,
    dma_id TEXT NOT NULL REFERENCES dma_master(dma_id),
    ts_start TEXT NOT NULL,
    ts_end TEXT,
    severity TEXT NOT NULL,
    pressure_kpa REAL NOT NULL,
    sensor_id TEXT,
    feed_status TEXT,
    source TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS critical_sites (
    site_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    site_type TEXT NOT NULL,
    dma_id TEXT NOT NULL REFERENCES dma_master(dma_id),
    lat REAL NOT NULL,
    lon REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS crews (
    crew_id TEXT PRIMARY KEY,
    crew_name TEXT NOT NULL,
    crew_type TEXT NOT NULL,
    assignee_role TEXT,
    shift TEXT NOT NULL,
    shift_start TEXT NOT NULL,
    shift_end TEXT NOT NULL,
    status TEXT NOT NULL,
    base_zone_code TEXT,
    max_jobs_per_shift INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS landmark_gazetteer (
    landmark_id TEXT PRIMARY KEY,
    landmark TEXT NOT NULL,
    aliases TEXT NOT NULL,
    dma_id TEXT NOT NULL REFERENCES dma_master(dma_id),
    lat REAL NOT NULL,
    lon REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS dma_boundaries (
    dma_id TEXT PRIMARY KEY REFERENCES dma_master(dma_id),
    name TEXT NOT NULL,
    geometry TEXT NOT NULL,
    is_synthetic INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS quarantine (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ingested_at TEXT NOT NULL,
    source_file TEXT NOT NULL,
    row_number INTEGER NOT NULL,
    entity TEXT NOT NULL,
    reasons TEXT NOT NULL,
    raw_redacted TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cases (
    case_id TEXT PRIMARY KEY,
    dma_id TEXT NOT NULL REFERENCES dma_master(dma_id),
    wo_id TEXT,
    status TEXT NOT NULL,
    owner_crew_id TEXT,
    assignee_role TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    sim_ts TEXT NOT NULL,
    pattern TEXT,
    next_step TEXT,
    rank_at_open INTEGER,
    resolution_code TEXT,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    sim_ts TEXT,
    actor TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    action TEXT NOT NULL,
    before_json TEXT,
    after_json TEXT,
    note TEXT
);

CREATE TABLE IF NOT EXISTS system_state (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def connect(path: Path | str) -> sqlite3.Connection:
    """Open a SQLite connection configured with WAL mode and foreign keys."""
    db_path = Path(path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA busy_timeout=5000;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    """Initialize all application tables and seed default system state."""
    conn.executescript(SCHEMA_DDL)
    # Safe column migration for pre-existing audit_log tables.
    cols = {
        str(r["name"])
        for r in conn.execute("PRAGMA table_info(audit_log)").fetchall()
    }
    if "sim_ts" not in cols:
        conn.execute("ALTER TABLE audit_log ADD COLUMN sim_ts TEXT")

    defaults = (
        ("as_of", DEFAULT_AS_OF),
        ("state_version", "1"),
        ("global_ingest_status", "ok"),
        ("applied_scenarios", "[]"),
        ("model_service_down", "0"),
        ("disabled_roles", "[]"),
        ("db_fail", "0"),
    )
    for k, v in defaults:
        conn.execute(
            "INSERT OR IGNORE INTO system_state(key, value) VALUES (?, ?)",
            (k, v),
        )
    conn.commit()


def reset_db(path: Path | str) -> sqlite3.Connection:
    """Remove existing SQLite database and WAL/SHM files, then re-initialize."""
    db_path = Path(path)
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(f"{db_path}{suffix}")
        if candidate.exists():
            candidate.unlink()
    conn = connect(db_path)
    init_db(conn)
    return conn


def get_as_of(conn: sqlite3.Connection) -> str:
    """Return the simulated as-of UTC timestamp from system_state."""
    row = conn.execute(
        "SELECT value FROM system_state WHERE key = 'as_of'"
    ).fetchone()
    return str(row["value"]) if row else DEFAULT_AS_OF


def set_as_of(conn: sqlite3.Connection, as_of_ts: str) -> None:
    """Update the simulated as-of UTC timestamp in system_state."""
    conn.execute(
        "INSERT OR REPLACE INTO system_state(key, value) VALUES ('as_of', ?)",
        (as_of_ts,),
    )
    conn.commit()


def get_state(conn: sqlite3.Connection, key: str, default: str = "") -> str:
    """Read a key from system_state."""
    row = conn.execute(
        "SELECT value FROM system_state WHERE key = ?",
        (key,),
    ).fetchone()
    return str(row["value"]) if row else default


def set_state(conn: sqlite3.Connection, key: str, value: str) -> None:
    """Upsert a key in system_state."""
    conn.execute(
        "INSERT OR REPLACE INTO system_state(key, value) VALUES (?, ?)",
        (key, str(value)),
    )
    conn.commit()


def get_state_version(conn: sqlite3.Connection) -> int:
    """Return the integer state_version used for priority cache invalidation."""
    return int(get_state(conn, "state_version", "1"))


def bump_state_version(conn: sqlite3.Connection) -> int:
    """Increment and persist system_state.state_version."""
    nxt = get_state_version(conn) + 1
    set_state(conn, "state_version", str(nxt))
    return nxt
