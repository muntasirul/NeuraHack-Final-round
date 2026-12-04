from __future__ import annotations

import csv
from datetime import datetime, timezone
import io
import json
import sqlite3
from typing import Any

from app.db import bump_state_version, get_as_of
from app.intelligence.base import parse_utc
from app.observability.logging import get_logger
from app.observability.metrics import record_case_transition
from app.observability.redact import redact_obj, redact_text

_LOGGER = get_logger("app.cases.service")


class CaseError(Exception):
    """Base domain error for case operations."""

    status_code = 400


class CaseNotFoundError(CaseError):
    status_code = 404


class CaseConflictError(CaseError):
    status_code = 409


ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "new": {"assigned"},
    "assigned": {"acknowledged", "investigating", "escalated", "closed"},
    "acknowledged": {"investigating", "escalated", "closed"},
    "investigating": {"escalated", "closed"},
    "escalated": {"assigned", "investigating", "closed"},
    "closed": set(),
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def append_audit(
    conn: sqlite3.Connection,
    actor: str,
    entity_type: str,
    entity_id: str,
    action: str,
    before: dict[str, Any] | None,
    after: dict[str, Any] | None,
    note: str | None = None,
    sim_ts: str | None = None,
) -> int:
    """Append an immutable, PII-redacted entry to audit_log."""
    now = _utc_now()
    s_ts = sim_ts or get_as_of(conn)
    safe_before = (
        json.dumps(redact_obj(before, allow_keys={"name"}), ensure_ascii=False)
        if before is not None
        else None
    )
    safe_after = (
        json.dumps(redact_obj(after, allow_keys={"name"}), ensure_ascii=False)
        if after is not None
        else None
    )
    safe_note = redact_text(note) if note else None

    cur = conn.execute(
        """
        INSERT INTO audit_log(
            ts, sim_ts, actor, entity_type, entity_id, action, before_json, after_json, note
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            now,
            s_ts,
            redact_text(actor),
            entity_type,
            entity_id,
            action,
            safe_before,
            safe_after,
            safe_note,
        ),
    )
    _LOGGER.info(
        "audit_recorded",
        extra={
            "event": "audit_recorded",
            "actor": actor,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "action": action,
            "sim_ts": s_ts,
        },
    )
    return int(cur.lastrowid)


def _row_to_case(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "case_id": str(row["case_id"]),
        "dma_id": str(row["dma_id"]),
        "wo_id": row["wo_id"],
        "status": str(row["status"]),
        "owner_crew_id": row["owner_crew_id"],
        "assignee_role": row["assignee_role"],
        "created_at": str(row["created_at"]),
        "updated_at": str(row["updated_at"]),
        "sim_ts": str(row["sim_ts"]),
        "pattern": row["pattern"],
        "next_step": row["next_step"],
        "rank_at_open": row["rank_at_open"],
        "resolution_code": row["resolution_code"],
        "notes": row["notes"],
    }


def _next_case_id(conn: sqlite3.Connection) -> str:
    cnt = int(conn.execute("SELECT COUNT(*) FROM cases").fetchone()[0]) + 1
    return f"CASE-{cnt:04d}"


def create_case(
    conn: sqlite3.Connection,
    dma_id: str,
    actor: str = "coordinator",
    wo_id: str | None = None,
    pattern: str | None = None,
    next_step: str | None = None,
    rank_at_open: int | None = None,
    notes: str | None = None,
) -> dict[str, Any]:
    """Open a new human-owned investigation case for a DMA."""
    dma = conn.execute(
        "SELECT dma_id FROM dma_master WHERE dma_id = ?", (dma_id,)
    ).fetchone()
    if dma is None:
        raise CaseNotFoundError(f"Unknown dma_id: {dma_id}")

    linked_wo = wo_id
    assignee_role = None
    if linked_wo is None:
        wo_row = conn.execute(
            """
            SELECT wo_id, assignee_role FROM work_orders
            WHERE dma_id = ? AND status != 'closed'
            ORDER BY opened_at ASC LIMIT 1
            """,
            (dma_id,),
        ).fetchone()
        if wo_row is not None:
            linked_wo = str(wo_row["wo_id"])
            assignee_role = wo_row["assignee_role"]
    else:
        wo_row = conn.execute(
            "SELECT wo_id, assignee_role FROM work_orders WHERE wo_id = ?",
            (linked_wo,),
        ).fetchone()
        if wo_row is not None:
            assignee_role = wo_row["assignee_role"]

    now = _utc_now()
    sim_ts = get_as_of(conn)
    case_id = _next_case_id(conn)

    conn.execute(
        """
        INSERT INTO cases(
            case_id, dma_id, wo_id, status, owner_crew_id, assignee_role,
            created_at, updated_at, sim_ts, pattern, next_step, rank_at_open,
            resolution_code, notes
        ) VALUES (?, ?, ?, 'new', NULL, ?, ?, ?, ?, ?, ?, ?, NULL, ?)
        """,
        (
            case_id,
            dma_id,
            linked_wo,
            assignee_role,
            now,
            now,
            sim_ts,
            pattern,
            next_step,
            rank_at_open,
            redact_text(notes) if notes else None,
        ),
    )
    created = get_case(conn, case_id)
    append_audit(
        conn,
        actor=actor,
        entity_type="case",
        entity_id=case_id,
        action="create",
        before=None,
        after=created,
        note=notes or f"Opened case for {dma_id}",
        sim_ts=sim_ts,
    )
    conn.commit()
    record_case_transition("create")
    return created


def list_cases(
    conn: sqlite3.Connection,
    status: str | None = None,
    dma_id: str | None = None,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if status:
        clauses.append("status = ?")
        params.append(status)
    if dma_id:
        clauses.append("dma_id = ?")
        params.append(dma_id)

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        f"SELECT * FROM cases {where} ORDER BY created_at DESC, case_id DESC",
        params,
    ).fetchall()
    return [_row_to_case(r) for r in rows]


def get_case(conn: sqlite3.Connection, case_id: str) -> dict[str, Any]:
    row = conn.execute(
        "SELECT * FROM cases WHERE case_id = ?", (case_id,)
    ).fetchone()
    if row is None:
        raise CaseNotFoundError(f"Case not found: {case_id}")
    return _row_to_case(row)


def _check_crew_capacity(
    conn: sqlite3.Connection,
    crew_id: str,
    exclude_case_id: str,
    as_of: str,
) -> tuple[sqlite3.Row, bool, str]:
    crew = conn.execute(
        "SELECT * FROM crews WHERE crew_id = ?", (crew_id,)
    ).fetchone()
    if crew is None:
        raise CaseNotFoundError(f"Crew not found: {crew_id}")

    as_of_dt = parse_utc(as_of)
    in_shift = parse_utc(str(crew["shift_start"])) <= as_of_dt <= parse_utc(str(crew["shift_end"]))
    status = str(crew["status"])
    if status != "available":
        return crew, False, f"Crew {crew_id} status is '{status}'"
    if not in_shift:
        return crew, False, f"Crew {crew_id} is outside active shift window at {as_of}"

    active_cnt = int(
        conn.execute(
            """
            SELECT COUNT(*) FROM cases
            WHERE owner_crew_id = ? AND status != 'closed' AND case_id != ?
            """,
            (crew_id, exclude_case_id),
        ).fetchone()[0]
    )
    max_jobs = int(crew["max_jobs_per_shift"])
    if active_cnt >= max_jobs:
        return (
            crew,
            False,
            f"Crew {crew_id} at shift capacity ({active_cnt}/{max_jobs} active cases)",
        )
    return crew, True, "ok"


def assign_case(
    conn: sqlite3.Connection,
    case_id: str,
    crew_id: str,
    actor: str = "coordinator",
    note: str | None = None,
    override_reason: str | None = None,
) -> dict[str, Any]:
    before = get_case(conn, case_id)
    if "assigned" not in ALLOWED_TRANSITIONS.get(before["status"], set()):
        raise CaseConflictError(
            f"Cannot assign case in status '{before['status']}'"
        )

    sim_ts = get_as_of(conn)
    crew, has_cap, cap_reason = _check_crew_capacity(conn, crew_id, case_id, sim_ts)
    if not has_cap and not (override_reason and override_reason.strip()):
        raise CaseConflictError(
            f"{cap_reason}; provide override_reason to confirm manual override"
        )

    now = _utc_now()
    combined_note = note or ""
    if not has_cap and override_reason:
        combined_note = f"[CAPACITY OVERRIDE: {override_reason.strip()}] {combined_note}".strip()

    conn.execute(
        """
        UPDATE cases
        SET status = 'assigned',
            owner_crew_id = ?,
            assignee_role = ?,
            updated_at = ?,
            sim_ts = ?,
            notes = COALESCE(?, notes)
        WHERE case_id = ?
        """,
        (
            crew_id,
            crew["assignee_role"] or before["assignee_role"],
            now,
            sim_ts,
            redact_text(combined_note) if combined_note else None,
            case_id,
        ),
    )

    if before["wo_id"]:
        conn.execute(
            """
            UPDATE work_orders
            SET status = CASE WHEN status = 'open' THEN 'assigned' ELSE status END,
                assignee_role = COALESCE(?, assignee_role),
                updated_at = ?
            WHERE wo_id = ?
            """,
            (crew["assignee_role"], now, before["wo_id"]),
        )

    after = get_case(conn, case_id)
    append_audit(
        conn,
        actor=actor,
        entity_type="case",
        entity_id=case_id,
        action="assign",
        before=before,
        after=after,
        note=combined_note or f"Assigned to {crew_id}",
        sim_ts=sim_ts,
    )
    bump_state_version(conn)
    conn.commit()
    record_case_transition("assign")
    return after


def transition_case(
    conn: sqlite3.Connection,
    case_id: str,
    action: str,
    actor: str = "coordinator",
    note: str | None = None,
    resolution_code: str | None = None,
) -> dict[str, Any]:
    action_to_status = {
        "acknowledge": "acknowledged",
        "investigate": "investigating",
        "escalate": "escalated",
        "close": "closed",
    }
    if action not in action_to_status:
        raise CaseError(f"Unsupported transition action: {action}")

    target_status = action_to_status[action]
    before = get_case(conn, case_id)
    if target_status not in ALLOWED_TRANSITIONS.get(before["status"], set()):
        raise CaseConflictError(
            f"Invalid transition '{action}' from status '{before['status']}'"
        )

    if action == "close" and not (resolution_code and resolution_code.strip()):
        raise CaseError("resolution_code is required to close a case")

    now = _utc_now()
    sim_ts = get_as_of(conn)
    safe_note = redact_text(note) if note else None

    conn.execute(
        """
        UPDATE cases
        SET status = ?,
            updated_at = ?,
            sim_ts = ?,
            resolution_code = COALESCE(?, resolution_code),
            notes = COALESCE(?, notes)
        WHERE case_id = ?
        """,
        (
            target_status,
            now,
            sim_ts,
            resolution_code.strip() if resolution_code else None,
            safe_note,
            case_id,
        ),
    )

    if before["wo_id"] and action in {"investigate", "escalate", "close"}:
        wo_status = {
            "investigate": "in_progress",
            "escalate": "escalated",
            "close": "closed",
        }[action]
        conn.execute(
            """
            UPDATE work_orders
            SET status = ?,
                closed_at = CASE WHEN ? = 'closed' THEN COALESCE(closed_at, ?) ELSE closed_at END,
                resolution_code = COALESCE(?, resolution_code),
                notes = COALESCE(?, notes),
                updated_at = ?
            WHERE wo_id = ?
            """,
            (
                wo_status,
                wo_status,
                sim_ts,
                resolution_code.strip() if resolution_code else None,
                safe_note,
                now,
                before["wo_id"],
            ),
        )

    after = get_case(conn, case_id)
    append_audit(
        conn,
        actor=actor,
        entity_type="case",
        entity_id=case_id,
        action=action,
        before=before,
        after=after,
        note=safe_note or f"Case transitioned to {target_status}",
        sim_ts=sim_ts,
    )
    bump_state_version(conn)
    conn.commit()
    record_case_transition(action)
    return after


def get_audit_log(
    conn: sqlite3.Connection,
    entity_id: str | None = None,
    limit: int = 200,
) -> list[dict[str, Any]]:
    if entity_id:
        rows = conn.execute(
            """
            SELECT * FROM audit_log
            WHERE entity_id = ?
            ORDER BY id DESC LIMIT ?
            """,
            (entity_id, limit),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()

    result: list[dict[str, Any]] = []
    for r in rows:
        result.append(
            {
                "id": int(r["id"]),
                "ts": str(r["ts"]),
                "sim_ts": r["sim_ts"],
                "actor": str(r["actor"]),
                "entity_type": str(r["entity_type"]),
                "entity_id": str(r["entity_id"]),
                "action": str(r["action"]),
                "before": json.loads(r["before_json"]) if r["before_json"] else None,
                "after": json.loads(r["after_json"]) if r["after_json"] else None,
                "note": r["note"],
            }
        )
    return result


def export_audit_csv(conn: sqlite3.Connection) -> str:
    entries = list(reversed(get_audit_log(conn, limit=5000)))
    buf = io.StringIO()
    writer = csv.DictWriter(
        buf,
        fieldnames=[
            "id",
            "ts",
            "sim_ts",
            "actor",
            "entity_type",
            "entity_id",
            "action",
            "note",
            "before_json",
            "after_json",
        ],
    )
    writer.writeheader()
    for e in entries:
        writer.writerow(
            {
                "id": e["id"],
                "ts": e["ts"],
                "sim_ts": e["sim_ts"] or "",
                "actor": e["actor"],
                "entity_type": e["entity_type"],
                "entity_id": e["entity_id"],
                "action": e["action"],
                "note": e["note"] or "",
                "before_json": json.dumps(e["before"], ensure_ascii=False)
                if e["before"] is not None
                else "",
                "after_json": json.dumps(e["after"], ensure_ascii=False)
                if e["after"] is not None
                else "",
            }
        )
    return buf.getvalue()
