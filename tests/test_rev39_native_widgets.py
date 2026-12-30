"""Exercise real Qt controls, paint paths, queued logs and preview lifecycle."""
import io
from pathlib import Path
import threading

import pytest

pytest.importorskip("PyQt6")
from PIL import Image
from PyQt6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl
from PyQt6.QtGui import QDragEnterEvent, QDropEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QPushButton

from gui import widgets
from gui.look import LOOK


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def grab(widget, width=300, height=100):
    widget.resize(width, height)
    widget.show()
    QApplication.processEvents()
    image = widget.grab().toImage()
    assert not image.isNull() and image.width() >= widget.minimumWidth()
    return image


@pytest.mark.parametrize("pct,text", [(-1, "--"), (30, "30%"), (75, "75%"), (101, "100%")])
def test_metric_widgets_draw_clamped_values(app, pct, text):
    bar, ring = widgets.MetricBar("CPU"), widgets.RingGauge("RAM")
    try:
        for w in (bar, ring):
            w.set_value(pct, text)
            w.set_value(pct, text)  # unchanged fast path
            grab(w)
        assert bar._value == ring._v == max(0, min(100, pct))
    finally:
        bar.close()
        ring.close()


def test_sparkline_limits_recent_samples_and_renders(app):
    graph = widgets.Sparkline(samples=3)
    try:
        grab(graph)
        for value in (-2, 1, 2, 3, 4):
            graph.push(value)
        assert list(graph._vals) == [2.0, 3.0, 4.0]
        grab(graph)
    finally:
        graph.close()


def test_log_worker_queue_and_bounded_backlog(app):
    log = widgets.LogWidget()
    try:
        th = threading.Thread(target=lambda: log.append_log("AYAT: fixture response"))
        th.start()
        th.join()
        app.processEvents()
        log._flush_logs()
        assert "fixture response" in log.toPlainText()
        assert log._split("YOU: hello") == ("you", "YOU", "hello")
        assert log._split("ERR: failure") == ("err", "ERR", "failure")
        assert log._split("FILE: path") == ("file", "FILE", "path")
        assert log._split("QUIZ: question") == ("sys", "QUIZ", "question")
        assert log._split("unexpected error")[0] == "err"
        for n in range(260):
            log.append_log(f"SYS: pending {n}")
        assert len(log._queue) == 256 and log._dropped == 4
        while log._queue:
            log._flush_logs()
        assert "4 older pending log entries omitted" in log.toPlainText()
        assert "pending 259" in log.toPlainText()
        assert not log._tmr.isActive()
    finally:
        log._tmr.stop()
        log.close()


def mime(url):
    data = QMimeData()
    data.setUrls([url])
    return data


