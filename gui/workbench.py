"""Native, on-demand preview and bounded 3D-projected companion sphere."""
from __future__ import annotations

import math
import threading

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QBrush, QPainter, QPen, QPixmap, QRadialGradient, QFont, QLinearGradient, QImage
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QLineEdit, QPushButton, QSizePolicy,
    QStackedWidget, QScrollArea, QFrame, QSplitter, QComboBox,
)

from gui.theme import C, qcol
from core.command_theme import globe_style
from gui.style import px_font, with_alpha, btn_css, scroll_css


from core.dashboard_view import finite_number, overview_columns, permission_summary, sphere_points, system_summary


def companion_globe_geometry(width, height):
    strip = width >= 370 and height <= width * .58
    cx, cy = (max(66., min(height*.66, width*.28)), height*.50) if strip else (width/2, height*.45)
    radius = max(1., min(width*.28, height*(.43 if strip else .32)))
    return strip, cx, cy, radius


def paint_sphere(p: QPainter, width: int, height: int, phase: float,
                 amplitude: float, state: str, count: int, readouts=None,
                 *, history=(), longitude=None, latitude=18.0) -> None:
    p.fillRect(QRectF(0, 0, width, height), qcol(C.BG))
    surface = QLinearGradient(0, 0, width, height)
    surface.setColorAt(0, qcol(C.PANEL2))
    surface.setColorAt(1, qcol(C.BG))
    p.setPen(QPen(qcol(C.BORDER), 1))
    p.setBrush(surface)
    instrument_style = globe_style(C.PRI)
    tech = instrument_style != "natural"
    card = QRectF(.5, .5, max(0, width-1), max(0, height-1))
    if tech:
        p.drawRect(card)
        # Original instrument framing. These corner brackets are decorative
        # reference guides, never alerts or measured values.
        p.setPen(QPen(qcol(C.PRI), 1.4))
        for x, dx in ((1., 1.), (width-1., -1.)):
            for y, dy in ((1., 1.), (height-1., -1.)):
                p.drawLine(QPointF(x, y), QPointF(x+dx*14, y))
                p.drawLine(QPointF(x, y), QPointF(x, y+dy*10))
    else:
        p.drawRoundedRect(card, 14, 14)
    # Landscape companion strip: animate a compact core and give real state
    # and telemetry the larger share of the space. TV keeps the full orb.
    strip, cx, cy, radius = companion_globe_geometry(width, height)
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
    if state in ("STOPPED", "STOPPING", "MIC BLOCKED", "MUTED", "NO ENGINE"):
        col = C.MUTED_C
    elif state == "LISTENING":
        col = C.GREEN
    elif state == "SPEAKING":
        col = C.ACC2
    # Restrained orbital rings show the projected depth; signal level only
    # changes the radius and opacity, never fabricates speech samples.
    p.setBrush(Qt.BrushStyle.NoBrush)
    orbit = radius * (1.13 + .06 * max(0., min(1., amplitude)))
    p.setPen(QPen(with_alpha(col, .35 + .45*amplitude), 1.2))
    p.drawEllipse(QPointF(cx, cy), orbit, orbit)
    if tech:
        # A static angular scale locates the rotating map, not the owner.
        ring = radius*1.09
        for i in range(72):
            angle = math.radians(i*5)
            inner = ring - (6 if i % 6 == 0 else 3)
            p.setPen(QPen(with_alpha(C.PRI if i % 6 == 0 else C.BORDER_B, .85), 1))
            p.drawLine(QPointF(cx+inner*math.cos(angle), cy+inner*math.sin(angle)),
                       QPointF(cx+ring*math.cos(angle), cy+ring*math.sin(angle)))
        p.setPen(QPen(with_alpha(C.PRI, .75), 2.2))
        p.drawArc(QRectF(cx-orbit, cy-orbit, orbit*2, orbit*2), 22*16, 37*16)
        p.drawArc(QRectF(cx-orbit, cy-orbit, orbit*2, orbit*2), 202*16, 26*16)
    p.save()
    p.translate(cx, cy)
    p.rotate(-28)
    p.setPen(QPen(with_alpha(col, .22 + .35*amplitude), 1.0))
    p.drawEllipse(QPointF(0,0), orbit, orbit*.38)
    p.restore()
    # Latitude rings provide a readable 3D structure without a WebGL context.
    p.setPen(QPen(with_alpha(col, .19 + .12 * amplitude), 0.8))
    for ring_lat in (-0.55, 0., 0.55):
        half = radius * math.sqrt(1 - ring_lat*ring_lat)
        p.drawEllipse(QPointF(cx, cy + ring_lat*radius*.80), half, half*.21)
    # The outer segmented ring is a measured amplitude instrument.
    # Dark segments are scale marks, active segments represent audio only.
    level = max(0., min(1., amplitude))
    instrument = radius*1.13
    rect = QRectF(cx-instrument, cy-instrument, instrument*2, instrument*2)
    for i in range(36):
        p.setPen(QPen(with_alpha(col, .78 if i < round(level*36) else .13), 2.0))
        p.drawArc(rect, int((90-i*10)*16), -int(6*16))
    # Actual offline historical Earth imagery; never a weather map or GPS.
    globe_ok = False
    try:
        from core.globe_projection import globe_frame, view_angles
        size = 128 if count <= 96 else 192 if count <= 240 else 256
        lon, lat = view_angles(phase, longitude, latitude)
        pixels = globe_frame(size, lon, lat, instrument_style)
        image = QImage(pixels, size, size, size*4, QImage.Format.Format_RGBA8888) if pixels is not None else QImage()
        if not image.isNull():
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            p.drawImage(QRectF(cx-radius, cy-radius, radius*2, radius*2), image)
            globe_ok = True
    except (OSError, ValueError, ImportError, RuntimeError):
        # The existing depth-projected core is the graceful offline fallback.
        pass
    if not globe_ok:
        p.setPen(Qt.PenStyle.NoPen)
        for x, y, depth in sphere_points(count, phase, amplitude):
            scale = 1 / (1 - .16*depth)
            p.setBrush(QBrush(with_alpha(col, .27 + .65*(depth+1)/2)))
            size = max(1.0, radius/60*(1+.4*depth))
            p.drawEllipse(QPointF(cx+x*radius*scale, cy+y*radius*scale), size, size)
    if strip:
        left = min(width-104., cx+radius*1.18+22)
        room = max(1, width-left-20)
        spacious = height >= 210 and room >= 280
        top = 25 if spacious else 10
        p.setPen(QPen(qcol(C.TEXT_DIM)))
        p.setFont(px_font(11, spacing=.4))
        p.drawText(QRectF(left, top, room, 18), Qt.AlignmentFlag.AlignVCenter,
                   "EARTH · OFFLINE IMAGERY" if globe_ok else "INTELLIGENCE CORE")
        p.setFont(px_font(36 if spacious else 28 if height >= 150 else 23 if height >= 120 else 18, QFont.Weight.DemiBold))
        p.setPen(QPen(qcol(C.WHITE)))
        p.drawText(QRectF(left, top+22, room, 44 if spacious else 32), Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(state.title(), Qt.TextElideMode.ElideRight, int(room)))
        level_top = top + (73 if spacious else 52)
        p.setFont(px_font(12 if spacious else 11))
        p.setPen(QPen(qcol(C.TEXT_DIM)))
        p.drawText(QRectF(left, level_top, room, 16), Qt.AlignmentFlag.AlignVCenter,
                   f"Measured audio level · {max(0., min(1., amplitude))*100:.0f}%")
        # Actual envelope samples, expanded on large displays. Silence is
        # a flat trace, not artificial sound activity.
        bar_w = min(room, 560. if spacious else 350.)
        samples = tuple(history)[-32:] or (amplitude,)
        samples = (0.,)*(32-len(samples)) + samples
        step = bar_w / 32
        baseline = level_top + (min(65, max(24, height-190)) if spacious else 27)
        peak_h = max(8, baseline-level_top-18)
        p.setPen(QPen(with_alpha(C.BORDER_B, .55), 1))
        p.drawLine(QPointF(left, baseline), QPointF(left+bar_w, baseline))
        p.setPen(Qt.PenStyle.NoPen)
        for i, value in enumerate(samples):
            measured = max(0., min(1., value))
            h = max(1., measured*peak_h)
            p.setBrush(QBrush(with_alpha(col, .35+.65*measured)))
            p.drawRoundedRect(QRectF(left+i*step, baseline-h, max(1.,step-3), h), 1, 1)
        if readouts and spacious:
            cpu, mem, net = readouts
            values = (("CPU", f"{cpu:.0f}%"), ("System RAM", f"{mem:.0f}%"), ("Network", str(net)))
            tile_w = min(170., (room-16)/3)
            tile_y = height-67
            for i, (caption, value) in enumerate(values):
                x = left+i*(tile_w+8)
                p.setPen(QPen(qcol(C.BORDER), 1))
                p.setBrush(QBrush(qcol(C.PANEL)))
                p.drawRoundedRect(QRectF(x,tile_y,tile_w,48), 7,7)
                p.setPen(QPen(qcol(C.TEXT_DIM))); p.setFont(px_font(10))
                p.drawText(QRectF(x+9,tile_y+4,tile_w-18,14), Qt.AlignmentFlag.AlignLeft, caption)
                p.setPen(QPen(qcol(C.WHITE))); p.setFont(px_font(16,QFont.Weight.DemiBold))
                p.drawText(QRectF(x+9,tile_y+19,tile_w-18,23), Qt.AlignmentFlag.AlignLeft,
                           p.fontMetrics().elidedText(value, Qt.TextElideMode.ElideRight, int(tile_w-18)))
        elif readouts and height >= 109:
            cpu, mem, net = readouts
            p.setFont(px_font(10))
            p.setPen(QPen(qcol(C.TEXT_DIM)))
            line = f"CPU {cpu:.0f}%  ·  RAM {mem:.0f}%  ·  NET {net}"
            p.drawText(QRectF(left, height-24, room, 16), Qt.AlignmentFlag.AlignVCenter,
                       p.fontMetrics().elidedText(line, Qt.TextElideMode.ElideRight, int(room)))
        if globe_ok and height >= 150 and (not spacious or height >= 250):
            p.setPen(QPen(qcol(C.TEXT_DIM)))
            p.setFont(px_font(10))
            y = height-88 if spacious else height-46
            p.drawText(QRectF(left, y, room, 16), Qt.AlignmentFlag.AlignVCenter,
                       p.fontMetrics().elidedText("Drag to inspect Earth · double-click to reset rotation", Qt.TextElideMode.ElideRight, int(room)))
        return
    p.setPen(QPen(qcol(C.TEXT_DIM), 1))
    p.setFont(px_font(11, spacing=.2))
    p.drawText(QRectF(0, 12, width, 22), Qt.AlignmentFlag.AlignCenter, "Earth · static imagery" if globe_ok else "Intelligence core")
    p.setFont(px_font(16, QFont.Weight.DemiBold, spacing=.2))
    p.setPen(QPen(qcol(C.WHITE)))
    p.drawText(QRectF(0, height-68, width, 24), Qt.AlignmentFlag.AlignCenter,
               p.fontMetrics().elidedText(state.title(), Qt.TextElideMode.ElideRight, max(1, width-16)))
    p.setFont(px_font(10))
    p.setPen(QPen(qcol(C.TEXT_DIM)))
    p.drawText(QRectF(0, height-39, width, 12), Qt.AlignmentFlag.AlignCenter, "Audio level")
    # Level bar is the measured input/playback signal, not a simulated waveform.
    bar_w = min(130., width*.65)
    bar = QRectF(cx-bar_w/2, height-21, bar_w, 4)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(qcol(C.BORDER)))
    p.drawRoundedRect(bar, 2, 2)
    p.setBrush(QBrush(qcol(col)))
    p.drawRoundedRect(QRectF(bar.x(), bar.y(), bar.width()*max(0.,min(1.,amplitude)), 4), 2, 2)


