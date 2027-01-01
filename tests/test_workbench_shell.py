"""Actual Qt workbench geometry, command routing, privacy and animation checks."""
import io
import math
import os
from unittest.mock import patch

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PyQt6")
from PyQt6.QtWidgets import QApplication, QSplitter, QPushButton
from PyQt6.QtCore import Qt, QPoint
from PIL import Image

from gui.workbench import NativePreviewPane, sphere_points
from gui.window import MainWindow


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_sphere_geometry_and_reactivity():
    base = sphere_points(200, 0, 0)
    assert len(base) == 200 and base == sorted(base, key=lambda p: p[2])
    assert all(math.isclose(x*x+y*y+z*z, 1.0) for x,y,z in base)
    assert sphere_points(200, .6, 0) != base
    assert sphere_points(200, 0, 1) != base
    assert len(sphere_points(5000, 0, 0)) == 320


def test_preview_rejects_unpermitted_invalid_and_stale_frames(app):
    pane = NativePreviewPane()
    try:
        with patch.object(pane, "permitted", return_value=False), patch("core.cdp_preview.capture_browser_sync") as capture:
            pane.capture()
            assert not pane._capture.isEnabled()
            capture.assert_not_called()
        with patch.object(pane, "permitted", return_value=True), patch("core.cdp_preview.capture_browser_sync") as capture:
            pane._port.setText("outside")
            pane.capture()
            assert "valid local" in pane._status.text()
            capture.assert_not_called()
            frame = io.BytesIO()
            Image.new("RGB", (160,90), (150,90,50)).save(frame, format="JPEG")
            generation = pane._generation
            pane._finish(generation, frame.getvalue(), "Snapshot captured")
            assert not pane._frame.isNull()
            pane.clear()
            pane._finish(generation, frame.getvalue(), "stale")
            assert pane._frame.isNull()
            pane._finish(pane._generation, frame.getvalue(), "Snapshot captured")
            assert not pane._frame.isNull()
        with patch.object(pane, "permitted", return_value=False):
            pane.refresh_privacy()
            assert pane._frame.isNull()
            assert not pane._capture.isEnabled()
    finally:
        pane.close()


def test_actual_main_layout_and_callbacks(app):
    with patch.object(MainWindow, "_check_config", return_value=True), \
         patch.object(MainWindow, "_warm_wake_state"), \
         patch.object(MainWindow, "_check_autostart", return_value=False), \
         patch.object(MainWindow, "_poll_apps"), patch.object(MainWindow, "_start_boot"):
        win = MainWindow("")
        win.show()
        try:
            assert isinstance(win._stage, QSplitter)
            assert win._stage.orientation() == Qt.Orientation.Horizontal
            assert win._stage.widget(0) is win._preview_pane
            assert win._stage.widget(1) is win._hud_cam_stack
            assert win._rail_tabs.tabText(1) == "System & tasks"
            for width, height in [(820,580),(980,700),(1280,720),(1920,1080)]:
                win.resize(width,height)
                app.processEvents()
                for widget in (win._preview_pane, win.hud, win._input, win._interrupt_btn, win._mute_btn):
                    pos = widget.mapTo(win.centralWidget(), QPoint(0,0))
                    assert pos.x() >= 0 and pos.y() >= 0
                    assert pos.x()+widget.width() <= win.centralWidget().width()
                    assert pos.y()+widget.height() <= win.centralWidget().height()
                assert win._preview_pane.width() >= 180
            win._rail_tabs.setCurrentIndex(1)
            app.processEvents()
            assert win._left_panel.isVisible()
            win._tv_btn.click()
            app.processEvents()
            assert not win._preview_pane.isVisible()
            assert not win._left_panel.isVisible()
            win._tv_btn.click()
            app.processEvents()
            assert win._preview_pane.isVisible()
            assert win._left_panel.isVisible()
            with patch.object(win, "_open_workspace") as opened:
                next(b for b in win._workspace_bar.findChildren(QPushButton) if b.text()=="Mission").click()
                opened.assert_called_once_with("Mission")
            with patch.object(win, "_open_providers") as providers:
                win._provider_shortcut.click()
                providers.assert_called_once_with()
            win.hud.hud_style = "deck"
            win.hud._tmr.stop()
            win.hud._amp_disp = 0
            still = win.hud.grab().toImage()
            win.hud._amp_disp = .8
            active = win.hud.grab().toImage()
            assert active != still
        finally:
            win.close()
            win.deleteLater()


def test_preview_capture_uses_one_worker_and_delivers_on_qt_thread(app):
    import time
    import threading
    pane = NativePreviewPane()
    frame = io.BytesIO()
    Image.new("RGB", (160,90), (90,120,150)).save(frame, format="JPEG")
    entered, release = threading.Event(), threading.Event()
    def fixture(cfg):
        assert cfg.port == 9222 and cfg.target == "fixture-tab"
        entered.set()
        assert release.wait(2)
        return {"bytes": frame.getvalue(), "width":160, "height":90}
    try:
        pane._target.setText("fixture-tab")
        with patch.object(pane, "permitted", return_value=True), patch("core.cdp_preview.capture_browser_sync", side_effect=fixture) as capture:
            pane.capture()
            assert entered.wait(1)
            pane.capture()
            assert capture.call_count == 1
            release.set()
            deadline = time.monotonic()+2
            while pane._busy and time.monotonic()<deadline:
                app.processEvents()
                time.sleep(.01)
            assert not pane._busy and not pane._frame.isNull()
            assert pane._status.text() == "Snapshot captured"
    finally:
        release.set()
        pane.close()
