from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import threading
from typing import Any

from app.config import BACKFILL_DAYS, BACKFILL_SEED, DATA_PACK_DIR, DB_PATH
from app.db import (
    bump_state_version,
    connect,
    get_as_of,
    get_state,
    get_state_version,
    init_db,
    set_state,
)
from app.history.backfill import backfill
from app.ingest.loaders import load_baseline
from app.intelligence.fusion import ALL_QUANT_ROLES, fuse_and_rank
from app.observability.logging import get_logger
from app.observability.metrics import record_fusion_run
from app.scenarios.replay import get_scenario_state, replay_scenario, reset_to_baseline

_LOGGER = get_logger("app.runtime")


class DatabaseUnavailableError(RuntimeError):
    """Raised when DB write operations are attempted during simulated DB failure."""


class AppRuntime:
    """Thread-safe application state: SQLite connection, chaos toggles, priority cache & snapshot."""

    def __init__(
        self,
        db_path: Path | str = DB_PATH,
        data_pack_dir: Path | str = DATA_PACK_DIR,
        auto_load_if_empty: bool = True,
    ) -> None:
        self.db_path = Path(db_path)
        self.data_pack_dir = Path(data_pack_dir)
        self.snapshot_path = self.db_path.parent / "snapshot.json"
        self.lock = threading.RLock()

        self.conn: sqlite3.Connection = connect(self.db_path)
        init_db(self.conn)

        if auto_load_if_empty:
            cnt = int(self.conn.execute("SELECT COUNT(*) FROM dma_master").fetchone()[0])
            if cnt == 0:
                load_baseline(self.conn, self.data_pack_dir)
                backfill(self.conn, days=BACKFILL_DAYS, seed=BACKFILL_SEED)

        self.model_service_down: bool = get_state(self.conn, "model_service_down", "0") == "1"
        self.disabled_roles: list[str] = json.loads(get_state(self.conn, "disabled_roles", "[]"))
        self.db_fail: bool = get_state(self.conn, "db_fail", "0") == "1"

        self._cache_key: tuple[int, bool, tuple[str, ...]] | None = None
        self._cached_priorities: dict[str, Any] | None = None
        self._cached_priorities_bytes: bytes | None = None
        self._last_good_snapshot: dict[str, Any] | None = self._load_disk_snapshot()

        # Warm the initial snapshot so DB-fail mode works immediately on startup.
        if not self.db_fail:
            try:
                self.get_priorities()
            except Exception as exc:
                _LOGGER.warning(
                    "initial_snapshot_failed",
                    extra={"event": "initial_snapshot_failed", "error": str(exc)},
                )

    def _load_disk_snapshot(self) -> dict[str, Any] | None:
        if self.snapshot_path.exists():
            try:
                return json.loads(self.snapshot_path.read_text(encoding="utf-8"))
            except Exception:
                return None
        return None

    def _save_disk_snapshot(self, payload: dict[str, Any]) -> None:
        try:
            self.snapshot_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.snapshot_path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.snapshot_path)
        except Exception as exc:
            _LOGGER.warning(
                "snapshot_persist_failed",
                extra={"event": "snapshot_persist_failed", "error": str(exc)},
            )

    def require_db_writable(self) -> None:
        if self.db_fail:
            raise DatabaseUnavailableError(
                "Database unavailable (simulated DB failure active); read-only snapshot mode."
            )

    def invalidate_cache(self) -> None:
        self._cache_key = None
        self._cached_priorities = None
        self._cached_priorities_bytes = None

    def get_chaos_state(self) -> dict[str, Any]:
        with self.lock:
            return {
                "model_service_down": self.model_service_down,
                "disabled_roles": list(self.disabled_roles),
                "db_fail": self.db_fail,
            }

    def set_model_service_down(self, down: bool) -> dict[str, Any]:
        with self.lock:
            self.model_service_down = bool(down)
            if not self.db_fail:
                set_state(self.conn, "model_service_down", "1" if down else "0")
                bump_state_version(self.conn)
            self.invalidate_cache()
            _LOGGER.warning(
                "chaos_model_service_toggled",
                extra={"event": "chaos_model_service_toggled", "down": self.model_service_down},
            )
            return self.get_chaos_state()

    def set_role_disabled(self, role: str, disabled: bool) -> dict[str, Any]:
        if role not in ALL_QUANT_ROLES:
            raise ValueError(
                f"Unknown role '{role}'. Expected one of: {', '.join(ALL_QUANT_ROLES)}"
            )
        with self.lock:
            current = set(self.disabled_roles)
            if disabled:
                current.add(role)
            else:
                current.discard(role)
            self.disabled_roles = sorted(current)
            if not self.db_fail:
                set_state(self.conn, "disabled_roles", json.dumps(self.disabled_roles))
                bump_state_version(self.conn)
            self.invalidate_cache()
            _LOGGER.warning(
                "chaos_role_toggled",
                extra={
                    "event": "chaos_role_toggled",
                    "role": role,
                    "disabled": disabled,
                    "disabled_roles": self.disabled_roles,
                },
            )
            return self.get_chaos_state()

    def set_db_fail(self, fail: bool) -> dict[str, Any]:
        with self.lock:
            if fail and not self.db_fail:
                # Ensure snapshot is fresh before flipping DB to down.
                try:
                    self.get_priorities()
                except Exception:
                    pass
                set_state(self.conn, "db_fail", "1")
            elif not fail:
                set_state(self.conn, "db_fail", "0")
            self.db_fail = bool(fail)
            _LOGGER.warning(
                "chaos_db_toggled",
                extra={"event": "chaos_db_toggled", "db_fail": self.db_fail},
            )
            return self.get_chaos_state()

    def get_priorities(self) -> dict[str, Any]:
        with self.lock:
            if self.db_fail:
                snap = self._last_good_snapshot or self._load_disk_snapshot()
                if snap is None:
                    raise DatabaseUnavailableError("No cached snapshot available while DB is down.")
                degraded = dict(snap)
                degraded["degraded_read_only"] = True
                degraded["cache_hit"] = True
                degraded["db_status"] = "down"
                return degraded

            sv = get_state_version(self.conn)
            key = (sv, self.model_service_down, tuple(sorted(self.disabled_roles)))
            if self._cache_key == key and self._cached_priorities is not None:
                res = dict(self._cached_priorities)
                res["cache_hit"] = True
                res["degraded_read_only"] = False
                return res

            result = fuse_and_rank(
                self.conn,
                as_of=get_as_of(self.conn),
                disabled_roles=self.disabled_roles,
                model_service_down=self.model_service_down,
            )
            result["state_version"] = sv
            result["degraded_read_only"] = False
            result["cache_hit"] = False
            result["global_ingest_status"] = get_state(
                self.conn, "global_ingest_status", "ok"
            )
            record_fusion_run(result)

            self._cache_key = key
            self._cached_priorities = result
            cached_copy = dict(result)
            cached_copy["cache_hit"] = True
            self._cached_priorities_bytes = json.dumps(
                cached_copy, ensure_ascii=False, separators=(",", ":")
            ).encode("utf-8")
            self._last_good_snapshot = result
            self._save_disk_snapshot(result)
            return result

    def get_priorities_bytes(self) -> bytes | None:
        """Fast path returning pre-serialized JSON bytes when priority cache is warm."""
        with self.lock:
            if self.db_fail:
                return None
            sv = get_state_version(self.conn)
            key = (sv, self.model_service_down, tuple(sorted(self.disabled_roles)))
            if self._cache_key == key and self._cached_priorities_bytes is not None:
                return self._cached_priorities_bytes
        return None

    def run_scenario(self, name: str, actor: str = "coordinator") -> dict[str, Any]:
        with self.lock:
            key = name.strip().lower()
            if key == "reset":
                # Reset also clears simulated DB failure so the operator can always recover.
                self.db_fail = False
                self.model_service_down = False
                self.disabled_roles = []
                res = reset_to_baseline(self.conn, self.data_pack_dir)
                self.invalidate_cache()
                self.get_priorities()
                return res

            self.require_db_writable()
            res = replay_scenario(self.conn, key, self.data_pack_dir, actor=actor)
            self.invalidate_cache()
            # Recompute priorities immediately so metrics & snapshot stay fresh.
            self.get_priorities()
            return res

    def scenario_state(self) -> dict[str, Any]:
        with self.lock:
            if self.db_fail:
                snap = self._last_good_snapshot or {}
                return {
                    "as_of": snap.get("as_of"),
                    "applied_scenarios": [],
                    "global_ingest_status": "degraded",
                    "state_version": snap.get("state_version", 0),
                    "degraded_read_only": True,
                }
            st = get_scenario_state(self.conn)
            st["degraded_read_only"] = False
            return st

    def close(self) -> None:
        with self.lock:
            self.conn.close()
