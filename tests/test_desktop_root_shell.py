"""Native root navigation, runtime recovery and honest dashboard rendering."""
import os
from unittest.mock import Mock, patch

import pytest
from gui.workspaces import NAV_GROUPS, command_readiness, microphone_status

def test_every_native_section_has_one_direct_desktop_route():
    assert sorted(index for _, entries in NAV_GROUPS for _, index in entries) == list(range(18))

@pytest.mark.parametrize("runtime,perms,pending,ready,admit,target", [
    ("LISTENING", {"emergency_stop_active": True}, False, True, False, "security"),
    ("LISTENING", {"emergency_stop_active": False}, True, True, False, "security"),
    ("LISTENING", {}, False, True, False, "security"),
    ("INITIALISING", {"emergency_stop_active": False}, False, False, False, None),
    ("NO ENGINE", {"emergency_stop_active": False}, False, True, True, "providers"),
    ("RECONNECTING", {"emergency_stop_active": False}, False, True, True, "providers"),
    ("SLEEPING", {"emergency_stop_active": False}, False, True, True, "wake"),
    ("LISTENING", {"emergency_stop_active": False, "mic_enabled": False}, False, True, True, "security"),
    ("LISTENING", {"emergency_stop_active": False, "mic_enabled": True}, False, True, True, None),
])
def test_command_readiness_does_not_invent_connectivity(runtime, perms, pending, ready, admit, target):
    actual, note, recovery = command_readiness(runtime, perms, pending, ready)
    assert actual is admit and recovery == target
    assert bool(note) == (target is not None or not admit)
    if runtime in ("NO ENGINE", "RECONNECTING"):
        assert microphone_status(runtime, False, {"mic_enabled": True})[0] == "MIC NOT CONNECTED"

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

@pytest.fixture
def window():
    pytest.importorskip("PyQt6")
    from PyQt6.QtWidgets import QApplication
    from gui.window import MainWindow
    from gui.ayat_hub import AyatControlCenter
    from core.security_hub import DEFAULT_PERMISSIONS
    app = QApplication.instance() or QApplication([])
    perms = dict(DEFAULT_PERMISSIONS)
    with patch.object(MainWindow, "_check_config", return_value=True), \
         patch.object(MainWindow, "_warm_wake_state"), \
         patch.object(MainWindow, "_check_autostart", return_value=False), \
         patch.object(MainWindow, "_poll_apps"), patch.object(MainWindow, "_start_boot"), \
         patch.object(AyatControlCenter, "_run_async"), \
         patch("core.security_hub.get_permissions", side_effect=lambda: dict(perms)):
        win = MainWindow("")
        win.resize(1560, 960)
        win.show()
        win.on_text_command = Mock()
        win._apply_state("LISTENING")
        app.processEvents()
        try:
            yield app, win, perms
        finally:
            win.close()
            win.deleteLater()
            app.processEvents()

def test_root_navigation_and_embedded_details(window):
    app, win, _ = window
    assert win._nav_rail.isVisible()
    home = win._center_split
    hub = win._hub()
    for i in range(18):
        win._nav_rail.ensureWidgetVisible(win._desktop_nav[i])
        win._desktop_nav[i].click()
        app.processEvents()
        assert win._main_pages.currentWidget() is hub
        assert hub._nav.currentRow() == i
        assert hub._stack.currentIndex() == i
        assert not hub._nav_panel.isVisible()
        assert win._desktop_nav[i].property("currentSection") is True
        assert i not in hub._failed_tabs
    win._find_sections()
    assert hub._nav_panel.isVisible()
    win.resize(820, 580)
    app.processEvents()
    assert not win._nav_rail.isVisible()
    assert not win._right_panel.isVisible()
    win._home_btn.click()
    app.processEvents()
    assert win._main_pages.currentWidget() is home
    assert win._right_panel.isVisible()
    assert win._preview_pane._pages.currentIndex() == 0
    assert win._desktop_nav["home"].property("currentSection") is True

def test_stopped_recovery_and_drafts(window):
    app, win, perms = window
    perms["emergency_stop_active"] = True
    win._refresh_permissions()
    assert not win._send_button.isEnabled()
    assert win._command_recovery_target == "security"
    win._input.setText("Keep this")
    win._send()
    assert win._input.text() == "Keep this"
    win.on_text_command.assert_not_called()
    from PyQt6.QtWidgets import QPushButton
    with patch("core.security_hub.reset_emergency_stop") as action:
        win._command_recovery.click()
        hub = win._hub()
        assert win._main_pages.currentWidget() is hub and hub._nav.currentRow() == 15
        reset = next(b for b in hub._stack.widget(15).findChildren(QPushButton) if b.text() == "RESET STOP")
        with patch.object(hub, "_confirm", return_value=False):
            reset.click()
            action.assert_not_called()
        assert perms["emergency_stop_active"]
        with patch.object(hub, "_confirm", return_value=True):
            reset.click()
            action.assert_called_once()
    win._home_btn.click()
    perms["emergency_stop_active"] = False
    win._refresh_permissions()
    win._apply_state("NO ENGINE")
    assert win._send_button.isEnabled()
    assert win._command_recovery_target == "providers"
    assert "No eligible voice engine" in win._command_notice.text()
    assert win._input.text() == "Keep this"
    with patch.object(win, "_open_providers") as provider:
        win._command_recovery.click()
        provider.assert_called_once()

def test_chat_system_and_result_surfaces(window):
    app, win, _ = window
    win._log.append_log("SYS: Real system event")
    win._log.append_log("AYAT (openrouter): Existing text fallback")
    win._log.append_log("YOU: Hello")
    app.processEvents()
    win._log._flush_logs()
    win._activity_log._flush_logs()
    assert "Real system event" not in win._log.toPlainText()
    assert "Existing text fallback" in win._log.toPlainText()
    assert "Real system event" in win._activity_log.toPlainText()
    assert "Existing text fallback" not in win._activity_log.toPlainText()
    assert "Real system event" in win._latest_activity.text()
    win._open_home_section(7)
    win._show_content("Result", "Real fixture result")
    assert win._main_pages.currentWidget() is win._center_split
    assert "Real fixture result" in win._content_display.toPlainText()

def test_earth_painter_uses_selected_latitude(window):
    from PyQt6.QtGui import QPixmap, QPainter
    from gui.workbench import paint_sphere
    from core.globe_projection import view_angles
    pixmap = QPixmap(700, 210)
    painter = QPainter(pixmap)
    try:
        with patch("core.globe_projection.view_angles", wraps=view_angles) as angles:
            paint_sphere(painter, 700, 210, 0, 0, "LISTENING", 72, longitude=10, latitude=42)
            assert angles.call_args.args[1:] == (10,42)
    finally:
        painter.end()
