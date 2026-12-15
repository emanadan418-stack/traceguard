"""SQLite persistence layer for TraceGuard."""
from __future__ import annotations
import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_local = threading.local()


def _connect() -> sqlite3.Connection:
    # Import DB_PATH at call time so tests can monkeypatch it
    from traceguard.config import DB_PATH as _DB_PATH
    conn = sqlite3.connect(str(_DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def get_conn():
    if not hasattr(_local, "conn") or _local.conn is None:
        _local.conn = _connect()
    try:
        yield _local.conn
    except Exception:
        _local.conn.rollback()
        raise


def init_db() -> None:
    """Create all tables if they don't exist."""
    with get_conn() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS runs (
            id          TEXT PRIMARY KEY,
            task        TEXT NOT NULL,
            model       TEXT NOT NULL,
            status      TEXT NOT NULL DEFAULT 'pending',
            result      TEXT,
            error       TEXT,
            steps_taken INTEGER DEFAULT 0,
            created_at  TEXT NOT NULL,
            completed_at TEXT,
            duration_s  REAL,
            confidence  REAL
        );

        CREATE TABLE IF NOT EXISTS trace_events (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id     TEXT NOT NULL REFERENCES runs(id),
            seq        INTEGER NOT NULL,
            event_type TEXT NOT NULL,
            data       TEXT NOT NULL,
            ts         TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS approval_requests (
            id          TEXT PRIMARY KEY,
            run_id      TEXT NOT NULL REFERENCES runs(id),
            tool_name   TEXT NOT NULL,
            tool_args   TEXT NOT NULL,
            risk_level  TEXT NOT NULL,
            reason      TEXT NOT NULL,
            status      TEXT NOT NULL DEFAULT 'pending',
            decided_at  TEXT,
            created_at  TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS eval_results (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id          TEXT NOT NULL REFERENCES runs(id),
            task_id         TEXT NOT NULL,
            category        TEXT NOT NULL,
            expected_tools  TEXT NOT NULL,
            actual_tools    TEXT NOT NULL,
            success         INTEGER NOT NULL,
            tool_accuracy   REAL,
            steps_taken     INTEGER,
            duration_s      REAL,
            notes           TEXT,
            created_at      TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS settings_store (
            key   TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        """)
        conn.commit()
    # Migration: add confidence column if it doesn't exist (for existing DBs)
    with get_conn() as conn:
        existing = {row[1] for row in conn.execute("PRAGMA table_info(runs)")}
        if "confidence" not in existing:
            conn.execute("ALTER TABLE runs ADD COLUMN confidence REAL")
            conn.commit()


# ── Runs ────────────────────────────────────────────────────────────────────

def save_run(run: dict) -> None:
    with get_conn() as conn:
        conn.execute("""
            INSERT OR REPLACE INTO runs
            (id, task, model, status, result, error, steps_taken, created_at, completed_at, duration_s, confidence)
            VALUES (:id, :task, :model, :status, :result, :error, :steps_taken,
                    :created_at, :completed_at, :duration_s, :confidence)
        """, {**run, "confidence": run.get("confidence")})
        conn.commit()


def update_run(run_id: str, **fields) -> None:
    sets = ", ".join(f"{k}=?" for k in fields)
    values = list(fields.values()) + [run_id]
    with get_conn() as conn:
        conn.execute(f"UPDATE runs SET {sets} WHERE id=?", values)
        conn.commit()


def get_run(run_id: str) -> dict | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        return dict(row) if row else None


def list_runs(limit: int = 100, offset: int = 0) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM runs ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (limit, offset)
        ).fetchall()
        return [dict(r) for r in rows]


def count_runs(status: str | None = None) -> int:
    with get_conn() as conn:
        if status:
            return conn.execute(
                "SELECT COUNT(*) FROM runs WHERE status=?", (status,)
            ).fetchone()[0]
        return conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0]


# ── Trace Events ─────────────────────────────────────────────────────────────

def append_event(run_id: str, seq: int, event_type: str, data: dict) -> None:
    with get_conn() as conn:
        conn.execute("""
            INSERT INTO trace_events (run_id, seq, event_type, data, ts)
            VALUES (?, ?, ?, ?, ?)
        """, (run_id, seq, event_type, json.dumps(data), datetime.now(timezone.utc).isoformat()))
        conn.commit()


def get_trace(run_id: str) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM trace_events WHERE run_id=? ORDER BY seq",
            (run_id,)
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["data"] = json.loads(d["data"])
            result.append(d)
        return result


# ── Approval Requests ─────────────────────────────────────────────────────────

def save_approval(req: dict) -> None:
    with get_conn() as conn:
        conn.execute("""
            INSERT OR REPLACE INTO approval_requests
            (id, run_id, tool_name, tool_args, risk_level, reason, status, decided_at, created_at)
            VALUES (:id, :run_id, :tool_name, :tool_args, :risk_level, :reason,
                    :status, :decided_at, :created_at)
        """, req)
        conn.commit()


def update_approval(req_id: str, status: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "UPDATE approval_requests SET status=?, decided_at=? WHERE id=?",
            (status, datetime.now(timezone.utc).isoformat(), req_id)
        )
        conn.commit()


def get_pending_approvals() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM approval_requests WHERE status='pending' ORDER BY created_at"
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["tool_args"] = json.loads(d["tool_args"]) if isinstance(d["tool_args"], str) else d["tool_args"]
            result.append(d)
        return result


def get_approval(req_id: str) -> dict | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM approval_requests WHERE id=?", (req_id,)
        ).fetchone()
        if row:
            d = dict(row)
            d["tool_args"] = json.loads(d["tool_args"]) if isinstance(d["tool_args"], str) else d["tool_args"]
            return d
        return None


def get_approvals_for_run(run_id: str) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM approval_requests WHERE run_id=? ORDER BY created_at",
            (run_id,)
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["tool_args"] = json.loads(d["tool_args"]) if isinstance(d["tool_args"], str) else d["tool_args"]
            result.append(d)
        return result


# ── Eval Results ─────────────────────────────────────────────────────────────

def save_eval_result(result: dict) -> None:
    with get_conn() as conn:
        conn.execute("""
            INSERT INTO eval_results
            (run_id, task_id, category, expected_tools, actual_tools,
             success, tool_accuracy, steps_taken, duration_s, notes, created_at)
            VALUES (:run_id, :task_id, :category, :expected_tools, :actual_tools,
                    :success, :tool_accuracy, :steps_taken, :duration_s, :notes, :created_at)
        """, result)
        conn.commit()


def list_eval_results(limit: int = 500) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM eval_results ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]


def get_eval_summary() -> dict:
    with get_conn() as conn:
        total = conn.execute("SELECT COUNT(*) FROM eval_results").fetchone()[0]
        if total == 0:
            return {"total": 0, "success_rate": 0.0, "avg_steps": 0.0, "avg_duration": 0.0}
        success = conn.execute(
            "SELECT COUNT(*) FROM eval_results WHERE success=1"
        ).fetchone()[0]
        avg_steps = conn.execute(
            "SELECT AVG(steps_taken) FROM eval_results"
        ).fetchone()[0] or 0
        avg_dur = conn.execute(
            "SELECT AVG(duration_s) FROM eval_results"
        ).fetchone()[0] or 0
        avg_acc = conn.execute(
            "SELECT AVG(tool_accuracy) FROM eval_results"
        ).fetchone()[0] or 0
        return {
            "total": total,
            "success_rate": round(success / total, 3),
            "avg_steps": round(avg_steps, 1),
            "avg_duration": round(avg_dur, 1),
            "tool_accuracy": round(avg_acc, 3),
        }


# ── Settings Store ─────────────────────────────────────────────────────────

def get_setting(key: str, default: Any = None) -> Any:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT value FROM settings_store WHERE key=?", (key,)
        ).fetchone()
        if row:
            try:
                return json.loads(row[0])
            except Exception:
                return row[0]
        return default


def set_setting(key: str, value: Any) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO settings_store (key, value) VALUES (?, ?)",
            (key, json.dumps(value))
        )
        conn.commit()
