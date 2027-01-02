"""Native, on-demand preview and bounded 3D-projected companion sphere."""
from __future__ import annotations

import math
import threading

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QPainter, QPen, QPixmap, QRadialGradient
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSizePolicy,
)

from gui.theme import C, qcol
from gui.style import px_font, with_alpha, btn_css


def sphere_points(count: int, phase: float, amplitude: float):
    """Fibonacci sphere, rotated in 3D and depth-sorted for software projection."""
    count = max(12, min(320, int(count)))
    amp = max(0., min(1., float(amplitude)))
    c, s = math.cos(phase), math.sin(phase)
    points = []
    for i in range(count):
        y = 1 - 2 * (i + .5) / count
        r = math.sqrt(max(0., 1 - y*y))
        angle = i * 2.399963229728653
        x, z = r * math.cos(angle), r * math.sin(angle)
        x, z = c*x + s*z, -s*x + c*z
        # A small signal-driven displacement; never fabricated as audio.
        pulse = 1 + .12 * amp * math.sin(i * .31 + phase * 3)
        points.append((x*pulse, y*pulse, z))
    return sorted(points, key=lambda point: point[2])


def paint_sphere(p: QPainter, width: int, height: int, phase: float,
                 amplitude: float, state: str, count: int) -> None:
    p.fillRect(QRectF(0, 0, width, height), qcol(C.PANEL))
    cx, cy = width/2, height*.45
    radius = max(1., min(width*.35, height*.32))
    halo = QRadialGradient(cx-radius*.25, cy-radius*.25, radius*1.7)
    halo.setColorAt(0, qcol(C.PANEL2))
    halo.setColorAt(1, qcol(C.PANEL))
    p.setPen(QPen(qcol(C.BORDER), 1))
    p.setBrush(QBrush(halo))
    p.drawEllipse(QPointF(cx, cy), radius*1.12, radius*1.12)
    # A shaded solid interior makes the depth-projected surface legible.
    shading = QRadialGradient(cx-radius*.35, cy-radius*.4, radius*1.4)
    from gui.look import LOOK
    shading.setColorAt(0, with_alpha(C.BORDER_B, min(1., .35+.5*LOOK.glow)))
    shading.setColorAt(.55, qcol(C.PANEL2))
    shading.setColorAt(1, qcol(C.DARK))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(shading))
    p.drawEllipse(QPointF(cx, cy), radius*.93, radius*.93)
    col = C.PRI
    if state in ("STOPPED", "MIC BLOCKED", "MUTED"):
        col = C.MUTED_C
    elif state == "LISTENING":
        col = C.GREEN
    elif state == "SPEAKING":
        col = C.ACC2
    for x, y, depth in sphere_points(count, phase, amplitude):
        scale = 1 / (1 - .16*depth)
        p.setBrush(QBrush(with_alpha(col, .27 + .65*(depth+1)/2)))
        size = max(1.0, radius/60*(1+.4*depth))
        p.drawEllipse(QPointF(cx+x*radius*scale, cy+y*radius*scale), size, size)
    p.setPen(QPen(qcol(C.TEXT_DIM), 1))
    p.setFont(px_font(11, spacing=.2))
    p.drawText(QRectF(0, 12, width, 22), Qt.AlignmentFlag.AlignCenter, "Intelligence core")
    p.setFont(px_font(13, spacing=.4))
    p.setPen(QPen(qcol(C.WHITE)))
    p.drawText(QRectF(0, height-62, width, 24), Qt.AlignmentFlag.AlignCenter,
               p.fontMetrics().elidedText(state.title(), Qt.TextElideMode.ElideRight, max(1, width-16)))
    # Level bar is the measured input/playback signal, not a simulated waveform.
    bar_w = min(130., width*.65)
    bar = QRectF(cx-bar_w/2, height-27, bar_w, 4)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(qcol(C.BORDER)))
    p.drawRoundedRect(bar, 2, 2)
    p.setBrush(QBrush(qcol(col)))
    p.drawRoundedRect(QRectF(bar.x(), bar.y(), bar.width()*max(0.,min(1.,amplitude)), 4), 2, 2)


