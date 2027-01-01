"""Every actual Hub section independently receives navigation/layout/scroll/revisit QA."""
import os
from unittest.mock import patch

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PyQt6")
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLabel, QLineEdit, QPushButton, QScrollArea, QTextEdit

from gui.ayat_hub import AyatControlCenter, SECTIONS
from gui.workspaces import WORKSPACES


@pytest.fixture
def hub():
    app = QApplication.instance() or QApplication([])
    # No live accounts, mic or provider calls in navigation tests.
    with patch.object(AyatControlCenter, "_run_async"):
        widget = AyatControlCenter()
        widget.show()
        app.processEvents()
        yield app, widget
        widget.close()
        widget.deleteLater()
        app.processEvents()


@pytest.mark.parametrize("index", range(18), ids=[f"section-{i+1:02d}" for i in range(18)])
def test_section_navigation_layout_and_revisit(hub, index):
    app, widget = hub
    workspace = next(name for name, rows in WORKSPACES if index in rows)
    title = SECTIONS[index].split(". ", 1)[-1]
    widget.select_workspace(workspace)
    assert not widget._nav.item(index).isHidden()
    widget._section_search.setText(title)
    app.processEvents()
    assert [i for i in range(18) if not widget._nav.item(i).isHidden()] == [index]
    item = widget._nav.item(index)
    widget._nav.scrollToItem(item)
    QTest.mouseClick(widget._nav.viewport(), Qt.MouseButton.LeftButton,
                     pos=widget._nav.visualItemRect(item).center())
    app.processEvents()
    assert widget._stack.currentIndex() == index
    page = widget._stack.widget(index)
    assert isinstance(page, QScrollArea) and page.widget() is not None
    assert index not in widget._failed_tabs
    controls = page.widget().findChildren(QPushButton)
    assert controls, f"{title} has no actionable controls"
    for width, height in ((820, 580), (1280, 720)):
        widget.resize(width, height)
        app.processEvents()
        assert page.isVisible() and page.viewport().width() > 100 and page.viewport().height() > 100
        # Every section must remain scrollable, with an actual button reachable
        # near both ends of the content rather than only rendering a title.
        for button in (controls[0], controls[-1]):
            page.ensureWidgetVisible(button, 5, 5)
            app.processEvents()
            center = button.mapTo(page.viewport(), button.rect().center())
            assert page.viewport().rect().contains(center), f"{title}: {button.text()} unreachable at {width}"
            assert button.height() >= 24
        scroll = page.verticalScrollBar()
        scroll.setValue(scroll.maximum())
        assert scroll.value() == scroll.maximum()
        scroll.setValue(0)
        assert scroll.value() == 0
    widget._section_search.setText("no matching section fixture")
    assert widget._no_sections.isVisible() and not widget._stack.isVisible()
    widget._section_search.clear()
    app.processEvents()
    widget._nav.setCurrentRow(index)
    assert widget._stack.widget(index) is page and widget._stack.currentIndex() == index


def test_calendar_routine_refresh_reads_actual_engine(tmp_path, monkeypatch):
    from core.routines import desktop
    from core.routines.engine import RoutineEngine

    app = QApplication.instance() or QApplication([])
    engine = RoutineEngine(tmp_path / "routines.json", None, autostart=False)
    engine.add(name="Fixture calendar task", kind="say", text="test reminder",
               trigger={"type": "idle", "minutes": 15, "cooldown": 20})
    monkeypatch.setattr(desktop, "engine", lambda: engine)
    monkeypatch.setattr("actions.background_monitor.list_monitors", lambda: [])
    widget = AyatControlCenter()
    widget.show()
    try:
        widget._nav.setCurrentRow(6)
        page = widget._stack.widget(6)
        out = page.findChild(QTextEdit)
        # Real background-worker completion and Qt display, no synthetic engine API.
        deadline = __import__("time").monotonic() + 3
        while widget._jobs and __import__("time").monotonic() < deadline:
            app.processEvents()
            QTest.qWait(10)
        assert not widget._jobs
        assert "Fixture calendar task" in out.toPlainText()
        assert "LOADED" in out.toPlainText()
    finally:
        widget.close()
        widget.deleteLater()
        app.processEvents()


def test_social_draft_denial_keeps_unsaved_input(monkeypatch):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr("core.social_intelligence.list_drafts", lambda: [])
    monkeypatch.setattr("core.social_intelligence.add_draft", lambda *_: {"ok": False, "error": "Blocked fixture"})
    widget = AyatControlCenter()
    try:
        widget._nav.setCurrentRow(9)
        page = widget._stack.widget(9)
        body = next(c for c in page.findChildren(QLineEdit) if c.placeholderText() == "Draft post text...")
        body.setText("Unsaved fixture")
        next(b for b in page.findChildren(QPushButton) if b.text() == "SAVE DRAFT").click()
        assert body.text() == "Unsaved fixture"
        assert "Blocked fixture" in page.findChild(QTextEdit).toPlainText()
    finally:
        widget.close()
        widget.deleteLater()
        app.processEvents()

@pytest.mark.parametrize("index", range(18), ids=[f"section-{i+1:02d}" for i in range(18)])
def test_section_failure_and_retry(hub, index, caplog):
    app, widget = hub
    original = widget._tab_builders[index]
    attempts = []

    def build():
        attempts.append(index)
        if len(attempts) == 1:
            raise RuntimeError("fixture-secret-not-for-ui")
        return original()

    widget._tab_builders[index] = build
    widget.select_workspace(None)
    widget._nav.setCurrentRow(index)
    if index not in widget._failed_tabs:
        widget._retry_tab(index)
    app.processEvents()
    failed = widget._stack.widget(index)
    assert index in widget._failed_tabs
    assert widget._stack.currentIndex() == index
    message = " ".join(label.text() for label in failed.findChildren(QLabel))
    assert "could not be loaded" in message
    assert "fixture-secret-not-for-ui" not in message + caplog.text
    button = next(b for b in failed.findChildren(QPushButton) if b.text() == "RETRY SECTION")
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    app.processEvents()
    recovered = widget._stack.widget(index)
    assert recovered is not failed and index not in widget._failed_tabs
    assert attempts == [index, index]
    assert widget._stack.count() == 18
    assert recovered.findChildren(QPushButton)
    widget._nav.setCurrentRow((index + 1) % 18)
    widget._nav.setCurrentRow(index)
    assert widget._stack.widget(index) is recovered


def test_real_worker_error_redaction_and_retry(caplog):
    import time
    app = QApplication.instance() or QApplication([])
    widget = AyatControlCenter()
    out = QTextEdit(widget)

    def wait_for_worker():
        deadline = time.monotonic() + 4
        while widget._jobs and time.monotonic() < deadline:
            app.processEvents()
            QTest.qWait(10)
        assert not widget._jobs and not widget._inflight

    def fail():
        raise RuntimeError("fixture-secret-worker")

    try:
        widget._run_async(out, fail)
        wait_for_worker()
        assert "Please retry" in out.toPlainText()
        assert "fixture-secret-worker" not in out.toPlainText() + caplog.text
        widget._run_async(out, lambda: "Recovered fixture")
        wait_for_worker()
        assert "Recovered fixture" in out.toPlainText()
    finally:
        widget.close()
        widget.deleteLater()
        app.processEvents()
