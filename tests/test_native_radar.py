"""Real Qt operator journeys and deterministic HTTPS transport fixtures."""
import io
import os
import threading
import time

import httpx
import pytest
from PIL import Image

from core import native_radar as radar


def tile(fmt="PNG", size=(256, 256), color=(36, 83, 95)):
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, format=fmt)
    return out.getvalue()


def metadata(now):
    return {"host": radar.TILES, "radar": {"past": [
        {"time": now-600, "path": "/v2/radar/old"},
        {"time": now-60, "path": "/v2/radar/new"},
        {"time": now-300, "path": "/v2/radar/../../escape"},
        {"time": now+1000, "path": "/v2/radar/future"},
        {"time": now-12000, "path": "/v2/radar/stale"},
    ]}}


def test_observations_and_coordinates():
    now = int(time.time())
    frames = radar.observations(metadata(now), now)
    assert [f.path for f in frames] == ["/v2/radar/old", "/v2/radar/new"]
    assert radar.observations({"host": "https://evil.test", "radar": metadata(now)["radar"]}, now) == ()
    assert radar.area_for(0, 180, 7).x == 0
    assert radar.area_for(-85, -180, 3).y == 7
    for args in [(float("nan"), 0, 6), (0, 181, 6), (90, 0, 6), (0, 0, 8)]:
        with pytest.raises(ValueError):
            radar.area_for(*args)


def test_fetch_snapshot_exact_sources_and_history(monkeypatch):
    monkeypatch.setattr(radar, "permitted", lambda: True)
    now = int(time.time())
    seen = []
    def handler(req):
        seen.append(req.url)
        assert req.method == "GET" and req.url.scheme == "https"
        if req.url.host == "api.rainviewer.com":
            return httpx.Response(200, json=metadata(now))
        if req.url.host == "gibs.earthdata.nasa.gov":
            return httpx.Response(200, content=tile("JPEG"))
        if req.url.host == "tilecache.rainviewer.com":
            assert "old" in req.url.path or "coverage" in req.url.path
            return httpx.Response(200, content=tile())
        assert req.url.host == "api.open-meteo.com"
        assert req.url.params["latitude"] == "21.49000"
        return httpx.Response(200, json={"current": {"temperature_2m": 23, "time": "2027-01-01T12:00",
                                                    "wind_speed_10m": "invalid"},
                                         "daily": {"temperature_2m_max": [28]}})
    result = radar.fetch_snapshot(radar.area_for(21.49, 86.93, 6), threading.Event(), now-600,
                                  clock=lambda: now, client_factory=lambda **kw: httpx.Client(transport=httpx.MockTransport(handler), **kw))
    assert len(seen) == 5 and result.selected.path.endswith("old")
    assert result.base and result.coverage and result.radar and not result.failures
    assert result.weather == {"temperature_2m": 23, "temperature_2m_max": 28, "time_utc": "2027-01-01T12:00"}


def test_partial_and_revocation(monkeypatch):
    allow = [True]
    monkeypatch.setattr(radar, "permitted", lambda: allow[0])
    seen = []
    def handler(req):
        seen.append(req.url.host)
        if req.url.host == "api.rainviewer.com":
            return httpx.Response(200, content=b"x"*150000)
        return httpx.Response(503)
    factory = lambda **kw: httpx.Client(transport=httpx.MockTransport(handler), **kw)
    snapshot = radar.fetch_snapshot(radar.area_for(0, 0, 3), threading.Event(), client_factory=factory)
    assert not snapshot.selected and not snapshot.radar and not snapshot.weather
    assert set(snapshot.failures) == {"Radar metadata", "Satellite", "Weather"}
    assert seen == ["api.rainviewer.com", "gibs.earthdata.nasa.gov", "api.open-meteo.com"]
    def revoke(req):
        allow[0] = False
        return httpx.Response(200, json=metadata(int(time.time())))
    with pytest.raises(PermissionError):
        radar.fetch_snapshot(radar.area_for(0, 0, 3), threading.Event(),
                             client_factory=lambda **kw: httpx.Client(transport=httpx.MockTransport(revoke), **kw))
    with pytest.raises(PermissionError):
        radar.fetch_snapshot(radar.area_for(0, 0, 3), threading.Event(), client_factory=factory)
    allow[0] = True
    assert radar.fetch_snapshot(radar.area_for(0, 0, 3), threading.Event(), client_factory=factory).failures


