"""Authoritative runtime controller for AYAT."""

from __future__ import annotations

import re
import threading
from collections.abc import Callable
from pathlib import Path

from ayat.core.contracts import (
    CommandReceipt,
    CommandRequest,
    OutcomeStatus,
    RuntimeEvent,
    TaskRecord,
)
from ayat.core.policy import PolicyEngine
from ayat.core.store import AyatStore, StoreError
from ayat.tasks.scheduler import TaskScheduler, parse_timer_seconds

_CANCEL_ID_RE = re.compile(r"\bcancel(?:\s+timer|\s+task)?\s+(task_[a-f0-9]+)\b", re.IGNORECASE)


class AyatController:
    """Single authority for turns, permissions, tasks, cancellation, and events."""

    def __init__(self, db_path: Path) -> None:
        self._store = AyatStore(db_path)
        self._policy = PolicyEngine()
        self._scheduler = TaskScheduler(self._store, self._handle_task_completed)
        self._listeners_lock = threading.RLock()
        self._listeners: list[Callable[[RuntimeEvent], None]] = []
        self._started = False

    def start(self) -> list[TaskRecord]:
        """Recover pending durable tasks and mark runtime active."""
        if self._started:
            return []
        self._started = True
        recovered = self._scheduler.recover_pending()
        self._emit(
            RuntimeEvent(
                event_type="runtime.started",
                payload={"recovered_tasks": len(recovered)},
            )
        )
        return recovered

    def subscribe(self, listener: Callable[[RuntimeEvent], None]) -> None:
        """Register an event listener."""
        with self._listeners_lock:
            if listener not in self._listeners:
                self._listeners.append(listener)

    def unsubscribe(self, listener: Callable[[RuntimeEvent], None]) -> None:
        """Unregister an event listener."""
        with self._listeners_lock:
            if listener in self._listeners:
                self._listeners.remove(listener)

    def submit_command(self, request: CommandRequest) -> CommandReceipt:
        """Validate, authorize, execute, and persist a command."""
        decision = self._policy.check_command(request)
        if not decision.allowed:
            return CommandReceipt(
                turn_id=request.turn_id,
                command_id=request.command_id,
                status=OutcomeStatus.DENIED,
                message=decision.reason,
            )

        text = request.text.strip()
        try:
            duration = parse_timer_seconds(text)
            if duration is not None:
                return self._handle_timer_command(request, duration)

            cancel_match = _CANCEL_ID_RE.search(text)
            if cancel_match:
                return self._handle_cancel_command(request, cancel_match.group(1))

            if text.lower() in {"list tasks", "tasks", "status"}:
                tasks = self._store.list_tasks(limit=20)
                msg = f"{len(tasks)} task(s) recorded."
                self._store.record_turn(
                    turn_id=request.turn_id,
                    command_id=request.command_id,
                    session_id=request.session_id,
                    source=request.source,
                    text=text,
                    status=OutcomeStatus.SUCCESS,
                    message=msg,
                )
                return CommandReceipt(
                    turn_id=request.turn_id,
                    command_id=request.command_id,
                    status=OutcomeStatus.SUCCESS,
                    message=msg,
                )

            msg = "Offline deterministic mode: try 'Set a timer for 10 seconds' or 'list tasks'."
            self._store.record_turn(
                turn_id=request.turn_id,
                command_id=request.command_id,
                session_id=request.session_id,
                source=request.source,
                text=text,
                status=OutcomeStatus.DEGRADED,
                message=msg,
            )
            return CommandReceipt(
                turn_id=request.turn_id,
                command_id=request.command_id,
                status=OutcomeStatus.DEGRADED,
                message=msg,
            )
        except ValueError as exc:
            return self._fail_receipt(request, OutcomeStatus.FAILED, str(exc))
        except StoreError as exc:
            return self._fail_receipt(request, OutcomeStatus.FAILED, f"Persistence error: {exc}")

    def cancel_task(self, task_id: str) -> TaskRecord | None:
        """Cancel a specific task by ID and notify listeners."""
        updated = self._scheduler.cancel(task_id)
        if updated is not None:
            self._emit(
                RuntimeEvent(
                    event_type="task.cancelled",
                    task_id=updated.task_id,
                    status=OutcomeStatus.CANCELLED,
                    payload={"title": updated.title, "due_at_utc": updated.due_at_utc},
                )
            )
        return updated

    def list_tasks(self, *, limit: int = 50) -> list[TaskRecord]:
        """Read back stored tasks from SQLite WAL."""
        return self._store.list_tasks(limit=limit)

    def get_task(self, task_id: str) -> TaskRecord | None:
        """Read back a single task by ID."""
        return self._store.get_task(task_id)

    def shutdown(self) -> None:
        """Stop scheduler timers, emit shutdown event, and close store."""
        self._scheduler.shutdown()
        self._emit(RuntimeEvent(event_type="runtime.stopped"))
        self._store.close()

    def _handle_timer_command(self, request: CommandRequest, duration: float) -> CommandReceipt:
        task, deduplicated = self._scheduler.schedule_timer(
            command_id=request.command_id,
            duration_seconds=duration,
        )
        msg = (
            f"Duplicate command ignored; existing task {task.task_id} due at {task.due_at_utc}."
            if deduplicated
            else f"Timer {task.task_id} set for {duration:g}s (due {task.due_at_utc})."
        )
        self._store.record_turn(
            turn_id=request.turn_id,
            command_id=request.command_id,
            session_id=request.session_id,
            source=request.source,
            text=request.text.strip(),
            status=OutcomeStatus.SUCCESS,
            message=msg,
        )
        self._emit(
            RuntimeEvent(
                event_type="task.created",
                turn_id=request.turn_id,
                task_id=task.task_id,
                payload={"title": task.title, "due_at_utc": task.due_at_utc, "deduplicated": deduplicated},
            )
        )
        return CommandReceipt(
            turn_id=request.turn_id,
            command_id=request.command_id,
            status=OutcomeStatus.SUCCESS,
            message=msg,
            task=task,
            deduplicated=deduplicated,
        )

    def _handle_cancel_command(self, request: CommandRequest, task_id: str) -> CommandReceipt:
        task = self.cancel_task(task_id)
        if task is None:
            return self._fail_receipt(request, OutcomeStatus.FAILED, f"Task {task_id} not found.")
        msg = f"Cancelled {task.task_id} ({task.title})."
        self._store.record_turn(
            turn_id=request.turn_id,
            command_id=request.command_id,
            session_id=request.session_id,
            source=request.source,
            text=request.text.strip(),
            status=OutcomeStatus.CANCELLED,
            message=msg,
        )
        return CommandReceipt(
            turn_id=request.turn_id,
            command_id=request.command_id,
            status=OutcomeStatus.CANCELLED,
            message=msg,
            task=task,
        )

    def _handle_task_completed(self, task: TaskRecord) -> None:
        self._emit(
            RuntimeEvent(
                event_type="task.completed",
                task_id=task.task_id,
                status=OutcomeStatus.SUCCESS,
                payload={"title": task.title, "due_at_utc": task.due_at_utc, "result_summary": task.result_summary},
            )
        )

    def _fail_receipt(self, request: CommandRequest, status: OutcomeStatus, message: str) -> CommandReceipt:
        self._emit(
            RuntimeEvent(
                event_type="turn.failed",
                turn_id=request.turn_id,
                status=status,
                payload={"message": message},
            )
        )
        return CommandReceipt(
            turn_id=request.turn_id,
            command_id=request.command_id,
            status=status,
            message=message,
        )

    def _emit(self, event: RuntimeEvent) -> None:
        with self._listeners_lock:
            listeners = list(self._listeners)
        for listener in listeners:
            listener(event)
