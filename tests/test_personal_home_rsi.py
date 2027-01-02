"""Native personal dashboard and controlled improvement boundaries."""
import os
import threading
from unittest.mock import patch
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PyQt6")
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from gui.workbench import NativePreviewPane
from gui.window import MainWindow
from gui.ayat_hub import AyatControlCenter

@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])

def test_home_displays_actual_snapshots_and_switches_to_browser(app):
    pane = NativePreviewPane(personal_home=True)
    pane.resize(410,550)
    pane.show()
    try:
        pane.update_voice("MUTED", "MIC MUTED", "OmniRoute")
        assert "Muted" in pane._voice_status.text()
        assert "Configured engine: OmniRoute" in pane._voice_status.text()
        pane.update_day(None, None, 100)
        assert "unavailable" in pane._agenda_status.text()
        assert "unavailable" in pane._task_status.text()
        pane.update_day([{"enabled":True,"next_ts":200,"name":"Study"},{"enabled":False}],
                        [{"status":"running","title":"Research"},{"status":"done"}], 100)
        assert "1 enabled" in pane._agenda_status.text()
        assert "Study" in pane._routine_entries[0].text()
        assert "1 active" in pane._task_status.text()
        assert "Research" in pane._task_entries[0].text()
        QTest.mouseClick(pane._view_button, Qt.MouseButton.LeftButton)
        assert pane._pages.currentIndex() == 1 and pane._target.isVisible()
        QTest.mouseClick(pane._view_button, Qt.MouseButton.LeftButton)
        assert pane._pages.currentIndex() == 0 and not pane._target.isVisible()
    finally:
        pane.close()

def test_every_home_action_opens_real_hub_section(app):
    with patch.object(MainWindow,"_check_config",return_value=True), \
         patch.object(MainWindow,"_warm_wake_state"), patch.object(MainWindow,"_check_autostart",return_value=False), \
         patch.object(MainWindow,"_poll_apps"),patch.object(MainWindow,"_start_boot"), \
         patch.object(AyatControlCenter,"_run_async"):
        win = MainWindow("")
        win.resize(1280,720)
        win.show()
        app.processEvents()
        try:
            pane=win._preview_pane
            assert set(pane._home_actions) == set(range(18))
            pane._services_button.click()
            assert pane._pages.currentIndex() == 2
            for section, button in pane._home_actions.items():
                pane._pages.widget(2).ensureWidgetVisible(button)
                app.processEvents()
                QTest.mouseClick(button, Qt.MouseButton.LeftButton)
                app.processEvents()
                hub=win._hub()
                assert hub.isVisible() and hub._nav.currentRow()==section
                hub._close()
                app.processEvents()
            pane._services_button.click()
            hits=[]
            pane.voice_requested.connect(lambda: hits.append(True))
            with patch.object(win,"_show_popup"):
                pane._voice_setup.click()
            assert hits == [True]
        finally:
            win.close()
            win.deleteLater()

def test_ooda_single_flight_and_releases_lock():
    from core import ooda_improver as ooda
    entered, release = threading.Event(), threading.Event()
    def blocked(_):
        entered.set()
        assert release.wait(2)
        return {"ok":True}
    with patch.object(ooda,"_run_ooda_cycle",side_effect=blocked):
        thread=threading.Thread(target=ooda.run_ooda_cycle,args=(False,))
        thread.start()
        try:
            assert entered.wait(1)
            assert ooda.run_ooda_cycle(False)["skipped"]
        finally:
            release.set()
            thread.join(2)
    with patch.object(ooda,"_run_ooda_cycle",return_value={"ok":True}):
        assert ooda.run_ooda_cycle(False)["ok"]

def test_monitor_resume_cannot_bypass_stop():
    from core.improvement_controller import ImprovementController
    c=ImprovementController()
    with patch("core.improvement_controller.is_emergency_stopped",return_value=False), patch("core.improvement_controller.audit_event"):
        assert not c.resume()["ok"]
        c._running=True
        c.pause()
        assert c.resume()["ok"] and not c._paused
        c.stop()
        assert not c.resume()["ok"]
    with patch("core.improvement_controller.is_emergency_stopped",return_value=True):
        assert not c.resume()["ok"]

def test_discovery_cancellation_rejects_late_result(tmp_path):
    from core import continuous_discovery as discovery
    stop=False
    def first(*args,**kwargs):
        nonlocal stop
        stop=True
        return [{"name":"candidate"}]
    with patch.object(discovery,"DISCOVERY_FILE",tmp_path/"research.json"), \
         patch.object(discovery,"is_emergency_stopped",side_effect=lambda:stop), \
         patch.object(discovery,"discover_github_tech",side_effect=first), \
         patch.object(discovery,"discover_huggingface_models") as hf:
        result=discovery.run_discovery_sweep(True)
        assert result["skipped"]
        hf.assert_not_called()
        assert not discovery.DISCOVERY_FILE.exists()

def test_personal_voice_context_is_honest_and_permission_bound():
    from core.voice_guard import build_personality_context
    context=build_personality_context()
    assert "AI companion" in context
    assert "explicitly expressed feelings" in context
    assert "Never let affectionate language authorize tool actions" in context


def test_home_live_row_dispatch_and_privacy(app):
    pane = NativePreviewPane(personal_home=True)
    pane.resize(800, 650)
    pane.show()
    app.processEvents()
    routines, tasks = [], []
    pane.routine_requested.connect(routines.append)
    pane.task_requested.connect(tasks.append)
    try:
        pane.update_day(
            [{"id": "routine-1", "name": "Study", "enabled": True, "next_ts": 200}],
            [{"id": "task-1", "title": "Research", "status": "running"}], 100)
        app.processEvents()
        pane._routine_entries[0].click()
        pane._task_entries[0].click()
        assert routines == ["routine-1"]
        assert tasks == ["task-1"]
        pane.update_day([], [], 100)
        assert not pane._routine_entries[0].isVisible()
        assert not pane._task_entries[0].isVisible()
        assert pane._routine_entries[0].property("entry_id") == ""
        pane.update_day([], [{"title": "No ID", "status": "running"}], 100)
        assert not pane._task_entries[0].isEnabled()
        data = {"home_weather": {"ok": True, "city": "Test City", "temp_c": 24.5,
                                  "rain_prob_pct": 30},
                "home_rsi": {"running": True, "paused": False}}
        pane.update_context(data, location_allowed=True, stopped=False)
        assert "Test City" in pane._weather_status.text()
        assert "24.5" in pane._weather_status.text()
        assert "Monitor running" in pane._rsi_status.text()
        data["home_rsi"]["paused"] = True
        pane.update_context(data, location_allowed=False, stopped=False)
        assert "Test City" not in pane._weather_status.text()
        assert "disabled" in pane._weather_status.text()
        assert "Monitor paused" in pane._rsi_status.text()
        pane.update_context(data, location_allowed=True, stopped=True)
        assert "Emergency stop" in pane._weather_status.text()
        assert "Emergency stop" in pane._rsi_status.text()
        pane.update_context({}, location_allowed=True, stopped=False)
        assert "unavailable" in pane._rsi_status.text()
    finally:
        pane.close()
