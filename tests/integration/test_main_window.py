"""Integration tests for the native PySide6 MainWindow."""

from __future__ import annotations

from pathlib import Path

from ayat.core.controller import AyatController
from ayat.ui.main_window import MainWindow


def test_main_window_submits_timer_and_displays_task(qtbot, tmp_path: Path) -> None:
    controller = AyatController(tmp_path / "ayat_ui.sqlite")
    controller.start()
    window = MainWindow(controller)
    qtbot.addWidget(window)

    window.command_input.setText("Set a timer for 10 seconds")
    window.submit_current_input()

    assert "Timer" in window.transcript_log.toPlainText()
    assert window.task_drawer_list.count() == 1
    assert "Timer (10s)" in window.task_drawer_list.item(0).text()

    window.close()
