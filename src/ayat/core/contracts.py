"""Typed command, task, receipt, and event contracts for AYAT."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any
from uuid import uuid4


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


def new_id(prefix: str = "") -> str:
    """Generate a unique identifier with an optional prefix."""
    token = uuid4().hex[:12]
    return f"{prefix}_{token}" if prefix else token


class OutcomeStatus(StrEnum):
    """Distinct execution outcome states; never default to success."""

    SUCCESS = "success"
    FAILED = "failed"
    CANCELLED = "cancelled"
    DENIED = "denied"
    UNAVAILABLE = "unavailable"
    DEGRADED = "degraded"
    TIMEOUT = "timeout"


class TaskStatus(StrEnum):
    """Durable task lifecycle states."""

    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass(frozen=True, slots=True)
class CommandRequest:
    """Normalized turn request entering the authoritative controller."""

    text: str
    source: str = "ui_text"
    session_id: str = "default"
    command_id: str = field(default_factory=lambda: new_id("cmd"))
    turn_id: str = field(default_factory=lambda: new_id("turn"))
    require_free: bool = True


@dataclass(frozen=True, slots=True)
class TaskRecord:
    """Durable task record persisted in SQLite WAL."""

    task_id: str
    command_id: str
    kind: str
    title: str
    status: TaskStatus
    due_at_utc: str
    created_at_utc: str
    updated_at_utc: str
    result_summary: str = ""


@dataclass(frozen=True, slots=True)
class CommandReceipt:
    """Verifiable outcome returned by the controller for a command."""

    turn_id: str
    command_id: str
    status: OutcomeStatus
    message: str
    task: TaskRecord | None = None
    deduplicated: bool = False


@dataclass(frozen=True, slots=True)
class RuntimeEvent:
    """Typed event emitted on the single controller event stream."""

    event_type: str
    turn_id: str = ""
    task_id: str = ""
    status: OutcomeStatus = OutcomeStatus.SUCCESS
    payload: dict[str, Any] = field(default_factory=dict)
    event_id: str = field(default_factory=lambda: new_id("evt"))
    timestamp_utc: str = field(default_factory=utc_now_iso)
