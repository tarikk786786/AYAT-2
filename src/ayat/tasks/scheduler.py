"""Deterministic command parsing and durable task scheduler for AYAT."""

from __future__ import annotations

import re
import threading
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

from ayat.core.contracts import TaskRecord, TaskStatus, new_id
from ayat.core.store import AyatStore

_TIMER_RE = re.compile(
    r"(?:set\s+(?:a\s+)?timer\s+(?:for\s+)?|timer\s+)(\d+(?:\.\d+)?)\s*(seconds?|secs?|s|minutes?|mins?|m|hours?|hrs?|h)\b",
    re.IGNORECASE,
)

_UNIT_SECONDS = {
    "s": 1.0,
    "sec": 1.0,
    "secs": 1.0,
    "second": 1.0,
    "seconds": 1.0,
    "m": 60.0,
    "min": 60.0,
    "mins": 60.0,
    "minute": 60.0,
    "minutes": 60.0,
    "h": 3600.0,
    "hr": 3600.0,
    "hrs": 3600.0,
    "hour": 3600.0,
    "hours": 3600.0,
}

MAX_TIMER_SECONDS = 86400.0


def parse_timer_seconds(text: str) -> float | None:
    """Extract timer duration in seconds from a deterministic command string."""
    match = _TIMER_RE.search(text.strip())
    if not match:
        return None
    value = float(match.group(1))
    unit = match.group(2).lower()
    return value * _UNIT_SECONDS[unit]


class TaskScheduler:
    """Lifecycle-managed scheduler backed by AyatStore."""

    def __init__(
        self,
        store: AyatStore,
        on_task_completed: Callable[[TaskRecord], None],
    ) -> None:
        self._store = store
        self._on_task_completed = on_task_completed
        self._lock = threading.RLock()
        self._timers: dict[str, threading.Timer] = {}
        self._stopped = False

    def schedule_timer(self, *, command_id: str, duration_seconds: float) -> tuple[TaskRecord, bool]:
        """Persist and arm a timer task idempotently by command_id."""
        if duration_seconds <= 0 or duration_seconds > MAX_TIMER_SECONDS:
            raise ValueError(f"Timer duration must be between 0 and {int(MAX_TIMER_SECONDS)} seconds.")

        due_dt = datetime.now(timezone.utc) + timedelta(seconds=duration_seconds)
        task_id = new_id("task")
        title = f"Timer ({duration_seconds:g}s)"
        task, deduplicated = self._store.create_task_idempotent(
            task_id=task_id,
            command_id=command_id,
            kind="timer",
            title=title,
            due_at_utc=due_dt.isoformat(),
        )
        if not deduplicated and task.status in (TaskStatus.QUEUED, TaskStatus.RUNNING):
            self._arm_timer(task.task_id, duration_seconds)
        return task, deduplicated

    def recover_pending(self) -> list[TaskRecord]:
        """Re-arm any pending timer tasks persisted before restart."""
        pending = self._store.list_pending_tasks()
        now = datetime.now(timezone.utc)
        for task in pending:
            if task.kind != "timer":
                continue
            due_dt = datetime.fromisoformat(task.due_at_utc)
            delay = max(0.05, (due_dt - now).total_seconds())
            self._arm_timer(task.task_id, delay)
        return pending

    def cancel(self, task_id: str) -> TaskRecord | None:
        """Cancel an armed timer and mark it cancelled in the store."""
        with self._lock:
            timer = self._timers.pop(task_id, None)
            if timer is not None:
                timer.cancel()
        existing = self._store.get_task(task_id)
        if existing is None:
            return None
        if existing.status in (TaskStatus.COMPLETED, TaskStatus.CANCELLED, TaskStatus.FAILED):
            return existing
        return self._store.update_task_status(
            task_id,
            TaskStatus.CANCELLED,
            result_summary="Cancelled by user.",
        )

    def shutdown(self) -> None:
        """Cancel all in-memory timers cleanly without altering persisted pending tasks."""
        with self._lock:
            self._stopped = True
            for timer in self._timers.values():
                timer.cancel()
            self._timers.clear()

    def _arm_timer(self, task_id: str, delay_seconds: float) -> None:
        with self._lock:
            if self._stopped or task_id in self._timers:
                return
            timer = threading.Timer(delay_seconds, self._fire_timer, args=(task_id,))
            timer.daemon = True
            self._timers[task_id] = timer
            timer.start()

    def _fire_timer(self, task_id: str) -> None:
        with self._lock:
            self._timers.pop(task_id, None)
            if self._stopped:
                return
        current = self._store.get_task(task_id)
        if current is None or current.status != TaskStatus.QUEUED:
            return
        updated = self._store.update_task_status(
            task_id,
            TaskStatus.COMPLETED,
            result_summary=f"Completed at {datetime.now(timezone.utc).isoformat()}",
        )
        if updated is not None:
            self._on_task_completed(updated)