@pytest.fixture
def app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_actual_qt_radar_journey(app, monkeypatch):
    from PyQt6.QtCore import Qt, QPoint
    from PyQt6.QtTest import QTest
    from gui.native_radar import NativeRadarDialog, _image
    from gui.workbench import NativePreviewPane
    allow = [False]
    monkeypatch.setattr(radar, "permitted", lambda: allow[0])
    calls = []
    now = int(time.time())
    def fetch(area, cancel, selected):
        calls.append((area, selected))
        frames = radar.observations(metadata(now), now)
        chosen = next((x for x in frames if x.time == selected), frames[-1])
        return radar.RadarSnapshot(area, frames, chosen, tile("JPEG"), tile(), tile(),
                                   {"temperature_2m": 23, "relative_humidity_2m": 68}, (), now)
    monkeypatch.setattr(radar, "fetch_snapshot", fetch)
    dialog = NativeRadarDialog()
    dialog.show()
    try:
        assert not dialog.load.isEnabled()
        QTest.mouseClick(dialog.load, Qt.MouseButton.LeftButton)
        assert not calls
        allow[0] = True
        dialog.refresh_permission()
        dialog.lat.setText("not a coordinate")
        QTest.mouseClick(dialog.load, Qt.MouseButton.LeftButton)
        assert not calls and "valid latitude" in dialog.status.text()
        dialog.lat.setText("21.49")
        QTest.mouseClick(dialog.load, Qt.MouseButton.LeftButton)
        for _ in range(100):
            QTest.qWait(10)
            if not dialog._busy:
                break
        assert len(calls) == 1 and not dialog.map.echo.isNull()
        assert dialog.weather_fields["temperature_2m"][0].text() == "23 °C"
        assert "unknown" not in dialog.details.text().lower()
        assert dialog.history.count() == 2
        dialog.history.setCurrentIndex(1)
        dialog.history.activated.emit(1)
        for _ in range(100):
            QTest.qWait(10)
            if not dialog._busy:
                break
        assert calls[-1][1] == now-600
        for width, height in [(660,430), (820,580), (1280,720), (1920,1080)]:
            dialog.resize(width,height)
            app.processEvents()
            for widget in [dialog.load, dialog.clear, dialog.map, dialog.history, dialog.echo, dialog.coverage]:
                pos = widget.mapTo(dialog, QPoint())
                assert pos.x() >= 0 and pos.y() >= 0
                assert pos.x()+widget.width() <= dialog.width()
                assert pos.y()+widget.height() <= dialog.height()
        QTest.mouseClick(dialog.echo, Qt.MouseButton.LeftButton, pos=QPoint(8, dialog.echo.height()//2))
        assert not dialog.map.show_echo
        allow[0] = False
        dialog.refresh_permission()
        assert dialog.map.echo.isNull() and dialog.history.count() == 0
        assert dialog.weather_fields["temperature_2m"][0].text() == "—"
        assert not dialog.load.isEnabled()
        assert _image(tile(size=(257,256)), b"PNG").isNull()
        pane = NativePreviewPane()
        invoked = []
        monkeypatch.setattr(NativeRadarDialog, "exec", lambda *args: invoked.append(True) or 0)
        pane._radar_button.click()
        assert invoked == [True]
        pane.close()
    finally:
        dialog.close()


def test_late_result_does_not_reappear(app, monkeypatch):
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest
    from gui.native_radar import NativeRadarDialog
    monkeypatch.setattr(radar, "permitted", lambda: True)
    entered, release = threading.Event(), threading.Event()
    now = int(time.time())
    def fetch(area, cancel, stamp):
        entered.set()
        release.wait(2)
        return radar.RadarSnapshot(area, (), None, tile("JPEG"), b"", b"", {}, (), now)
    monkeypatch.setattr(radar, "fetch_snapshot", fetch)
    dialog = NativeRadarDialog()
    dialog.show()
    try:
        QTest.mouseClick(dialog.load, Qt.MouseButton.LeftButton)
        assert entered.wait(1)
        QTest.mouseClick(dialog.clear, Qt.MouseButton.LeftButton)
        assert dialog._cancel.is_set() and not dialog.load.isEnabled()
        release.set()
        for _ in range(100):
            QTest.qWait(10)
            if not dialog._busy:
                break
        assert dialog._snapshot is None and dialog.map.base.isNull()
        assert "Cleared" in dialog.status.text()
    finally:
        release.set()
        dialog.close()


def test_embedded_radar_lifecycle_and_late_result(app, monkeypatch):
    from PyQt6.QtTest import QTest
    from gui.workbench import NativePreviewPane
    allow = [True]
    monkeypatch.setattr(radar, "permitted", lambda: allow[0])
    entered, release = threading.Event(), threading.Event()
    calls = []
    now = int(time.time())

    def fetch(area, cancel, stamp):
        calls.append(cancel)
        if len(calls) == 2:
            entered.set()
            release.wait(2)
        return radar.RadarSnapshot(area, (), None, tile("JPEG"), tile(), b"",
                                   {"temperature_2m": 23}, (), now)

    monkeypatch.setattr(radar, "fetch_snapshot", fetch)
    pane = NativePreviewPane(personal_home=True)
    pane.resize(620, 500)
    pane.show()
    app.processEvents()
    try:
        assert pane._radar_panel is None
        assert pane._day_columns == 2
        pane._radar_button.click()
        QTest.qWait(20)
        panel = pane._radar_panel
        assert pane._pages.currentIndex() == 3
        assert not panel.isWindow() and panel.isVisible()
        assert panel.guard.isActive() and panel.load.isEnabled()
        assert not calls  # opening is not consent to publish coordinates
        panel.load.click()
        for _ in range(100):
            QTest.qWait(10)
            if not panel._busy:
                break
        assert len(calls) == 1 and not panel.map.base.isNull()
        assert panel.weather_fields["temperature_2m"][0].text() == "23 °C"
        allow[0] = False
        panel.refresh_permission()
        assert panel.map.base.isNull() and not panel.load.isEnabled()
        allow[0] = True
        panel.refresh_permission()
        panel.load.click()
        assert entered.wait(1)
        pane._radar_button.click()
        assert pane._pages.currentIndex() == 0
        assert not panel.guard.isActive() and calls[-1].is_set()
        release.set()
        for _ in range(100):
            QTest.qWait(10)
            if not panel._busy:
                break
        assert panel._snapshot is None and panel.map.base.isNull()
        pane._radar_button.click()
        assert panel.guard.isActive()
        pane.hide()
        assert not panel.guard.isActive() and not panel.load.isEnabled()
    finally:
        release.set()
        pane.close()
