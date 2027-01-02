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
            assert win._stage.orientation() == Qt.Orientation.Vertical
            assert win._stage.widget(0) is win._hud_cam_stack
            assert win._stage.widget(1) is win._preview_pane
            assert win._stage.handle(1).accessibleName() == "Resize Earth and workbench"
            assert win._rail_tabs.tabText(1) == "System && tasks"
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
            win._fit_companion_strip()
            from core.dashboard_view import companion_strip_limits
            lower, upper = companion_strip_limits(win.width(), win.height())
            assert win._hud_cam_stack.minimumHeight() == lower
            assert win._hud_cam_stack.maximumHeight() == upper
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


def test_dual_view_reuses_radar_and_browser_and_collapses_on_resize(app):
    pane = NativePreviewPane(personal_home=True)
    pane.resize(960, 540)
    pane.show()
    app.processEvents()
    try:
        with patch("core.native_radar.permitted", return_value=False):
            assert pane._dual_button.isVisible()
            pane._dual_button.click()
            app.processEvents()
            assert pane._pages.currentIndex() == 4
            panel = pane._radar_panel
            assert pane._dual.widget(0) is pane._browser_page
            assert pane._dual.widget(1) is pane._radar_page
            assert pane._target.isVisible() and panel.isVisible()
            assert panel.guard.isActive() and not panel.load.isEnabled()
            pane._view_button.click()
            app.processEvents()
            assert pane._dual is None and pane._pages.currentIndex() == 1
            assert pane._pages.widget(1) is pane._browser_page
            assert pane._pages.widget(3) is pane._radar_page
            assert not panel.guard.isActive()
            pane._dual_button.click()
            assert pane._radar_panel is panel
            pane.resize(620, 540)
            app.processEvents()
            assert pane._dual is None and pane._pages.currentIndex() == 0
            assert not pane._dual_button.isVisible() and not panel.guard.isActive()
    finally:
        pane.close()


def test_discover_and_live_preview_are_explicit_and_revocable(app):
    import threading
    import time
    pane = NativePreviewPane(personal_home=True)
    pane.resize(700, 540)
    pane.show()
    allowed = [True]
    entered, release = threading.Event(), threading.Event()
    frame = io.BytesIO()
    Image.new("RGB", (160, 90), (90, 120, 150)).save(frame, format="JPEG")
    def fixture(cfg):
        assert cfg.target == "approved-tab"
        entered.set()
        assert release.wait(2)
        return {"bytes": frame.getvalue(), "width": 160, "height": 90}

    def pump():
        deadline = time.monotonic() + 2
        while pane._busy and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(.01)
        assert not pane._busy

    try:
        with patch.object(pane, "permitted", side_effect=lambda: allowed[0]), \
             patch("core.cdp_preview.list_browser_tabs_sync", return_value=(("approved-tab", "Test tab"),)) as discover, \
             patch("core.cdp_preview.capture_browser_sync", side_effect=fixture) as capture:
            pane._view_button.click()
            discover.assert_not_called()
            capture.assert_not_called()
            pane._discover.click()
            pump()
            discover.assert_called_once()
            assert pane._tabs.count() == 1 and pane._tabs.currentIndex() == -1
            pane._tabs.activated.emit(0)
            assert pane._target.text() == "approved-tab"
            pane._live_button.click()
            assert pane._live_timer.isActive() and entered.wait(1)
            pane._live_tick()
            assert capture.call_count == 1
            allowed[0] = False
            pane.refresh_privacy()
            assert not pane._live_timer.isActive() and pane._tabs.count() == 0
            release.set()
            pump()
            assert pane._frame.isNull() and not pane._live_button.isEnabled()
            allowed[0] = True
            pane.refresh_privacy()
            pane._target.setText("approved-tab")
            pane._live_button.click()
            pump()
            assert pane._live_timer.isActive() and not pane._frame.isNull()
            pane._view_button.click()
            assert not pane._live_timer.isActive() and pane._frame.isNull()
    finally:
        release.set()
        pane.close()

def test_native_history_controls_and_real_painter(app):
    import time
    from gui.telemetry_strip import TelemetryStrip
    pane = NativePreviewPane(personal_home=True)
    events = []
    pane.section_requested.connect(events.append)
    pane.resize(500, 650)
    pane.show()
    try:
        now = time.monotonic()
        for i in range(10):
            stamp = now - 18 + i*2
            pane._telemetry.ingest({"sample_at": stamp, "cpu": i*8, "mem": 40, "gpu": -1, "disk": 60}, stamp)
        app.processEvents()
        assert isinstance(pane._telemetry, TelemetryStrip)
        assert pane._telemetry.history.latest("cpu") == 72
        assert "GPU N/A" in pane._telemetry.accessibleDescription()
        first = pane._telemetry.grab().toImage()
        pane._telemetry_range.setCurrentIndex(1)
        app.processEvents()
        assert pane._telemetry.seconds == 300
        assert first != pane._telemetry.grab().toImage()
        next(b for b in pane.findChildren(QPushButton) if b.text() == "Details").click()
        assert events[-1] == 16
    finally:
        pane.close()

def test_native_camera_and_speaker_controls_with_fixture(app):
    import threading
    import time
    from unittest.mock import Mock
    from core.camera_preview import CameraPreview
    from core.security_hub import DEFAULT_PERMISSIONS
    from ui import JarvisUI

    granted = [True]
    release = threading.Event()
    fixture = io.BytesIO()
    Image.new("RGB", (160, 90), (50, 140, 160)).save(fixture, format="JPEG")
    def frames(stop, allowed):
        yield fixture.getvalue()
        release.wait(2)

    with patch.object(MainWindow, "_check_config", return_value=True), \
         patch.object(MainWindow, "_warm_wake_state"), \
         patch.object(MainWindow, "_check_autostart", return_value=False), \
         patch.object(MainWindow, "_poll_apps"), patch.object(MainWindow, "_start_boot"), \
         patch("core.security_hub.get_permissions", side_effect=lambda: {
             **DEFAULT_PERMISSIONS, "camera_enabled": granted[0]}), \
         patch.object(MainWindow, "_camera_allowed", side_effect=lambda: granted[0]):
        win = MainWindow("")
        win._camera_preview = CameraPreview(lambda: granted[0], frames)
        win.show()
        try:
            win._preview_pane._camera_control.click()
            deadline = time.monotonic()+1.5
            while time.monotonic() < deadline and win._hud_cam_stack.currentIndex() != 1:
                app.processEvents()
                time.sleep(.01)
            assert win._hud_cam_stack.currentIndex() == 1
            assert "live" in win._preview_pane._camera_control.text().lower()
            granted[0] = False
            win._camera_tick()
            assert win._hud_cam_stack.currentIndex() == 0
            assert "blocked" in win._preview_pane._camera_control.text().lower()
            win.on_interrupt = Mock()
            win._speaker_btn.click()
            assert JarvisUI.speaker_muted.fget(type("Fixture", (), {"_win": win})())
            win.on_interrupt.assert_called_once_with()
            win._speaker_btn.click()
            assert not win._speaker_muted
            with patch("core.security_hub.get_permissions", return_value={}):
                win.on_text_command = Mock()
                win._input.setText("Retain on unknown stop state")
                win._send()
                assert win._input.text() == "Retain on unknown stop state"
                win.on_text_command.assert_not_called()
        finally:
            release.set()
            win.close()