def drop(zone, data):
    event = QDropEvent(QPointF(20, 20), Qt.DropAction.CopyAction, data,
                       Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    zone.dropEvent(event)
    return event


def test_native_drop_rejects_remote_url_and_accepts_real_local_file(app, tmp_path):
    zone = widgets.FileDropZone()
    selected = []
    zone.file_selected.connect(selected.append)
    try:
        grab(zone, 300, 46)
        remote = mime(QUrl("https://fixture.invalid/file.txt"))
        enter = QDragEnterEvent(QPoint(5, 5), Qt.DropAction.CopyAction, remote,
                                Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        zone.dragEnterEvent(enter)
        assert not enter.isAccepted()
        assert not drop(zone, remote).isAccepted()
        assert zone.current_file() is None and selected == []
        p = tmp_path / "test.txt"
        p.write_text("fixture", encoding="utf-8")
        local = mime(QUrl.fromLocalFile(str(p)))
        enter = QDragEnterEvent(QPoint(5, 5), Qt.DropAction.CopyAction, local,
                                Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        zone.dragEnterEvent(enter)
        assert enter.isAccepted()
        grab(zone, 300, 46)
        assert drop(zone, local).isAccepted()
        assert Path(zone.current_file()) == p and [Path(value) for value in selected] == [p]
        grab(zone, 300, 46)
        QTest.mouseClick(zone._canvas, Qt.MouseButton.LeftButton, pos=QPoint(zone._canvas.width()-10, 20))
        assert zone.current_file() is None
    finally:
        zone._anim_tmr.stop()
        zone.close()


def test_folder_count_and_idle_animation(app, tmp_path):
    zone = widgets.FileDropZone()
    (tmp_path / "one.py").write_text("pass", encoding="utf-8")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules/skip.js").write_text("fixture", encoding="utf-8")
    try:
        assert widgets._count_files(tmp_path) == 1
        assert widgets._count_files(tmp_path, cap=1) == 1
        assert widgets._file_category(tmp_path) == "folder"
        zone._set_file(str(tmp_path))
        assert zone._folder_files == 1
        grab(zone, 300, 46)
        zone.clear_file()
        assert zone._folder_files == 0
        zone._hovering = zone._drag_over = False
        before = zone._dash_offset
        zone._animate()
        assert zone._dash_offset == before
        zone._hovering = True
        zone._animate()
        assert zone._dash_offset != before
    finally:
        zone._anim_tmr.stop()
        zone.close()


@pytest.mark.parametrize("size,expected", [(5, "5 B"), (1024, "1.0 KB"), (1024**2, "1.0 MB"), (1024**3, "1.0 GB")])
def test_size_labels(size, expected):
    assert widgets._fmt_size(size) == expected


def test_camera_preview_clears_stale_frame_on_failure_and_dismissal(app):
    preview = widgets._CameraPreview()
    buffer = io.BytesIO()
    Image.new("RGB", (640, 480), "blue").save(buffer, format="PNG")
    try:
        preview.show_frame(buffer.getvalue())
        assert preview.isVisible() and not preview._img_lbl.pixmap().isNull()
        assert preview._img_lbl.pixmap().height() <= 160
        preview.show_frame(b"invalid image")
        assert not preview.isVisible() and preview._img_lbl.pixmap().isNull()
        assert not preview._timer.isActive()
        preview.show_frame(buffer.getvalue())
        preview.findChild(QPushButton).click()
        assert not preview.isVisible() and preview._img_lbl.pixmap().isNull()
        preview.show_frame(buffer.getvalue())
        preview._timer.timeout.emit()
        assert not preview.isVisible() and preview._img_lbl.pixmap().isNull()
    finally:
        preview._clear_frame()
        preview.close()


@pytest.mark.parametrize("kind", ["gear", "sliders", "expand", "mic", "mic_off", "stop", "send", "plus",
                                   "close", "look", "plug", "chip", "sound"])
def test_real_painted_control_and_click(app, kind):
    b = widgets.IconButton(kind, text="Test")
    clicked = []
    b.clicked.connect(lambda: clicked.append(True))
    try:
        grab(b, 120, 32)
        QTest.mouseClick(b, Qt.MouseButton.LeftButton)
        assert clicked == [True]
        b.setEnabled(False)
        QTest.mouseClick(b, Qt.MouseButton.LeftButton)
        assert clicked == [True]
        grab(b, 120, 32)
    finally:
        b.close()


@pytest.mark.parametrize("theme", ["hud", "classic"])
def test_panel_and_status_render_both_appearance_modes(app, monkeypatch, theme):
    monkeypatch.setitem(LOOK, "panels", theme)
    monkeypatch.setitem(LOOK, "motion", "off")
    panel = widgets.HoloPanel("Fixture", "A")
    state = widgets.StateChip()
    header = widgets.HeaderBar()
    strip = widgets.StatusStrip()
    row = widgets.DataRow("GPU")
    logo = widgets.ArcLogo()
    try:
        panel.set_side("right", 1)
        button = QPushButton("test")
        button.setFixedSize(60, 24)
        panel.add_header_widget(button)
        title = widgets.PanelText(panel)
        title.setText("Updated")
        code = widgets.PanelText(panel, "code")
        code.setText("B")
        assert (title.text(), code.text()) == ("Updated", "B")
        grab(panel, 300, 180)
        assert panel.node_point().x() == 4
        assert panel.rect().contains(button.geometry())
        panel.set_side("left", 2)
        assert panel.node_point().x() == panel.width()-4
        for value in ("LISTENING", "SPEAKING", "MUTED", "MIC BLOCKED", "INITIALISING"):
            state.set_state(value)
            grab(state)
            assert state._state == value
        strip.set_items([("Local", "GREEN"), ("Offline", "#ff0000")])
        strip.set_right("fixture")
        row.set_value("Ready", "GREEN")
        for widget in (header, strip, row, logo):
            grab(widget)
    finally:
        for widget in (panel, state, header, strip, row, logo):
            widget.close()
