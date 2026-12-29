"""Unit and persistence tests for AyatController, TaskScheduler, and AyatStore."""

from __future__ import annotations

import threading
from pathlib import Path

from ayat.core.contracts import CommandRequest, OutcomeStatus, RuntimeEvent, TaskStatus
from ayat.core.controller import AyatController
from ayat.core.policy import PolicyEngine
from ayat.core.store import StoreError


def test_timer_set_and_completes(tmp_path: Path) -> None:
    db_path = tmp_path / "ayat.sqlite"
    controller = AyatController(db_path)
    completed = threading.Event()
    events: list[RuntimeEvent] = []

    def _on_event(evt: RuntimeEvent) -> None:
        events.append(evt)
        if evt.event_type == "task.completed":
            completed.set()

    controller.subscribe(_on_event)
    controller.start()

    receipt = controller.submit_command(CommandRequest(text="Set a timer for 0.15 seconds"))
    assert receipt.status == OutcomeStatus.SUCCESS
    assert receipt.task is not None
    task_id = receipt.task.task_id

    assert completed.wait(timeout=2.0), "Expected task.completed event"
    stored = controller.get_task(task_id)
    assert stored is not None
    assert stored.status == TaskStatus.COMPLETED
    assert any(e.event_type == "task.created" and e.task_id == task_id for e in events)
    controller.shutdown()


def test_timer_cancellation_never_fires(tmp_path: Path) -> None:
    db_path = tmp_path / "ayat.sqlite"
    controller = AyatController(db_path)
    fired = threading.Event()
    controller.subscribe(lambda e: fired.set() if e.event_type == "task.completed" else None)
    controller.start()

    receipt = controller.submit_command(CommandRequest(text="Set a timer for 0.3 seconds"))
    assert receipt.task is not None
    task_id = receipt.task.task_id

    cancel_receipt = controller.submit_command(CommandRequest(text=f"cancel timer {task_id}"))
    assert cancel_receipt.status == OutcomeStatus.CANCELLED

    assert not fired.wait(timeout=0.5), "Cancelled timer should never fire"
    stored = controller.get_task(task_id)
    assert stored is not None
    assert stored.status == TaskStatus.CANCELLED
    controller.shutdown()


def test_restart_recovers_pending_timer_once(tmp_path: Path) -> None:
    db_path = tmp_path / "ayat.sqlite"
    c1 = AyatController(db_path)
    c1.start()
    receipt = c1.submit_command(CommandRequest(text="Set a timer for 0.2 seconds"))
    assert receipt.task is not None
    task_id = receipt.task.task_id
    c1.shutdown()

    c2 = AyatController(db_path)
    completions: list[str] = []
    done = threading.Event()

    def _on_evt(evt: RuntimeEvent) -> None:
        if evt.event_type == "task.completed":
            completions.append(evt.task_id)
            done.set()

    c2.subscribe(_on_evt)
    recovered = c2.start()
    assert any(t.task_id == task_id for t in recovered)
    assert done.wait(timeout=2.0)
    assert completions == [task_id]
    c2.shutdown()


def test_duplicate_command_id_is_idempotent(tmp_path: Path) -> None:
    db_path = tmp_path / "ayat.sqlite"
    controller = AyatController(db_path)
    controller.start()

    r1 = controller.submit_command(CommandRequest(text="Set a timer for 5 seconds", command_id="cmd_dup_1"))
    r2 = controller.submit_command(CommandRequest(text="Set a timer for 5 seconds", command_id="cmd_dup_1"))

    assert r1.status == OutcomeStatus.SUCCESS
    assert r2.status == OutcomeStatus.SUCCESS
    assert r2.deduplicated is True
    assert r1.task is not None and r2.task is not None
    assert r1.task.task_id == r2.task.task_id
    assert len(controller.list_tasks()) == 1
    controller.shutdown()


def test_failed_write_returns_failed_not_success(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "ayat.sqlite"
    controller = AyatController(db_path)
    controller.start()

    def _broken_create(*args, **kwargs):
        raise StoreError("disk full")

    monkeypatch.setattr(controller._store, "create_task_idempotent", _broken_create)
    receipt = controller.submit_command(CommandRequest(text="Set a timer for 5 seconds"))
    assert receipt.status == OutcomeStatus.FAILED
    assert "Persistence error" in receipt.message
    controller.shutdown()


def test_policy_denies_paid_escalation() -> None:
    policy = PolicyEngine()
    decision = policy.check_command(CommandRequest(text="hello", require_free=True), estimated_cost_inr=10.0)
    assert decision.allowed is False
