"""Lightweight native radar: one tile per layer, no WebEngine or GPU requirement."""
from __future__ import annotations

from datetime import datetime, timezone
import threading
import time

from PyQt6.QtCore import Qt, QBuffer, QByteArray, QIODevice, QRectF, QPointF, QTimer, pyqtSignal
from PyQt6.QtGui import QImage, QImageReader, QPainter, QPen
from PyQt6.QtWidgets import (
    QDialog, QWidget, QLabel, QVBoxLayout, QHBoxLayout, QLineEdit, QPushButton,
    QComboBox, QSpinBox, QCheckBox, QScrollArea, QFormLayout, QFrame,
)

from core import native_radar as radar
from gui.theme import C, qcol
from gui.style import px_font, btn_css


def _image(data: bytes, fmt: bytes) -> QImage:
    """Check format and dimensions before decoding untrusted raster bytes."""
    if not data or len(data) > 512 * 1024:
        return QImage()
    buf = QBuffer()
    buf.setData(QByteArray(data))
    buf.open(QIODevice.OpenModeFlag.ReadOnly)
    reader = QImageReader(buf, fmt)
    size = reader.size()
    if size.width() != 256 or size.height() != 256:
        return QImage()
    return reader.read()


def _utc(stamp):
    return datetime.fromtimestamp(stamp, timezone.utc).strftime("%d %b %H:%M UTC")


class RadarMap(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(200, 200)
        self.setAccessibleName("Weather radar map with selected coordinate marker")
        self.reset()

    def reset(self):
        self.area = None
        self.base = self.echo = self.mask = QImage()
        self.show_echo = self.show_mask = True
        self.update()

    def set_snapshot(self, snap):
        self.area = snap.area
        self.base = _image(snap.base, b"JPEG")
        self.echo = _image(snap.radar, b"PNG")
        self.mask = _image(snap.coverage, b"PNG")
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), qcol(C.DARK))
        side = min(self.width()-20, self.height()-20)
        if side <= 0:
            return
        rect = QRectF((self.width()-side)/2, (self.height()-side)/2, side, side)
        if not self.area:
            p.setPen(qcol(C.TEXT_DIM))
            p.setFont(px_font(14))
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                       "Select Load latest to view observations")
            return
        if not self.base.isNull():
            p.drawImage(rect, self.base)
        if self.show_echo and not self.echo.isNull():
            p.setOpacity(.82)
            p.drawImage(rect, self.echo)
        if self.show_mask and not self.mask.isNull():
            p.setOpacity(.65)
            p.drawImage(rect, self.mask)
        p.setOpacity(1.)
        p.setPen(QPen(qcol(C.BORDER_B), 1))
        p.drawRect(rect)
        pt = QPointF(rect.left()+self.area.marker_x*side, rect.top()+self.area.marker_y*side)
        p.setPen(QPen(qcol(C.WHITE), 2))
        p.setBrush(qcol(C.PRI))
        p.drawEllipse(pt, 5, 5)
        if self.base.isNull() and self.echo.isNull():
            p.setPen(qcol(C.TEXT_DIM))
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, "No map or radar tile available")
        p.end()


