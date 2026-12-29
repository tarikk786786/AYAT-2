"""Single-writer SQLite WAL persistence for AYAT."""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

from ayat.core.contracts import OutcomeStatus, TaskRecord, TaskStatus, utc_now_iso

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS turns (
    turn_id TEXT PRIMARY KEY,
    command_id TEXT NOT NULL UNIQUE,
    session_id TEXT NOT NULL,
    source TEXT NOT NULL,
    text TEXT NOT NULL,
    status TEXT NOT NULL,
    message TEXT NOT NULL,
    created_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    task_id TEXT PRIMARY KEY,
    command_id TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    status TEXT NOT NULL,
    due_at_utc TEXT NOT NULL,
    created_at_utc TEXT NOT NULL,
    updated_at_utc TEXT NOT NULL,
    result_summary TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);
"""


class StoreError(RuntimeError):
    """Raised when durable persistence fails."""


class AyatStore:
    """Thread-safe single-writer SQLite WAL store."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._lock = threading.RLock()
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self._db_path), check_same_thread=False, timeout=10.0)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute("PRAGMA synchronous=NORMAL;")
            self._conn.execute("PRAGMA foreign_keys=ON;")
            self._conn.executescript(_SCHEMA_SQL)
            self._conn.commit()

    def close(self) -> None:
        """Close the database connection cleanly."""
        with self._lock:
            self._conn.close()

    def record_turn(
        self,
        *,
        turn_id: str,
        command_id: str,
        session_id: str,
        source: str,
        text: str,
        status: OutcomeStatus,
        message: str,
    ) -> None:
        """Persist a turn record idempotently by command_id."""
        with self._lock:
            try:
                self._conn.execute(
                    """
                    INSERT OR IGNORE INTO turns
                    (turn_id, command_id, session_id, source, text, status, message, created_at_utc)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (turn_id, command_id, session_id, source, text, str(status), message, utc_now_iso()),
                )
                self._conn.commit()
            except sqlite3.Error as exc:
                self._conn.rollback()
                raise StoreError(f"Failed to record turn: {exc}") from exc

    def create_task_idempotent(
        self,
        *,
        task_id: str,
        command_id: str,
        kind: str,
        title: str,
        due_at_utc: str,
    ) -> tuple[TaskRecord, bool]:
        """Insert a task or return the existing task if command_id was already recorded."""
        with self._lock:
            try:
                existing = self._conn.execute(
                    "SELECT * FROM tasks WHERE command_id = ?",
                    (command_id,),
                ).fetchone()
                if existing is not None:
                    return self._row_to_task(existing), True

                now = utc_now_iso()
                self._conn.execute(
                    """
                    INSERT INTO tasks
                    (task_id, command_id, kind, title, status, due_at_utc, created_at_utc, updated_at_utc, result_summary)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, '')
                    """,
                    (task_id, command_id, kind, title, str(TaskStatus.QUEUED), due_at_utc, now, now),
                )
                self._conn.commit()
                row = self._conn.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
                assert row is not None
                return self._row_to_task(row), False
            except sqlite3.Error as exc:
                self._conn.rollback()
                raise StoreError(f"Failed to persist task: {exc}") from exc

    def update_task_status(
        self,
        task_id: str,
        status: TaskStatus,
        *,
        result_summary: str = "",
    ) -> TaskRecord | None:
        """Update task status and return the updated record."""
        with self._lock:
            try:
                now = utc_now_iso()
                self._conn.execute(
                    """
                    UPDATE tasks
                    SET status = ?, updated_at_utc = ?, result_summary = ?
                    WHERE task_id = ?
                    """,
                    (str(status), now, result_summary, task_id),
                )
                self._conn.commit()
                row = self._conn.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
                return self._row_to_task(row) if row is not None else None
            except sqlite3.Error as exc:
                self._conn.rollback()
                raise StoreError(f"Failed to update task {task_id}: {exc}") from exc

    def get_task(self, task_id: str) -> TaskRecord | None:
        """Fetch a single task by ID."""
        with self._lock:
            row = self._conn.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
            return self._row_to_task(row) if row is not None else None

    def list_tasks(self, *, limit: int = 50) -> list[TaskRecord]:
        """List recent tasks newest-first."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM tasks ORDER BY created_at_utc DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [self._row_to_task(r) for r in rows]

    def list_pending_tasks(self) -> list[TaskRecord]:
        """List tasks that have not reached a terminal state."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM tasks WHERE status IN (?, ?) ORDER BY due_at_utc ASC",
                (str(TaskStatus.QUEUED), str(TaskStatus.RUNNING)),
            ).fetchall()
            return [self._row_to_task(r) for r in rows]

    @staticmethod
    def _row_to_task(row: sqlite3.Row) -> TaskRecord:
        return TaskRecord(
            task_id=row["task_id"],
            command_id=row["command_id"],
            kind=row["kind"],
            title=row["title"],
            status=TaskStatus(row["status"]),
            due_at_utc=row["due_at_utc"],
            created_at_utc=row["created_at_utc"],
            updated_at_utc=row["updated_at_utc"],
            result_summary=row["result_summary"],
        )