class NativePreviewPane(QWidget):
    """Permission-gated local viewport preview; no remote browsing or implicit monitoring."""
    _result = pyqtSignal(int, bytes, str)
    _tabs_result = pyqtSignal(int, object, str)
    DUAL_MIN_WIDTH = 820
    section_requested = pyqtSignal(int)
    voice_requested = pyqtSignal()
    provider_requested = pyqtSignal()
    camera_requested = pyqtSignal()
    routine_requested = pyqtSignal(str)
    task_requested = pyqtSignal(str)

    def __init__(self, parent=None, *, personal_home=False):
        super().__init__(parent)
        self.setObjectName("ayatNativePreview")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setMinimumWidth(180)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setStyleSheet(
            f"QWidget#ayatNativePreview {{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 {C.PANEL2},stop:1 {C.PANEL});border:1px solid {C.BORDER_B};border-radius:3px;}}"
            f"QLabel {{color:{C.TEXT};background:transparent;}}"
            f"QLineEdit,QComboBox {{background:{C.BG};color:{C.WHITE};border:1px solid {C.BORDER};border-radius:3px;padding:5px;}}"
        )
        self._generation = 0
        self._busy = False
        self._frame = QPixmap()
        self._personal_home = personal_home
        self._radar_panel = None
        self._radar_page = None
        self._dual = None
        self._dual_slots = []
        root = QVBoxLayout(self)
        root.setContentsMargins(9, 7, 9, 7)
        root.setSpacing(5)
        self._title = QLabel("Today" if personal_home else "Browser preview")
        self._title.setFont(px_font(19, QFont.Weight.DemiBold))
        header = QHBoxLayout()
        header.setSpacing(5)
        self._title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        header.addWidget(self._title, 1)
        if personal_home:
            self._view_button = QPushButton("Browser")
            self._view_button.setAccessibleName("Switch between home and browser preview")
            self._view_button.setMinimumHeight(30)
            self._view_button.setStyleSheet(btn_css("dim", align="center"))
            self._view_button.clicked.connect(self._toggle_view)
            header.addWidget(self._view_button)
            self._services_button = QPushButton("Services")
            self._services_button.setAccessibleName("Open all service sections")
            self._services_button.setMinimumHeight(30)
            self._services_button.setStyleSheet(btn_css("dim", align="center"))
            self._services_button.clicked.connect(self._toggle_services)
            header.addWidget(self._services_button)
        self._radar_button = QPushButton("Radar" if personal_home else "Weather radar")
        self._radar_button.setAccessibleName("Open native weather radar")
        self._radar_button.setStyleSheet(btn_css("primary", align="center"))
        self._radar_button.setMinimumHeight(30)
        self._radar_button.clicked.connect(self._toggle_radar if personal_home else self.open_radar)
        if personal_home:
            header.addWidget(self._radar_button)
            self._dual_button = QPushButton("Dual view")
            self._dual_button.setAccessibleName("Show browser and weather radar side by side")
            self._dual_button.setMinimumHeight(30)
            self._dual_button.setStyleSheet(btn_css("dim", align="center"))
            self._dual_button.clicked.connect(self._toggle_dual)
            self._dual_button.hide()
            header.addWidget(self._dual_button)
        tools = QPushButton("Explore")
        tools.setStyleSheet(btn_css("dim", align="center"))
        tools.clicked.connect(self.open_extensions)
        header.addWidget(tools)
        root.addLayout(header)
        self._pages = QStackedWidget()
        root.addWidget(self._pages, 1)
        if personal_home:
            self._pages.addWidget(self._make_home())
        browser = self._browser_page = QWidget()
        browser.setStyleSheet("background:transparent;")
        browser_layout = QVBoxLayout(browser)
        browser_layout.setContentsMargins(0, 0, 0, 0)
        browser_layout.setSpacing(7)
        self._pages.addWidget(browser)
        self._image = QLabel("No browser frame captured\nFind a local browser tab or enter its ID, then Capture.")
        self._image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._image.setWordWrap(True)
        self._image.setMinimumSize(1, 55)
        self._image.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self._image.setStyleSheet(f"background:{C.BG};border-radius:7px;color:{C.TEXT_DIM};")
        browser_layout.addWidget(self._image, 1)
        self._target = QLineEdit()
        self._target.setPlaceholderText("Browser tab target ID")
        self._target.setAccessibleName("Browser tab target ID")
        browser_layout.addWidget(self._target)
        self._tabs = QComboBox()
        self._tabs.setAccessibleName("Discovered local browser tabs")
        self._tabs.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self._tabs.setMinimumContentsLength(10)
        self._tabs.setMinimumHeight(28)
        self._tabs.setPlaceholderText("Select a local tab")
        self._tabs.activated.connect(self._choose_tab)
        self._tabs.hide()
        browser_layout.addWidget(self._tabs)
        row = QHBoxLayout()
        self._port = QLineEdit("9222")
        self._port.setAccessibleName("Local debugging port")
        self._port.setMaximumWidth(64)
        self._capture = QPushButton("Capture")
        self._capture.setStyleSheet(btn_css("primary", align="center"))
        self._capture.setMinimumHeight(28)
        self._capture.clicked.connect(lambda _checked=False: self.capture())
        clear = QPushButton("Clear")
        clear.setStyleSheet(btn_css("dim", align="center"))
        clear.setMinimumHeight(28)
        clear.clicked.connect(lambda _checked=False: self.clear())
        row.addWidget(self._port)
        self._discover = QPushButton("Find tabs")
        self._discover.setAccessibleName("Find available tabs on the selected local debugging port")
        self._discover.setStyleSheet(btn_css("dim", align="center"))
        self._discover.setMinimumHeight(28)
        self._discover.clicked.connect(self.discover_tabs)
        row.addWidget(self._discover)
        row.addWidget(self._capture, 1)
        self._live_button = QPushButton("Live")
        self._live_button.setAccessibleName("Start or stop periodic local browser snapshots")
        self._live_button.setToolTip("Explicit opt-in. Updates at most once every two seconds while visible.")
        self._live_button.setStyleSheet(btn_css("dim", align="center"))
        self._live_button.setMinimumHeight(28)
        self._live_button.clicked.connect(self._toggle_live)
        row.addWidget(self._live_button)
        row.addWidget(clear)
        browser_layout.addLayout(row)
        self._status = QLabel("Read-only • local browser only")
        self._status.setWordWrap(True)
        self._status.setFont(px_font(11))
        browser_layout.addWidget(self._status)
        if personal_home:
            self._pages.addWidget(self._make_services())
        else:
            root.addWidget(self._radar_button)
        self._result.connect(self._finish)
        self._tabs_result.connect(self._finish_tabs)
        self._live_timer = QTimer(self)
        self._live_timer.setInterval(2000)
        self._live_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._live_timer.timeout.connect(self._live_tick)
        self._port.textChanged.connect(self._port_changed)
        self._target.textChanged.connect(self._target_changed)
        self.refresh_privacy()

    def _select_page(self, index):
        if index not in (1, 4) and self._live_timer.isActive():
            self.clear()
        if self._dual is not None and index != 4:
            self._leave_dual()
        if index not in (3, 4) and self._radar_panel is not None:
            self._radar_panel.deactivate_embedded()
        self._pages.setCurrentIndex(index)
        self._title.setText(("Today", "Browser", "Services", "Weather radar", "Dual workbench")[index])
        self._view_button.setText("Home" if index == 1 else "Browser")
        self._services_button.setText("Home" if index == 2 else "Services")
        self._radar_button.setText("Home" if index == 3 else "Radar")
        self._dual_button.setText("Home" if index == 4 else "Dual view")
        if index in (3, 4) and self.isVisible():
            self._radar_panel.activate_embedded()
        self.refresh_privacy()
        self._scale_frame()

    def _toggle_view(self):
        self._select_page(0 if self._pages.currentIndex() == 1 else 1)

    def _toggle_services(self):
        self._select_page(0 if self._pages.currentIndex() == 2 else 2)

    def _ensure_radar(self):
        if self._radar_panel is None:
            from gui.native_radar import NativeRadarDialog
            scroll, box = self._scroll_page()
            self._radar_panel = NativeRadarDialog(embedded=True)
            box.addWidget(self._radar_panel, 1)
            full = QPushButton("Open full radar window")
            full.setStyleSheet(btn_css("dim", align="center"))
            full.setMinimumHeight(30)
            full.clicked.connect(self.open_radar)
            box.addWidget(full)
            self._radar_page = scroll
            self._pages.addWidget(scroll)

    def _toggle_radar(self):
        if self._pages.currentIndex() == 3:
            self._select_page(0)
            return
        self._ensure_radar()
        self._select_page(3)

    def _toggle_dual(self):
        if self._dual is not None:
            self._select_page(0)
            return
        if self.width() < self.DUAL_MIN_WIDTH:
            return
        self._ensure_radar()
        splitter = QSplitter(Qt.Orientation.Horizontal, self._pages)
        splitter.setChildrenCollapsible(False)
        splitter.setOpaqueResize(False)
        splitter.setHandleWidth(7)
        splitter.splitterMoved.connect(lambda *_: self._scale_frame())
        # Keep the existing page indices stable; move the same real widgets,
        # not duplicate browser connections or radar workers.
        for index, page in ((1, self._browser_page), (3, self._radar_page)):
            slot = QWidget(self._pages)
            self._pages.insertWidget(index, slot)
            self._pages.removeWidget(page)
            splitter.addWidget(page)
            self._dual_slots.append((index, page, slot))
        self._dual = splitter
        self._pages.addWidget(splitter)
        splitter.setSizes([self.width()//2, self.width()//2])
        self._select_page(4)
        self._browser_page.show()
        self._radar_page.show()

    def _leave_dual(self):
        self._radar_panel.deactivate_embedded()
        splitter = self._dual
        self._pages.removeWidget(splitter)
        for index, page, slot in self._dual_slots:
            self._pages.removeWidget(slot)
            self._pages.insertWidget(index, page)
            slot.deleteLater()
        self._dual_slots.clear()
        self._dual = None
        splitter.deleteLater()

    @staticmethod
    def _scroll_page():
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea {background:transparent;border:0;}" + scroll_css())
        scroll.viewport().setStyleSheet("background:transparent;")
        page = QWidget()
        page.setStyleSheet("background:transparent;")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(1, 1, 4, 1)
        layout.setSpacing(6)
        scroll.setWidget(page)
        return scroll, layout

    @staticmethod
    def _plain_label(text, size=13, bold=False):
        label = QLabel(text)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        label.setFont(px_font(size, QFont.Weight.DemiBold if bold else QFont.Weight.Normal))
        label.setStyleSheet(f"color:{C.WHITE if bold else C.TEXT_DIM};background:transparent;")
        label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        return label

    def _action(self, text, section):
        button = QPushButton(text)
        button.setMinimumHeight(28)
        button.setMinimumWidth(0)
        button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        button.setStyleSheet(btn_css("dim", align="center"))
        button.setAccessibleName(f"Open {text.replace('&&', '&')}")
        button.clicked.connect(lambda _checked=False: self.section_requested.emit(section))
        return button

    def _card(self, heading, action=None):
        card = QWidget()
        card.setObjectName("ayatTodayCard")
        card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        card.setStyleSheet(f"QWidget#ayatTodayCard {{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 {C.PANEL},stop:1 {C.DARK});border:1px solid {C.BORDER};border-radius:9px;}}")
        box = QVBoxLayout(card)
        box.setContentsMargins(8, 6, 8, 6)
        box.setSpacing(4)
        top = QHBoxLayout()
        top.setSpacing(4)
        top.addWidget(self._plain_label(heading, 14, True), 1)
        if action:
            control = self._action(*action)
            control.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            control.setFixedWidth(72)
            top.addWidget(control)
        box.addLayout(top)
        return card, box

    def _make_home(self):
        scroll, layout = self._scroll_page()
        status_row = QHBoxLayout()
        self._voice_status = self._plain_label("Connecting · microphone status unknown", 12)
        self._voice_status.setAccessibleName("Assistant runtime status")
        status_row.addWidget(self._voice_status, 1)
        self._voice_setup = QPushButton("Voice settings")
        self._voice_setup.setMinimumHeight(28)
        self._voice_setup.setStyleSheet(btn_css("primary", align="center"))
        self._voice_setup.clicked.connect(self.voice_requested.emit)
        status_row.addWidget(self._voice_setup)
        self._provider_setup = QPushButton("Engine")
        self._provider_setup.setMinimumHeight(28)
        self._provider_setup.setStyleSheet(btn_css("dim", align="center"))
        self._provider_setup.setAccessibleName("Configure permitted conversation engine")
        self._provider_setup.clicked.connect(self.provider_requested.emit)
        status_row.addWidget(self._provider_setup)
        layout.addLayout(status_row)

        from gui.telemetry_strip import TelemetryStrip
        telemetry, telemetry_box = self._card("Hardware history", ("Details", 16))
        self._telemetry = TelemetryStrip()
        range_row = QHBoxLayout()
        range_row.addWidget(self._plain_label("Local samples · 0–100%", 10), 1)
        self._telemetry_range = QComboBox()
        self._telemetry_range.setAccessibleName("Hardware chart time range")
        self._telemetry_range.addItem("1 min", 60)
        self._telemetry_range.addItem("5 min", 300)
        self._telemetry_range.currentIndexChanged.connect(
            lambda _: self._telemetry.set_range(self._telemetry_range.currentData()))
        range_row.addWidget(self._telemetry_range)
        telemetry_box.addLayout(range_row)
        telemetry_box.addWidget(self._telemetry)

        overview, overview_box = self._card("System & privacy", ("Security", 15))
        self._system_summary = self._plain_label("System telemetry awaiting sample", 12)
        self._system_summary.setAccessibleName("Hardware telemetry snapshot")
        overview_box.addWidget(self._system_summary)
        self._privacy_summary = self._plain_label("Permission state unavailable", 12)
        self._privacy_summary.setAccessibleName("Permission grants, not device activity")
        overview_box.addWidget(self._privacy_summary)
        self._camera_control = QPushButton("Camera · review access")
        self._camera_control.setMinimumHeight(28)
        self._camera_control.setAccessibleName("Start or stop local camera preview, or review permissions")
        self._camera_control.setStyleSheet(btn_css("dim", align="center"))
        self._camera_control.clicked.connect(self.camera_requested.emit)
        overview_box.addWidget(self._camera_control)

        self._day_grid = QGridLayout()
        self._day_grid.setSpacing(6)
        agenda, agenda_box = self._card("Schedule", ("Calendar", 6))
        self._agenda_status = self._plain_label("Routines not attached yet")
        self._agenda_status.setAccessibleName("Reminders and routines")
        agenda_box.addWidget(self._agenda_status)
        self._routine_entries = self._make_entries(agenda_box, self.routine_requested)

        tasks, task_box = self._card("Live work", ("Mission", 2))
        self._task_status = self._plain_label("Task engine not attached yet")
        self._task_status.setAccessibleName("Background task status")
        task_box.addWidget(self._task_status)
        self._task_entries = self._make_entries(task_box, self.task_requested)

        nearby, nearby_box = self._card("Local awareness", ("Nearby", 12))
        self._weather_status = self._plain_label("Waiting for permitted cache", 13)
        self._weather_status.setAccessibleName("Local cached weather")
        nearby_box.addWidget(self._weather_status)
        self._home_radar = QPushButton("Open rainfall radar")
        self._home_radar.setMinimumHeight(28)
        self._home_radar.setStyleSheet(btn_css("dim", align="center"))
        self._home_radar.clicked.connect(self._toggle_radar)
        nearby_box.addWidget(self._home_radar)
        nearby_box.addStretch()
        rsi, rsi_box = self._card("Evolution", ("RSI", 14))
        self._rsi_status = self._plain_label("Monitor status unavailable", 13)
        self._rsi_status.setAccessibleName("Improvement monitor status")
        rsi_box.addWidget(self._rsi_status)
        rsi_box.addStretch()
        self._day_cards = (nearby, tasks, agenda, rsi)
        self._day_columns = 0
        layout.addLayout(self._day_grid)
        self._reflow_day(2)
        layout.addWidget(overview)
        layout.addWidget(telemetry)
        layout.addStretch(1)
        return scroll

    def _make_entries(self, box, signal):
        rows = []
        for _ in range(3):
            b = QPushButton()
            b.setMinimumHeight(28)
            b.setMinimumWidth(0)
            b.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            b.setStyleSheet(btn_css("dim"))
            b.clicked.connect(lambda _checked=False, btn=b: signal.emit(str(btn.property("entry_id") or "")))
            b.hide()
            box.addWidget(b)
            rows.append(b)
        box.addStretch(1)
        return rows

    def _reflow_day(self, columns):
        if self._day_columns == columns:
            return
        self._day_columns = columns
        # Moving the same cards preserves data, focusable controls and state.
        for i, card in enumerate(self._day_cards):
            self._day_grid.removeWidget(card)
            self._day_grid.addWidget(card, i//columns, i%columns)
        for column in range(4):
            self._day_grid.setColumnStretch(column, 1 if column < columns else 0)

    def _make_services(self):
        scroll, layout = self._scroll_page()
        groups = (
            ("Personal", (("Companion",0), ("Voice",1), ("Memory",5), ("Calendar",6), ("Entertainment",8))),
            ("Work & knowledge", (("Mission",2), ("Computer",3), ("Knowledge",4), ("Research",7))),
            ("Connected services", (("Social",9), ("Accounts",10), ("Calling",11), ("Nearby",12), ("Tools && MCP",13))),
            ("Control & recovery", (("RSI",14), ("Security",15), ("Diagnostics",16), ("Backups",17))),
        )
        self._home_actions = {}
        for title, entries in groups:
            layout.addWidget(self._plain_label(title, 15, True))
            grid = QGridLayout()
            grid.setSpacing(7)
            for i, (name, section) in enumerate(entries):
                button = self._action(name, section)
                if section == 14:
                    button.setAccessibleName("Open recursive self-improvement")
                button.setToolTip(button.accessibleName())
                grid.addWidget(button, i//2, i%2)
                self._home_actions[section] = button
            grid.setColumnStretch(0, 1)
            grid.setColumnStretch(1, 1)
            layout.addLayout(grid)
        layout.addStretch()
        return scroll

    @staticmethod
    def _set_entries(buttons, entries):
        for i, b in enumerate(buttons):
            if i >= len(entries):
                b.hide()
                b.setProperty("entry_id", "")
                continue
            key, label = entries[i]
            label = str(label)[:150]
            b.setText(label.replace("&", "&&"))
            b.setToolTip(label)
            b.setAccessibleName(label)
            b.setProperty("entry_id", key)
            b.setEnabled(bool(key))
            b.show()

    def update_camera(self, state, allowed):
        if not hasattr(self, "_camera_control"):
            return
        if state in ("opening", "live") and allowed:
            text = "Camera opening · Stop" if state == "opening" else "Camera live · Stop"
        elif not allowed:
            text = "Camera blocked · Security"
        elif state == "unavailable":
            text = "Camera unavailable · Retry"
        else:
            text = "Camera off · Start preview"
        self._camera_control.setText(text)

    def update_voice(self, state, mic, engine):
        if hasattr(self, "_voice_status"):
            detail = f"{state.title()} · {mic.lower()}" if state != "STOPPED" else "Emergency stop active"
            self._voice_status.setText(f"{detail}  |  Configured engine: {engine}")

    def update_day(self, routines, tasks, now):
        if not hasattr(self, "_agenda_status"):
            return
        import time
        upcoming = []
        if not isinstance(routines, (list, tuple)):
            agenda = "Routines engine unavailable"
        else:
            enabled = [r for r in routines if isinstance(r, dict) and r.get("enabled") is True]
            upcoming = sorted((r for r in enabled if finite_number(r.get("next_ts")) is not None
                        and now <= r["next_ts"] <= 253402300799), key=lambda r: r["next_ts"])
            agenda = f"{len(enabled)} enabled routines"
            if not upcoming:
                agenda += "\nNo upcoming timed routine"
        active = []
        if not isinstance(tasks, (list, tuple)):
            task_text = "Background task engine unavailable"
        else:
            active = [t for t in tasks if isinstance(t, dict) and t.get("status") in ("running", "waiting_quota", "queued", "scheduled")]
            task_text = f"{len(active)} active in recent tasks"
            if not active:
                task_text += "\nNo active task in recent work"
        self._agenda_status.setText(agenda)
        self._task_status.setText(task_text)
        rows = []
        for r in upcoming[:3]:
            try:
                stamp = time.strftime("%a %H:%M", time.localtime(r["next_ts"]))
            except (ValueError, OverflowError, OSError):
                continue
            rows.append((str(r.get("id") or ""), f"{stamp} · {str(r.get('name') or 'Routine')[:100]}"))
        self._set_entries(self._routine_entries, rows)
        self._set_entries(self._task_entries, [
            (str(t.get("id") or ""), f"{str(t.get('status')).replace('_', ' ').title()} · {str(t.get('title') or 'Task')[:100]}")
            for t in active[:3]])

    def update_context(self, snapshot, *, location_allowed, stopped, permissions=None):
        if not hasattr(self, "_weather_status"):
            return
        import time
        now = time.monotonic()
        self._system_summary.setText(system_summary(snapshot, now))
        self._telemetry.ingest(snapshot, now)
        self._privacy_summary.setText(permission_summary(
            {**(permissions or {}), "emergency_stop_active": True} if stopped else (permissions or {})))
        weather = snapshot.get("home_weather") if location_allowed and not stopped else None
        observed = finite_number(weather.get("_observed")) if isinstance(weather, dict) else None
        if observed is not None and not 0 <= now - observed <= 3600:
            weather = None
        if stopped:
            weather_text = "Emergency stop active"
        elif not location_allowed:
            weather_text = "Location monitoring disabled"
        elif isinstance(weather, dict) and weather.get("ok"):
            city = str(weather.get("city") or "Configured city")[:80]
            temp = weather.get("temp_c")
            rain = weather.get("rain_prob_pct")
            weather_text = f"{city} · cached weather"
            if finite_number(temp) is not None:
                weather_text += f"\n{temp:.1f} °C"
            if finite_number(rain) is not None and 0 <= rain <= 100:
                weather_text += f" · Daily rain chance {rain:.0f}%"
            if observed is not None:
                weather_text += f"\nCached {int((now-observed)/60)} min ago"
        else:
            weather_text = "No recent permitted weather reading"
        self._weather_status.setText(weather_text)
        monitor = snapshot.get("home_rsi")
        if stopped:
            rsi_text = "Emergency stop active"
        elif not isinstance(monitor, dict):
            rsi_text = "Monitor status unavailable"
        elif monitor.get("running") is True:
            rsi_text = "Monitor paused" if monitor.get("paused") is True else "Monitor running"
        else:
            rsi_text = "Monitor stopped"
        self._rsi_status.setText(rsi_text + "\nEvaluation and review controls")

    def open_radar(self):
        if self._radar_panel is not None:
            self._radar_panel.deactivate_embedded()
        from gui.native_radar import NativeRadarDialog
        dialog = NativeRadarDialog(self)
        dialog.exec()
        dialog.deleteLater()
        if self._radar_panel is not None and self._pages.currentIndex() in (3, 4) and self.isVisible():
            self._radar_panel.activate_embedded()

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
        if not allowed:
            if not self._frame.isNull() or self._busy or self._tabs.count() or self._live_timer.isActive():
                self.clear()
            self._status.setText("Screen capture disabled")
        elif self._status.text() == "Screen capture disabled":
            self._status.setText("Read-only • local browser only")
        live = self._live_timer.isActive()
        self._capture.setEnabled(allowed and not self._busy and not live)
        self._discover.setEnabled(allowed and not self._busy and not live)
        self._live_button.setEnabled(allowed and (live or (not self._busy and self._browser_visible())))

    def _browser_visible(self):
        return self.isVisible() and (not self._personal_home or self._pages.currentIndex() in (1, 4))

    def _stop_live(self):
        if self._live_timer.isActive():
            self._live_timer.stop()
            self._generation += 1
            self._live_button.setText("Live")

    def _toggle_live(self):
        if self._live_timer.isActive():
            self.clear(preserve_targets=True)
            self._stop_live()
            self._status.setText("Live preview stopped")
            self.refresh_privacy()
            return
        if self._busy or not self._browser_visible() or not self.permitted():
            self.refresh_privacy()
            return
        from core.cdp_preview import browser_config
        try:
            browser_config(int(self._port.text()), self._target.text().strip())
        except (ValueError, TypeError):
            self._status.setText("Select a valid local browser tab first")
            return
        self._live_timer.start()
        self._live_button.setText("Stop live")
        self._live_tick()

    def _live_tick(self):
        if not self._browser_visible() or not self.permitted():
            self.clear()
            self.refresh_privacy()
        elif not self._busy:
            self.capture(live=True)

    def _target_changed(self, _text):
        self._stop_live()
        self.clear(preserve_targets=True)
        self.refresh_privacy()

    def _clear_tabs(self):
        self._tabs.clear()
        self._tabs.hide()

    def _port_changed(self, _text):
        # Changing endpoints invalidates both the discovered target list
        # and any in-flight preview from the old port.
        self.clear()
        self._target.clear()
        self.refresh_privacy()

    def clear(self, *, preserve_targets=False):
        if not preserve_targets:
            self._stop_live()
        self._generation += 1
        self._frame = QPixmap()
        self._image.clear()
        self._image.setText("No browser frame captured\nFind a local browser tab or enter its ID, then Capture.")
        self._status.setText("Read-only • local browser only")
        if not preserve_targets:
            if self._tabs.count():
                blocked = self._target.blockSignals(True)
                self._target.clear()
                self._target.blockSignals(blocked)
            self._clear_tabs()

    def _choose_tab(self, index):
        target = self._tabs.itemData(index)
        if isinstance(target, str) and self.permitted():
            self._target.setText(target)

    def discover_tabs(self):
        if self._busy or not self.permitted() or self._live_timer.isActive():
            self.refresh_privacy()
            return
        from core.cdp_preview import browser_config
        try:
            cfg = browser_config(int(self._port.text()), "discovery")
        except (ValueError, TypeError):
            self._status.setText("Enter a valid local port")
            return
        self.clear()
        self._busy = True
        self.refresh_privacy()
        gen = self._generation
        self._status.setText("Finding local browser tabs…")

        def work():
            tabs, status = (), "No local page tabs found"
            try:
                from core.cdp_preview import list_browser_tabs_sync
                if gen == self._generation and self.permitted():
                    result = list_browser_tabs_sync(cfg.port, timeout_s=cfg.timeout_s)
                    if self.permitted():
                        tabs = result
                        status = "Select a tab, then Capture" if tabs else status
            except Exception as exc:
                status = f"Local tab discovery unavailable ({type(exc).__name__})"
            try:
                self._tabs_result.emit(gen, tabs, status)
            except RuntimeError:
                pass

        threading.Thread(target=work, daemon=True, name="ayat-preview-tabs").start()

    def _finish_tabs(self, generation, tabs, status):
        self._busy = False
        if generation == self._generation and self.permitted():
            self._clear_tabs()
            for target, title in tabs:
                self._tabs.addItem(title, target)
            self._tabs.setCurrentIndex(-1)
            self._tabs.setVisible(bool(tabs))
            self._status.setText(status)
        self.refresh_privacy()

    def capture(self, *, live=False):
        if self._busy or not self.permitted() or (self._live_timer.isActive() and not live):
            self.refresh_privacy()
            return
        from core.cdp_preview import browser_config
        try:
            cfg = browser_config(int(self._port.text()), self._target.text().strip())
        except (ValueError, TypeError):
            self._stop_live()
            self._status.setText("Enter a valid local port and tab target ID")
            self.refresh_privacy()
            return
        self._busy = True
        self._capture.setEnabled(False)
        self._discover.setEnabled(False)
        if live:
            self._generation += 1
        else:
            self.clear(preserve_targets=True)
        gen = self._generation
        self._status.setText("Refreshing local browser…" if live else "Capturing local browser…")
        self.refresh_privacy()

        def work():
            data, status = b"", "Capture unavailable"
            try:
                from core.cdp_preview import capture_browser_sync
                if gen == self._generation and self.permitted():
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
                self._status.setText("Live snapshot captured" if self._live_timer.isActive() else status)
            else:
                self._stop_live()
                self.clear(preserve_targets=True)
                self._status.setText(status if not data else "Invalid preview frame")
        self.refresh_privacy()

    def _scale_frame(self):
        if not self._frame.isNull():
            self._image.setPixmap(self._frame.scaled(
                self._image.size(), Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation))

    def hideEvent(self, event):
        if hasattr(self, "_live_timer") and self._live_timer.isActive():
            self.clear()
        if getattr(self, "_radar_panel", None) is not None:
            self._radar_panel.deactivate_embedded()
        super().hideEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        if hasattr(self, "_live_timer"):
            self.refresh_privacy()
        if getattr(self, "_radar_panel", None) is not None and self._pages.currentIndex() in (3, 4):
            self._radar_panel.activate_embedded()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "_day_cards"):
            self._reflow_day(overview_columns(self.width()))
        if hasattr(self, "_dual_button"):
            wide = self.width() >= self.DUAL_MIN_WIDTH
            self._dual_button.setVisible(wide)
            if not wide and self._dual is not None:
                self._select_page(0)
        self._scale_frame()