class NativeRadarDialog(QDialog):
    result = pyqtSignal(int, object, str)

    def __init__(self, parent=None, *, embedded=False):
        super().__init__(parent)
        self._embedded = embedded
        self._embedded_active = False
        self.setWindowTitle("AYAT · Weather radar")
        if embedded:
            self.setWindowFlags(Qt.WindowType.Widget)
        else:
            self.setMinimumSize(660, 430)
            self.resize(960, 660)
        self.setFont(px_font(13))
        self.setStyleSheet(f"""
        QDialog, QScrollArea, QWidget#radarInfo {{background:{C.BG};color:{C.TEXT};}}
        QLabel {{color:{C.TEXT};}}
        QLineEdit,QSpinBox,QComboBox {{background:{C.PANEL};color:{C.WHITE};border:1px solid {C.BORDER};border-radius:5px;padding:5px;}}
        QCheckBox {{color:{C.TEXT};}}
        QScrollBar:vertical {{background:{C.DARK};width:10px;}}
        QScrollBar::handle:vertical {{background:{C.BORDER_B};min-height:28px;border-radius:4px;}}
        QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {{height:0;}}
        """)
        self._generation = 0
        self._cancel = threading.Event()
        self._busy = False
        self._snapshot = None
        root = QVBoxLayout(self)
        root.setContentsMargins(*( (6, 4, 6, 4) if embedded else (16, 12, 16, 12)))
        if embedded:
            root.setSpacing(5)
            self.setMinimumHeight(305)
        else:
            headline = QLabel("Weather intelligence")
            headline.setFont(px_font(22))
            root.addWidget(headline)
        desc = QLabel("Selected map area only · not device GPS. Load sends area to NASA GIBS, RainViewer and Open-Meteo.")
        desc.setWordWrap(True)
        root.addWidget(desc)
        row = QHBoxLayout()
        self.lat = QLineEdit("21.49")
        self.lat.setAccessibleName("Latitude")
        self.lon = QLineEdit("86.93")
        self.lon.setAccessibleName("Longitude")
        self.zoom = QSpinBox()
        self.zoom.setAccessibleName("Radar zoom")
        self.zoom.setRange(3, 7)
        self.zoom.setValue(6)
        self.zoom.setMaximumWidth(84)
        for name, widget in (("Lat", self.lat), ("Lon", self.lon), ("Zoom", self.zoom)):
            if embedded:
                widget.setMinimumWidth(48)
            row.addWidget(QLabel(name))
            row.addWidget(widget, 1)
        self.load = QPushButton("Load latest")
        self.load.setStyleSheet(btn_css("primary", align="center"))
        self.load.setMinimumHeight(32)
        self.load.clicked.connect(lambda: self.request())
        actions = QHBoxLayout() if embedded else row
        actions.addWidget(self.load)
        self.clear = QPushButton("Stop / clear")
        self.clear.setStyleSheet(btn_css("dim", align="center"))
        self.clear.setMinimumHeight(32)
        self.clear.clicked.connect(self.cancel)
        actions.addWidget(self.clear)
        root.addLayout(row)
        if embedded:
            root.addLayout(actions)
        body = QHBoxLayout()
        left = QVBoxLayout()
        self.map = RadarMap()
        if embedded:
            self.map.setMinimumSize(110, 140)
        left.addWidget(self.map, 1)
        layer = QHBoxLayout()
        self.echo = QCheckBox("Rain radar")
        self.coverage = QCheckBox("Coverage mask")
        for check in (self.echo, self.coverage):
            check.setChecked(True)
            layer.addWidget(check, 0, Qt.AlignmentFlag.AlignLeft)
            check.toggled.connect(self.layers)
        layer.addStretch()
        left.addLayout(layer)
        self.history = QComboBox()
        self.history.setAccessibleName("Radar observation history")
        self.history.setMinimumHeight(30)
        self.history.setPlaceholderText("Observation history · load first")
        self.history.setEnabled(False)
        self.history.activated.connect(self.select_history)
        left.addWidget(self.history)
        body.addLayout(left, 3)
        panel = QWidget()
        panel.setObjectName("radarInfo")
        info = QVBoxLayout(panel)
        info.setContentsMargins(4 if embedded else 12, 4, 4 if embedded else 8, 4)
        self.status = QLabel("Not loaded · Balasore starting coordinates")
        self.status.setWordWrap(True)
        self.status.setFont(px_font(15))
        info.addWidget(self.status)
        self.details = QLabel("Observation time: —\nData age: —\nCoverage: unknown\nMap: not loaded")
        self.details.setWordWrap(True)
        info.addWidget(self.details)
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        info.addWidget(line)
        caption = QLabel("Current weather · model data")
        caption.setFont(px_font(15))
        info.addWidget(caption)
        self.weather_fields = {}
        form = QFormLayout()
        for key, label, unit in (
            ("temperature_2m", "Temperature", "°C"), ("apparent_temperature", "Feels like", "°C"),
            ("relative_humidity_2m", "Humidity", "%"), ("wind_speed_10m", "Wind", "km/h"),
            ("wind_direction_10m", "Wind direction", "°"), ("wind_gusts_10m", "Gusts", "km/h"),
            ("surface_pressure", "Surface pressure", "hPa"), ("cloud_cover", "Cloud cover", "%"),
            ("precipitation", "Precipitation", "mm"), ("temperature_2m_max", "UTC day high", "°C"),
            ("temperature_2m_min", "UTC day low", "°C"), ("precipitation_probability_max", "UTC day rain chance", "%"),
        ):
            label_value = QLabel("—")
            form.addRow(label, label_value)
            self.weather_fields[key] = (label_value, unit)
        info.addLayout(form)
        self.weather_condition = QLabel("Conditions: —")
        self.weather_condition.setWordWrap(True)
        info.addWidget(self.weather_condition)
        self.weather_time = QLabel("Weather timestamp: —")
        self.weather_time.setWordWrap(True)
        info.addWidget(self.weather_time)
        source = QLabel("Sources: NASA Blue Marble (static satellite image), RainViewer (past radar), Open-Meteo (model weather). Dark mask means provider coverage unavailable. Blank/failed radar does not mean dry weather. Not an official warning service.")
        source.setWordWrap(True)
        info.addWidget(source)
        info.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setMinimumWidth(150 if embedded else 230)
        scroll.setWidget(panel)
        body.addWidget(scroll, 2)
        root.addLayout(body, 1)
        self.result.connect(self.finish)
        self.guard = QTimer(self)
        self.guard.timeout.connect(self.refresh_permission)
        if not embedded:
            self.guard.start(750)
        self.finished.connect(self.shutdown)
        self.refresh_permission()

    def _active(self):
        return not self._embedded or self._embedded_active

    def activate_embedded(self):
        if self._embedded and not self._embedded_active:
            self._embedded_active = True
            self.guard.start(750)
            self.refresh_permission()

    def deactivate_embedded(self):
        if self._embedded and self._embedded_active:
            self._embedded_active = False
            self.guard.stop()
            self.cancel()

    def layers(self, *_):
        self.map.show_echo = self.echo.isChecked()
        self.map.show_mask = self.coverage.isChecked()
        self.map.update()

    def refresh_permission(self):
        if not self._active():
            self.load.setEnabled(False)
            return
        allowed = radar.permitted()
        self.load.setEnabled(allowed and not self._busy)
        if not allowed:
            if self._snapshot or (self._busy and not self._cancel.is_set()):
                self.cancel()
            self.status.setText("Location access disabled or emergency stop active. Review AYAT security settings.")
        elif self._snapshot and self._snapshot.selected:
            self.update_details(self._snapshot)

    def cancel(self):
        self._generation += 1
        self._cancel.set()
        self._snapshot = None
        self.map.reset()
        self.history.clear()
        self.history.setEnabled(False)
        self.details.setText("Observation time: —\nData age: —\nCoverage: unknown\nMap: not loaded")
        self.weather_time.setText("Weather timestamp: —")
        self.weather_condition.setText("Conditions: —")
        for label, _unit in self.weather_fields.values():
            label.setText("—")
        self.status.setText("Cleared · no observations")
        self.load.setEnabled(self._active() and radar.permitted() and not self._busy)

    def shutdown(self, *_):
        self.guard.stop()
        self.cancel()

    def select_history(self, _index):
        if self.history.currentData() is not None:
            self.request(self.history.currentData())

    def request(self, stamp=None):
        if self._busy or not self._active() or not radar.permitted():
            self.refresh_permission()
            return
        try:
            area = radar.area_for(float(self.lat.text()), float(self.lon.text()), self.zoom.value())
        except (ValueError, OverflowError):
            self.status.setText("Enter valid latitude ±85 and longitude ±180.")
            return
        self.cancel()
        self._busy = True
        self.load.setEnabled(False)
        self.status.setText("Fetching observations from public sources…")
        cancel = self._cancel = threading.Event()
        gen = self._generation
        def work():
            snap, message = None, "Radar request unavailable"
            try:
                snap = radar.fetch_snapshot(area, cancel, stamp)
            except Exception as exc:
                message = f"Radar unavailable ({type(exc).__name__})"
            try:
                self.result.emit(gen, snap, message)
            except RuntimeError:
                pass
        threading.Thread(target=work, daemon=True, name="ayat-native-radar").start()

    def update_details(self, snap):
        age = max(0, int(time.time())-snap.selected.time)//60 if snap.selected else None
        observed = _utc(snap.selected.time) if snap.selected else "Unavailable"
        coverage = "Mask loaded; local coverage not certified" if not self.map.mask.isNull() else "Unknown / unavailable"
        self.details.setText(f"Selected area: {snap.area.lat:.3f}, {snap.area.lon:.3f}\n"
                             f"Zoom: {snap.area.zoom} · tile {snap.area.x}/{snap.area.y}\n"
                             f"Observation: {observed}\n"
                             f"Age: {str(age)+' min' if age is not None else '—'}"
                             f"{' · stale (>3 h)' if age is not None and age > 180 else ''}\n"
                             f"Coverage: {coverage}\n"
                             f"Satellite: {'Loaded (static)' if not self.map.base.isNull() else 'Unavailable'}\n"
                             f"Radar tile: {'Loaded' if not self.map.echo.isNull() else 'Unavailable'}\n"
                             f"Retrieved: {_utc(snap.retrieved_at)}")

    def finish(self, generation, snap, status):
        self._busy = False
        if generation != self._generation or not self._active() or not radar.permitted():
            self.refresh_permission()
            return
        if snap is None:
            self.status.setText(status)
            self.refresh_permission()
            return
        self._snapshot = snap
        self.map.set_snapshot(snap)
        self.layers()
        self.history.clear()
        for frame in reversed(snap.frames):
            self.history.addItem(_utc(frame.time), frame.time)
        if snap.selected:
            self.history.setCurrentIndex(self.history.findData(snap.selected.time))
        self.history.setEnabled(bool(snap.frames))
        for key, (label, unit) in self.weather_fields.items():
            val = snap.weather.get(key)
            label.setText(f"{val:g} {unit}" if val is not None else "—")
        self.weather_time.setText("Weather timestamp: " + snap.weather.get("time_utc", "Unavailable") + (" UTC" if snap.weather.get("time_utc") else ""))
        code = snap.weather.get("weather_code")
        conditions = {0: "Clear", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
                      45: "Fog", 48: "Rime fog", 51: "Light drizzle", 53: "Drizzle",
                      55: "Dense drizzle", 56: "Freezing drizzle", 57: "Freezing drizzle",
                      61: "Light rain", 63: "Rain", 65: "Heavy rain", 66: "Freezing rain",
                      67: "Freezing rain", 71: "Light snow", 73: "Snow", 75: "Heavy snow",
                      77: "Snow grains", 80: "Light showers", 81: "Showers",
                      82: "Heavy showers", 85: "Snow showers", 86: "Heavy snow showers",
                      95: "Thunderstorm", 96: "Thunderstorm with hail", 99: "Thunderstorm with hail"}
        self.weather_condition.setText("Conditions: " + conditions.get(code, "Unknown"))
        failures = list(snap.failures)
        if self.map.base.isNull() and "Satellite" not in failures:
            failures.append("Satellite image invalid")
        if self.map.echo.isNull() and "Radar tile" not in failures:
            failures.append("Radar image unavailable")
        if self.map.mask.isNull() and "Coverage mask" not in failures:
            failures.append("Coverage unavailable")
        if not snap.weather and "Weather" not in failures:
            failures.append("Weather data unavailable")
        self.status.setText("Partial data: " + ", ".join(failures) if failures else "Source responses loaded · verify local coverage")
        self.update_details(snap)
        self.refresh_permission()