class NativePreviewPane(QWidget):
    """One explicit, permission-gated loopback snapshot; no remote browsing or polling."""
    _result = pyqtSignal(int, bytes, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ayatNativePreview")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setMinimumWidth(180)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setStyleSheet(
            f"QWidget#ayatNativePreview {{background:{C.PANEL};border:1px solid {C.BORDER};border-radius:12px;}}"
            f"QLabel {{color:{C.TEXT};background:transparent;}}"
            f"QLineEdit {{background:{C.BG};color:{C.WHITE};border:1px solid {C.BORDER};border-radius:5px;padding:5px;}}"
        )
        self._generation = 0
        self._busy = False
        self._frame = QPixmap()
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(7)
        title = QLabel("Browser preview")
        title.setFont(px_font(16))
        header = QHBoxLayout()
        header.addWidget(title, 1)
        tools = QPushButton("Explore")
        tools.setStyleSheet(btn_css("dim", align="center"))
        tools.clicked.connect(self.open_extensions)
        header.addWidget(tools)
        root.addLayout(header)
        self._image = QLabel("No browser frame captured\nEnter a local browser tab ID, then Capture.")
        self._image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._image.setWordWrap(True)
        self._image.setMinimumSize(1, 55)
        self._image.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self._image.setStyleSheet(f"background:{C.BG};border-radius:7px;color:{C.TEXT_DIM};")
        root.addWidget(self._image, 1)
        self._target = QLineEdit()
        self._target.setPlaceholderText("Browser tab target ID")
        self._target.setAccessibleName("Browser tab target ID")
        root.addWidget(self._target)
        row = QHBoxLayout()
        self._port = QLineEdit("9222")
        self._port.setAccessibleName("Local debugging port")
        self._port.setMaximumWidth(64)
        self._capture = QPushButton("Capture")
        self._capture.setStyleSheet(btn_css("primary", align="center"))
        self._capture.setMinimumHeight(28)
        self._capture.clicked.connect(self.capture)
        clear = QPushButton("Clear")
        clear.setStyleSheet(btn_css("dim", align="center"))
        clear.setMinimumHeight(28)
        clear.clicked.connect(self.clear)
        row.addWidget(self._port)
        row.addWidget(self._capture, 1)
        row.addWidget(clear)
        root.addLayout(row)
        self._status = QLabel("Read-only • local browser only")
        self._status.setWordWrap(True)
        self._status.setFont(px_font(11))
        root.addWidget(self._status)
        self._radar_button = QPushButton("Weather radar")
        self._radar_button.setAccessibleName("Open native weather radar")
        self._radar_button.setStyleSheet(btn_css("primary", align="center"))
        self._radar_button.setMinimumHeight(30)
        self._radar_button.clicked.connect(self.open_radar)
        root.addWidget(self._radar_button)
        self._result.connect(self._finish)

    def open_radar(self):
        from gui.native_radar import NativeRadarDialog
        dialog = NativeRadarDialog(self)
        dialog.exec()
        dialog.deleteLater()

    def open_extensions(self):
        from gui.extension_panel import ExtensionPanel
        dialog = ExtensionPanel(self)
        dialog.exec()
        dialog.deleteLater()

    @staticmethod
    def permitted():
        from core.security_hub import is_permitted, is_emergency_stopped
        try:
            return (not is_emergency_stopped() and is_permitted("screen_capture_enabled")
                    and is_permitted("browser_control_enabled"))
        except Exception:
            return False

    def refresh_privacy(self):
        allowed = self.permitted()
        if not allowed and (not self._frame.isNull() or self._busy):
            self.clear()
            self._status.setText("Screen capture disabled")
        self._capture.setEnabled(allowed and not self._busy)

    def clear(self):
        self._generation += 1
        self._frame = QPixmap()
        self._image.clear()
        self._image.setText("No browser frame captured\nEnter a local browser tab ID, then Capture.")
        self._status.setText("Read-only • local browser only")

    def capture(self):
        if self._busy or not self.permitted():
            self.refresh_privacy()
            return
        from core.cdp_preview import browser_config
        try:
            cfg = browser_config(int(self._port.text()), self._target.text().strip())
        except (ValueError, TypeError):
            self._status.setText("Enter a valid local port and tab target ID")
            return
        self._busy = True
        self._capture.setEnabled(False)
        self.clear()
        gen = self._generation
        self._status.setText("Capturing local browser…")

        def work():
            data, status = b"", "Capture unavailable"
            try:
                from core.cdp_preview import capture_browser_sync
                if self.permitted():
                    result = capture_browser_sync(cfg)
                    if self.permitted():
                        data, status = result["bytes"], "Snapshot captured"
            except Exception as exc:
                status = f"Capture unavailable ({type(exc).__name__})"
            try:
                self._result.emit(gen, data, status)
            except RuntimeError:
                pass  # the window closed while the bounded worker completed

        threading.Thread(target=work, daemon=True, name="ayat-preview-frame").start()

    def _finish(self, generation, data, status):
        self._busy = False
        if generation == self._generation and self.permitted():
            if data and self._frame.loadFromData(data, "JPEG"):
                self._scale_frame()
                self._status.setText(status)
            else:
                self._status.setText(status if not data else "Invalid preview frame")
        self.refresh_privacy()

    def _scale_frame(self):
        if not self._frame.isNull():
            self._image.setPixmap(self._frame.scaled(
                self._image.size(), Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._scale_frame()
