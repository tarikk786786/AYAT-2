"""Offline Windows Qt acceptance evidence (no live account, mic or camera).

Run from a clean checkout: python tools/native_acceptance.py --out qa-native
Captures actual widget renders, measures process usage, and exercises layout.
Does not launch main.py, connect providers, or call external tools.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from unittest.mock import patch

import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def run(out: Path) -> dict:
    os.environ.setdefault("QT_QPA_PLATFORM", "windows" if sys.platform == "win32" else "offscreen")
    from PyQt6.QtCore import QPoint
    from PyQt6.QtWidgets import QApplication, QPushButton, QComboBox, QLineEdit
    from PyQt6.QtGui import QFontMetrics, QFontInfo, QFontDatabase
    from gui.style import hud_font, mono_font
    from gui.window import MainWindow
    from gui.ayat_hub import AyatControlCenter
    from gui.workspaces import WORKSPACES

    out.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    proc = psutil.Process()
    result = {"scope": "native Qt offline display/layout only; no real microphone, camera, AI or TV",
              "platform": sys.platform, "layouts": [], "workspaces": [],
              "issues": [], "screenshots": []}
    # A geometry pass is meaningless if the font engine renders only missing
    # glyph boxes. Use the actual Windows QPA platform and inspect glyph coverage.
    result["font_families"] = len(QFontDatabase.families())
    result["font_roles"] = {}
    for role, face in (("display", hud_font(12)), ("mono", mono_font(12))):
        metrics = QFontMetrics(face)
        supported = all(metrics.inFontUcs4(ord(c)) for c in "AYAT abc123")
        result["font_roles"][role] = {"family": QFontInfo(face).family(), "ascii_supported": supported}
        if not supported:
            result["issues"].append(f"{role}: required ASCII glyphs unavailable")

    def capture(window, name):
        app.processEvents()
        path = out / f"{name}.png"
        if not window.grab().save(str(path)):
            raise RuntimeError(f"Could not save {path}")
        result["screenshots"].append(path.name)

    def contained(widget, ancestor, key):
        if not widget.isVisible():
            result["issues"].append(f"{key}: not visible")
            return
        position = widget.mapTo(ancestor, QPoint(0, 0))
        if (position.x() < -1 or position.y() < -1
                or position.x() + widget.width() > ancestor.width() + 1
                or position.y() + widget.height() > ancestor.height() + 1):
            result["issues"].append(f"{key}: outside {type(ancestor).__name__}")

    def pump(seconds=0.05):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)

    # Do not use credentials, boot workers, peripheral probes or remote requests.
    from core.security_hub import DEFAULT_PERMISSIONS
    with patch.object(MainWindow, "_check_config", return_value=True), \
         patch.object(MainWindow, "_warm_wake_state"), \
         patch.object(MainWindow, "_check_autostart", return_value=False), \
         patch.object(MainWindow, "_poll_apps"), \
         patch.object(MainWindow, "_start_boot"), \
         patch.object(AyatControlCenter, "_run_async"), \
         patch("core.security_hub.get_permissions", return_value={**DEFAULT_PERMISSIONS, "mic_enabled": True}):
        start = time.perf_counter()
        win = MainWindow("")
        win.show()
        pump()
        result["window_start_ms"] = round((time.perf_counter() - start) * 1000, 1)
        try:
            win._apply_state("LISTENING")
            for width, height in ((820, 580), (980, 700), (1280, 720), (1920, 1080)):
                win.resize(width, height)
                pump()
                widgets = win._workspace_bar.findChildren(QPushButton)
                label = f"{width}x{height}"
                for button in widgets:
                    if button is win._tv_channels_btn:
                        if button.isVisible():
                            result["issues"].append("Channels should appear only in TV mode")
                        continue
                    contained(button, win._workspace_bar, f"{label} {button.text()}")
                    if button.height() < 28:
                        result["issues"].append(f"{label} {button.text()}: click target too short")
                for key in ("_find_shortcut", "_global_stop_btn", "_provider_shortcut"):
                    contained(getattr(win, key), win._header, f"{label} {key}")
                    if getattr(win, key).height() < 30:
                        result["issues"].append(f"{label} {key}: click target too short")
                for key in ("_input", "_mute_btn", "_interrupt_btn", "_speaker_btn"):
                    contained(getattr(win, key), win.centralWidget(), f"{label} {key}")
                contained(win.hud, win.centralWidget(), f"{label} HUD")
                contained(win.hud, win._hud_cam_stack, f"{label} HUD stack")
                for card in win._preview_pane._day_cards:
                    for button in card.findChildren(QPushButton):
                        if button.isVisible():
                            contained(button, card, f"{label} Today {button.text()}")
                contained(win._preview_pane, win.centralWidget(), f"{label} main browser preview")
                contained(win._preview_pane._radar_button, win._preview_pane, f"{label} Radar entry")
                if win._preview_pane._radar_button.height() < 28:
                    result["issues"].append(f"{label}: Radar click target too short")
                if win._preview_pane.width() < 180:
                    result["issues"].append(f"{label}: preview too narrow")
                if not win._preview_pane.isVisible() or not win.hud.isVisible():
                    result["issues"].append(f"{label}: preview and core must both be visible")
                result["layouts"].append({"requested": [width, height],
                                          "actual": [win.width(), win.height()],
                                          "hud": [win.hud.width(), win.hud.height()]})
                actual = f"{win.width()}x{win.height()}"
                capture(win, f"dashboard-{label}" if label == actual else
                        f"dashboard-request-{label}-actual-{actual}")

            win.resize(1280, 720)
            # Explicit synthetic data demonstrates real native row rendering;
            # it must not be interpreted as the owner's live calendar or tasks.
            win._preview_pane.update_day(
                [{"id": "demo-routine", "name": "Sample study reminder", "enabled": True,
                  "next_ts": time.time() + 3600}],
                [{"id": "demo-task", "title": "Sample research task", "status": "running"}],
                time.time())
            pump()
            # Verify the packaged Earth pixels actually reach the painter.
            from core.globe_projection import globe_frame
            globe_frame.cache_clear()
            win.hud.update()
            pump()
            if globe_frame.cache_info().misses == 0 or globe_frame.cache_info().currsize == 0:
                result["issues"].append("Native Earth texture was not rendered")
            result["native_earth_frames"] = globe_frame.cache_info().currsize
            capture(win, "dashboard-example-data")
            # Native controls must affect real desired state without accessing peripherals.
            with patch.object(win, "on_interrupt") as interrupt:
                win._speaker_btn.click()
                if not win._speaker_muted or not interrupt.called:
                    result["issues"].append("Speaker control did not interrupt/set local mute")
                win._speaker_btn.click()
                if win._speaker_muted:
                    result["issues"].append("Speaker control did not unmute")
            with patch.object(win, "_camera_allowed", return_value=False), \
                 patch.object(win, "_open_home_section") as section:
                win._preview_pane._camera_control.click()
                if not section.called or section.call_args.args != (15,):
                    result["issues"].append("Blocked camera did not route to Security")
            # Isolate synthetic test samples from the actual system meter.
            from gui.telemetry_strip import TelemetryStrip
            chart = TelemetryStrip()
            chart.resize(480, 98)
            chart.show()
            sample_time = time.monotonic()
            for i in range(30):
                stamp = sample_time - 58 + i*2
                chart.ingest({"sample_at": stamp, "cpu": (i*13)%91, "mem": 44+i*.4,
                              "gpu": -1, "disk": 62}, stamp)
            pump()
            if "GPU N/A" not in chart.accessibleDescription():
                result["issues"].append("Hardware history missing-data rendering")
            capture(chart, "hardware-history-synthetic-fixture")
            chart.close()
            win._preview_pane._telemetry_range.setCurrentIndex(1)
            if win._preview_pane._telemetry.seconds != 300:
                result["issues"].append("Hardware history range control unavailable")
            win._preview_pane._telemetry_range.setCurrentIndex(0)
            # Render both actual native presets. Preview is deliberately
            # non-persistent in this fixture; restore the original afterward.
            from core.command_theme import OBSIDIAN, ATLAS, PRESETS
            from gui.theme import C, current_palette
            previous = C.PRI
            result["command_themes"] = []
            for accent, name in ((OBSIDIAN, "obsidian-red"), (ATLAS, "atlas-cyan")):
                win._preview_ui_color(accent)
                pump()
                if current_palette() != PRESETS[accent]:
                    result["issues"].append(f"{name}: native palette mismatch")
                capture(win, "theme-" + name)
                result["command_themes"].append(name)
            win._preview_ui_color(previous)
            pump()
            win._preview_pane._view_button.click()
            pump()
            capture(win, "dashboard-earth-browser")
            if win._preview_pane._pages.currentIndex() != 1 or not win._preview_pane._target.isVisible():
                result["issues"].append("Browser preview is not reachable from globe dashboard")
            win._preview_pane._view_button.click()
            # Explicit harmless fixture entries, not real conversation or secrets.
            win._log.append_log("SYS: Sample local activity event")
            win._log.append_log("YOU: Sample conversation")
            win._rail_tabs.setCurrentIndex(2)
            pump()
            win._activity_log._flush_logs()
            if ("Sample local activity event" not in win._activity_log.toPlainText()
                    or "Sample conversation" in win._activity_log.toPlainText()):
                result["issues"].append("Activity log filtering unavailable")
            capture(win, "dashboard-activity-log")
            win._rail_tabs.setCurrentIndex(0)
            with patch("core.native_radar.permitted", return_value=False):
                win._preview_pane._home_radar.click()
                pump()
                inline = win._preview_pane._radar_panel
                if (win._preview_pane._pages.currentIndex() != 3 or inline.isWindow()
                        or not inline.isVisible() or not inline.guard.isActive()
                        or inline.load.isEnabled()):
                    result["issues"].append("Embedded radar is not reachable or incorrectly enabled")
                capture(win, "dashboard-inline-radar")
                win._preview_pane._radar_button.click()
                pump()
                if inline.guard.isActive() or win._preview_pane._pages.currentIndex() != 0:
                    result["issues"].append("Embedded radar did not deactivate when leaving radar")
            win._preview_pane._services_button.click()
            pump()
            capture(win, "service-directory")
            win._preview_pane._services_button.click()
            win._preview_pane.update_day(None, None, time.time())
            win._rail_tabs.setCurrentIndex(1)
            pump()
            capture(win, "system-and-tasks")
            if not win._left_panel.isVisible():
                result["issues"].append("System and tasks rail not reachable")
            win._rail_tabs.setCurrentIndex(0)
            pump()
            # Hosted Windows display is capped at 1028px. Exercise the wide
            # workbench in a real native standalone pane instead of claiming
            # a full-size main window was rendered.
            from gui.workbench import NativePreviewPane
            with patch("core.native_radar.permitted", return_value=False), \
                 patch.object(NativePreviewPane, "permitted", return_value=False):
                dual = NativePreviewPane(personal_home=True)
                dual.resize(960, 540)
                dual.show()
                pump()
                try:
                    dual._dual_button.click()
                    pump()
                    if (dual._pages.currentIndex() != 4 or dual._dual is None
                            or not dual._target.isVisible() or not dual._radar_panel.isVisible()):
                        result["issues"].append("Wide dual workbench unavailable")
                    capture(dual, "workbench-native-dual")
                    dual.resize(620, 540)
                    pump()
                    if dual._dual is not None or dual._pages.currentIndex() != 0:
                        result["issues"].append("Wide dual workbench failed compact fallback")
                finally:
                    dual.close()
                    dual.deleteLater()
            for name, ids in WORKSPACES:
                win._open_workspace(name)
                pump()
                hub = win._ayat_hub_overlay
                contained(hub, win.centralWidget(), f"{name} Hub")
                visible = [i for i in range(18) if not hub._nav.item(i).isHidden()]
                if visible != list(ids):
                    result["issues"].append(f"{name}: wrong section mapping")
                result["workspaces"].append({"name": name, "sections": visible})
                capture(win, f"workspace-{name.lower()}")
            # Test every direct route in the actual desktop shell; screenshots
            # carry only local fixture data, never authenticated service state.
            win.resize(1560, 960)
            pump()
            direct_hub = win._hub()
            result["direct_sections"] = []
            for idx in range(18):
                btn = win._desktop_nav[idx]
                win._nav_rail.ensureWidgetVisible(btn)
                pump(.01)
                btn.click()
                pump(.01)
                if win._main_pages.currentWidget() is not direct_hub or direct_hub._stack.currentIndex() != idx:
                    result["issues"].append(f"Desktop section {idx} selected wrong page")
                elif idx not in direct_hub._failed_tabs:
                    result["direct_sections"].append(idx)
                contained(direct_hub, win.centralWidget(), f"Desktop section {idx}")
                capture(win, f"desktop-section-{idx:02}")
            direct_hub._close()
            win._apply_state("NO ENGINE")
            win.on_text_command = lambda _text: None
            win._refresh_status_strip()
            pump()
            capture(win, "dashboard-no-engine")
            win._permission_snapshot = {**DEFAULT_PERMISSIONS, "emergency_stop_active": True}
            win._refresh_status_strip()
            capture(win, "dashboard-emergency-stop")
            if win._send_button.isEnabled() or win._command_recovery_target != "security":
                result["issues"].append("Stopped dashboard did not block send or route to Security")
            win._refresh_permissions()
            win._apply_state("LISTENING")
            win.resize(1280,720)
            pump()
            # Explicitly capture the account and tool screens, not merely the
            # first section in Connections. No provider requests are made.
            win._open_workspace("Connections")
            hub = win._ayat_hub_overlay
            hub._nav.setCurrentRow(10)
            pump()
            accounts = hub._stack.widget(10)
            picker = accounts.findChild(QComboBox)
            for pid in ("whatsapp_biz", "gmail"):
                idx = next((i for i in range(picker.count()) if picker.itemData(i)["id"] == pid), -1)
                if idx < 0:
                    result["issues"].append(f"Missing account {pid}")
                    continue
                picker.setCurrentIndex(idx)
                pump()
                capture(win, f"connection-{pid}-1280x720")
                token = next(x for x in accounts.findChildren(QLineEdit)
                             if x.placeholderText() == "Paste access token / API key")
                if token.echoMode() != QLineEdit.EchoMode.Password:
                    result["issues"].append(f"{pid}: credential not masked")
            hub._nav.setCurrentRow(13)
            pump()
            capture(win, "connection-mcp-1280x720")
            win.resize(820, 580)
            pump()
            capture(win, "connection-mcp-820x580")
            win.resize(1280, 720)
            pump()
            win._ayat_hub_overlay._close()
            win._tv_btn.click()
            pump()
            if not win._right_panel.isVisible() or win._left_panel.isVisible():
                result["issues"].append("TV mode did not retain commands or hide secondary panels")
            capture(win, "tv-focus")
            contained(win._tv_channels_btn, win._workspace_bar, "TV channels button")
            win._tv_channels_btn.click()
            pump()
            if hub._nav.currentRow() != 8 or not hub.isVisible():
                result["issues"].append("TV channels did not open the existing entertainment section")
            capture(win, "tv-channels")
            hub._close()
            win._tv_btn.click()
            pump()
            hub = win._ayat_hub_overlay
            hub.select_workspace(None)
            win._show_hub_page(hub)
            pump()
            rss_before = proc.memory_info().rss
            start = time.perf_counter()
            for _ in range(10):
                for index in range(18):
                    hub._nav.setCurrentRow(index)
                    app.processEvents()
            result["soak"] = {"section_switches": 180,
                              "seconds": round(time.perf_counter() - start, 3),
                              "rss_before_mib": round(rss_before / 2**20, 2),
                              "rss_after_mib": round(proc.memory_info().rss / 2**20, 2)}
            result["issues"] += [f"Hub section {idx} failed" for idx in sorted(hub._failed_tabs)]
            hub._close()
            win.hud.hide()
            pump()
            if win.hud._tmr.isActive():
                result["issues"].append("Hidden HUD timer still active")
            win.hud.show()
            # Render the actual native radar without sending any location/request.
            from gui.native_radar import NativeRadarDialog
            with patch("core.native_radar.permitted", return_value=False):
                radar = NativeRadarDialog(win)
                radar.show()
                try:
                    result["radar_layouts"] = []
                    for width, height in ((660, 430), (820, 580), (1280, 720)):
                        radar.resize(width, height)
                        pump()
                        for widget in (radar.load, radar.clear, radar.map, radar.history,
                                       radar.echo, radar.coverage):
                            contained(widget, radar, f"radar {width}x{height} {widget.objectName() or type(widget).__name__}")
                        if radar.load.isEnabled():
                            result["issues"].append("Radar may load without permission")
                        result["radar_layouts"].append({"requested": [width, height],
                                                       "actual": [radar.width(), radar.height()]})
                        capture(radar, f"radar-{width}x{height}")
                finally:
                    radar.close()
                    radar.deleteLater()
            result["rss_mib"] = round(proc.memory_info().rss / 2**20, 2)
        finally:
            win.close()
            win.deleteLater()
            app.processEvents()
    result["ok"] = not result["issues"]
    (out / "native-acceptance.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "qa-native")
    args = parser.parse_args()
    raise SystemExit(0 if run(args.out)["ok"] else 1)
