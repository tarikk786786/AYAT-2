"""gui/look.py — Mark 58: how the interface looks, and the pieces that draw it.

  * LOOK: the user's appearance choices (memory/config_manager "ui_look"),
    read once and changed live from the Appearance panel;
  * HudRoot: the window's ground — one cached picture behind everything:
    light, a pattern, guide circles round the core, and the lines that tie
    each panel to the core;
  * Dock / DockButton: the round buttons along the bottom;
  * AppearanceOverlay: the panel where all of this is chosen.

Everything here is paint only: no panel, button or signal elsewhere changes
because of it."""
from __future__ import annotations

import math
import random

from PyQt6.QtCore import QLineF, QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import (
    QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
    QPolygonF, QRadialGradient,
)
from PyQt6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QSlider,
    QVBoxLayout, QWidget,
)

from gui.style import blend, px_font, with_alpha
from gui.theme import C, qcol

try:
    from memory.config_manager import UI_LOOK_DEFAULTS, get_ui_look, save_ui_look
except Exception:                                    # pragma: no cover
    UI_LOOK_DEFAULTS = {}
    get_ui_look = lambda: {}                         # noqa: E731
    save_ui_look = lambda _d: None                   # noqa: E731


class _Look(dict):
    """The appearance choices. A dict, read everywhere at paint time, so a
    change shows on the next frame without anything being rebuilt."""

    def __init__(self):
        super().__init__()
        self._listeners = []
        self.reload()

    def reload(self) -> None:
        try:
            self.update(get_ui_look())
        except Exception:
            self.update(UI_LOOK_DEFAULTS)

    def set(self, key: str, value) -> None:
        self[key] = value
        try:
            save_ui_look(dict(self))
        except Exception as e:                       # cosmetic: never fatal
            print(f"[Look] not saved: {e}")
        for fn in list(self._listeners):
            try:
                fn(key)
            except Exception as e:
                print(f"[Look] listener failed: {e}")

    def on_change(self, fn) -> None:
        self._listeners.append(fn)

    # read helpers
    @property
    def hud(self) -> bool:
        return self.get("panels", "hud") != "classic"

    @property
    def motion(self) -> float:
        return {"full": 1.0, "calm": 0.4, "off": 0.0}.get(self.get("motion", "full"), 1.0)

    @property
    def glow(self) -> float:
        return max(0.0, min(100, int(self.get("glow", 70)))) / 70.0

    @property
    def glass(self) -> float:
        return max(0.0, min(100, int(self.get("glass", 55)))) / 55.0

    def module_on(self, name: str) -> bool:
        return bool((self.get("modules") or {}).get(name, True))


LOOK = _Look()


# ── the ground behind everything ─────────────────────────────────────────────
class HudRoot(QWidget):
    """The window's central widget. Paints one cached picture; the panels on
    it are transparent, so it shows through them. Animated parts live in the
    HUD canvas, which copies its piece of this picture under itself."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pm: QPixmap | None = None
        self._key = None
        self._lines: list[list[QPointF]] = []
        self._core: tuple[float, float, float] | None = None

    def set_geometry_hints(self, lines, core) -> None:
        lines = [list(l) for l in (lines or [])]
        key = (tuple(tuple((round(q.x()), round(q.y())) for q in l) for l in lines),
               tuple(round(v) for v in core) if core else None)
        if key != getattr(self, "_hint_key", None):
            self._hint_key = key
            self._lines, self._core = lines, core
            self._key = None
            self.update()

    def picture(self) -> QPixmap:
        W, H = max(1, self.width()), max(1, self.height())
        dpr = self.devicePixelRatioF() or 1.0
        key = (W, H, dpr, C.PRI, C.BG, LOOK.get("backdrop"), LOOK.get("glow"),
               LOOK.hud, getattr(self, "_hint_key", None))
        if self._pm is None or self._key != key:
            self._pm = _render_ground(W, H, dpr, self._lines if LOOK.hud else [],
                                      self._core if LOOK.hud else None)
            self._key = key
        return self._pm

    def paintEvent(self, e):
        p = QPainter(self)
        if not p.isActive():
            return
        pm = self.picture()
        r = QRectF(e.rect())
        dpr = pm.devicePixelRatio()
        p.drawPixmap(r, pm, QRectF(r.x() * dpr, r.y() * dpr, r.width() * dpr, r.height() * dpr))
        p.end()


def _render_ground(W: int, H: int, dpr: float, lines, core) -> QPixmap:
    """Quiet cached workbench surface, without decorative HUD wires."""
    pm = QPixmap(int(W * dpr), int(H * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(qcol(C.BG))
    pattern = LOOK.get("backdrop", "plain")
    p = QPainter(pm)
    # Cached frosted-glass backdrop. No live blur, compositor hook or GPU dependency.
    ground = QLinearGradient(0, 0, W, H)
    ground.setColorAt(0, qcol(C.PANEL2))
    ground.setColorAt(.52, qcol(C.BG))
    ground.setColorAt(1, qcol(C.PANEL))
    p.fillRect(QRectF(0, 0, W, H), ground)
    p.setPen(QPen(with_alpha(C.TEXT_DIM, .05), 1))
    if pattern == "grid":
        for x in range(0,W,48):
            p.drawLine(x, 0, x, H)
        for y in range(0,H,48):
            p.drawLine(0, y, W, y)
    elif pattern == "hex":
        for y in range(0,H,34):
            for x in range(0,W,60):
                p.drawEllipse(QPointF(x+(30 if (y//34)%2 else 0),y), 2,2)
    elif pattern == "stars":
        rnd = random.Random(58)
        for _ in range(min(900,W*H//2400)):
            p.drawPoint(rnd.randrange(max(1,W)), rnd.randrange(max(1,H)))
    p.end()
    return pm


def connector(node: QPointF, side: int, cx: float, cy: float, R: float) -> list[QPointF]:
    """The path from a panel's node to the core's outer ring: along the
    panel's header line, then a 45° run, then a short straight into the
    ring. side = -1 for a panel on the left, +1 on the right."""
    dy = max(-0.82 * R, min(0.82 * R, node.y() - cy))
    ex = cx + side * math.sqrt(max(0.0, R * R - dy * dy))
    ey = cy + dy
    p2 = QPointF(ex + side * 22, ey)
    run = abs(node.y() - ey)
    p1x = p2.x() + side * run
    if side < 0:
        p1x = max(node.x() + 6, p1x)
    else:
        p1x = min(node.x() - 6, p1x)
    return [QPointF(node), QPointF(p1x, node.y()), p2, QPointF(ex, ey)]


# ── the dock ─────────────────────────────────────────────────────────────────
class DockButton(QPushButton):
    """A round button with a word under it."""

    def __init__(self, kind: str, label: str, parent=None):
        super().__init__(parent)
        self._kind, self._label = kind, label
        self.setFixedSize(66, 52)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def text(self) -> str:                               # noqa: D401
        return self._label

    def enterEvent(self, e):
        super().enterEvent(e)
        self.update()

    def leaveEvent(self, e):
        super().leaveEvent(e)
        self.update()

    def paintEvent(self, _):
        from gui.widgets import paint_icon
        p = QPainter(self)
        if not p.isActive():
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        W = self.width()
        on = self.isChecked() or self.isDown() or self.underMouse()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(qcol(C.PANEL2 if on else C.PANEL)))
        p.drawRoundedRect(QRectF(2, 2, W-4, self.height()-4), 8, 8)
        paint_icon(p, self._kind, QRectF(W/2-8, 8, 16, 16), qcol(C.PRI if on else C.TEXT_MED))
        p.setFont(px_font(10, QFont.Weight.DemiBold))
        p.setPen(QPen(qcol(C.WHITE if on else C.TEXT_MED)))
        p.drawText(QRectF(0, 29, W, 16), Qt.AlignmentFlag.AlignCenter, self._label)
        p.end()


class Dock(QWidget):
    """The window's foot: status on the left, the round buttons in the
    middle on a raised plate, the shortcuts on the right. Keeps
    StatusStrip's set_items / set_right, so code that fed the old footer
    feeds this one."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(62)
        self._items: list[tuple[str, str]] = []
        self._right = ""
        self._row = QHBoxLayout(self)
        self._row.setContentsMargins(0, 8, 0, 2)
        self._row.setSpacing(2)
        self._row.addStretch(1)
        self._buttons: list[DockButton] = []

    def add_button(self, b: DockButton) -> DockButton:
        self._row.insertWidget(self._row.count(), b)
        self._buttons.append(b)
        return b

    def finish(self) -> None:
        self._row.addStretch(1)

    def set_items(self, items) -> None:
        items = [(str(a), str(b)) for a, b in items]
        if items != self._items:
            self._items = items
            self.update()

    def set_right(self, text: str) -> None:
        self._right = str(text or "")
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        if not p.isActive():
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        W, H = self.width(), self.height()
        if self._buttons:
            x0 = min(b.x() for b in self._buttons) - 18
            x1 = max(b.x() + b.width() for b in self._buttons) + 18
        else:
            x0 = x1 = W / 2
        base = 16.0
        p.fillRect(QRectF(0, 0, W, H), qcol(C.PANEL))
        p.setPen(QPen(qcol(C.BORDER), 1))
        p.drawLine(QLineF(0, .5, W, .5))
        # status on the left, shortcuts on the right, in the band under the rule
        p.setFont(px_font(9, QFont.Weight.DemiBold, spacing=1.3))
        fm = p.fontMetrics()
        ty = base + (H - base) / 2
        x = 16.0
        for label, colour in self._items:
            w = fm.horizontalAdvance(label)
            if x + w + 12 > x0 - 30:
                break
            c = getattr(C, colour, None) if not colour.startswith("#") else colour
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(qcol(c or C.PRI)))
            p.drawEllipse(QPointF(x + 3, ty), 2.6, 2.6)
            p.setPen(QPen(qcol(C.TEXT_MED)))
            p.drawText(QRectF(x + 11, ty - 8, w + 4, 16), Qt.AlignmentFlag.AlignVCenter, label)
            x += w + 30
        room = W - (x1 + 40) - 16
        if room > 40:
            p.setPen(QPen(qcol(C.TEXT_DIM)))
            p.drawText(QRectF(x1 + 40, ty - 8, room, 16),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                       fm.elidedText(self._right, Qt.TextElideMode.ElideLeft, int(room)))
        p.end()


# ── the Appearance panel ─────────────────────────────────────────────────────
from core.command_theme import OBSIDIAN, ATLAS, SAND

ACCENTS = (("Obsidian Red", OBSIDIAN), ("Atlas Cyan", ATLAS), ("Sand", SAND),
           ("Silver", "#b8c0c8"), ("Sage", "#8bbca2"), ("Copper", "#c9977b"))


class _Seg(QWidget):
    """A row of equal buttons, one of them chosen."""
    picked = pyqtSignal(str)

    def __init__(self, options, current: str, parent=None):
        super().__init__(parent)
        self._btns = {}
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        for value, label in options:
            b = QPushButton(label)
            b.setCheckable(True)
            b.setFixedHeight(28)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setFont(px_font(10, QFont.Weight.DemiBold, spacing=1.2))
            b.clicked.connect(lambda _c=False, v=value: self.choose(v, emit=True))
            row.addWidget(b, 1)
            self._btns[value] = b
        self.choose(current)

    def choose(self, value: str, emit: bool = False) -> None:
        for v, b in self._btns.items():
            on = v == value
            b.setChecked(on)
            b.setStyleSheet(
                f"QPushButton {{ background: {C.PRI_GHO if on else 'transparent'};"
                f" color: {C.WHITE if on else C.TEXT_DIM};"
                f" border: 1px solid {C.PRI if on else C.BORDER_A}; border-radius: 0px; }}"
                f"QPushButton:hover {{ color: {C.WHITE}; border-color: {C.PRI}; }}")
        if emit:
            self.picked.emit(value)


class _Swatch(QPushButton):
    def __init__(self, name: str, hex_: str, parent=None):
        super().__init__(parent)
        self.hex, self.name = hex_, name
        self.setFixedSize(30, 30)
        self.setToolTip(name.title())
        self.setAccessibleName(name)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")
        self.on = False

    def paintEvent(self, _):
        p = QPainter(self)
        if not p.isActive():
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QColor(self.hex)
        g = QRadialGradient(15, 15, 13)
        g.setColorAt(0.0, c)
        g.setColorAt(1.0, QColor(c.red(), c.green(), c.blue(), 60))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(g))
        p.drawEllipse(QPointF(15, 15), 9, 9)
        if self.on or self.underMouse():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(C.WHITE) if self.on else c, 1.5))
            p.drawEllipse(QPointF(15, 15), 13, 13)
        p.end()


class AppearanceOverlay(QFrame):
    """Every choice about the look, applied as it is made and saved."""
    look_changed = pyqtSignal(str)        # a LOOK key
    centre_picked = pyqtSignal(str)       # hud_style
    accent_picked = pyqtSignal(str)       # "#rrggbb"
    custom_colour = pyqtSignal()          # open the colour wheel
    closed = pyqtSignal()

    def __init__(self, centre: str, accent: str, parent=None):
        super().__init__(parent)
        self.setObjectName("AppearanceOverlay")
        self.setStyleSheet(f"#AppearanceOverlay {{ background: {C.BG}; border: 1px solid {C.BORDER_B};"
                           f" border-radius: 0px; }}")
        self.setFixedWidth(520)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(10)

        head = QHBoxLayout()
        t = QLabel("APPEARANCE")
        t.setFont(px_font(14, QFont.Weight.DemiBold, spacing=4))
        t.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        head.addWidget(t)
        head.addStretch()
        x = QPushButton("DONE")
        x.setFixedSize(80, 28)
        x.setCursor(Qt.CursorShape.PointingHandCursor)
        x.setFont(px_font(10, QFont.Weight.DemiBold, spacing=1.4))
        x.setStyleSheet(f"QPushButton {{ color: {C.BG}; background: {C.PRI}; border: none; }}"
                        f"QPushButton:hover {{ background: {C.WHITE}; }}")
        x.clicked.connect(self._close)
        head.addWidget(x)
        lay.addLayout(head)
        sub = QLabel("Changes show at once and are kept.")
        sub.setFont(px_font(10))
        sub.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")
        lay.addWidget(sub)

        # Everything below the title scrolls, so the panel fits any window.
        from PyQt6.QtWidgets import QScrollArea
        from gui.style import scroll_css
        body = QWidget()
        body.setStyleSheet("background: transparent;")
        bl = QVBoxLayout(body)
        bl.setContentsMargins(0, 0, 8, 0)
        bl.setSpacing(10)
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(1, 1)
        rowi = [0]

        def row(label: str, w: QWidget):
            lb = QLabel(label)
            lb.setFont(px_font(10, QFont.Weight.DemiBold, spacing=1.8))
            lb.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent;")
            grid.addWidget(lb, rowi[0], 0, Qt.AlignmentFlag.AlignVCenter)
            grid.addWidget(w, rowi[0], 1)
            rowi[0] += 1

        self._centre = _Seg((("deck", "SPHERE"), ("core", "REACTOR"), ("face", "FACE")), centre)
        self._centre.picked.connect(self.centre_picked.emit)
        row("CENTRE", self._centre)

        sw_box = QWidget()
        sw = QHBoxLayout(sw_box)
        sw.setContentsMargins(0, 0, 0, 0)
        sw.setSpacing(2)
        self._swatches = []
        for name, hx in ACCENTS:
            s = _Swatch(name, hx)
            s.clicked.connect(lambda _c=False, h=hx: self._pick_accent(h))
            sw.addWidget(s)
            self._swatches.append(s)
        more = QPushButton("CUSTOM…")
        more.setFixedHeight(26)
        more.setCursor(Qt.CursorShape.PointingHandCursor)
        more.setFont(px_font(9, QFont.Weight.DemiBold, spacing=1.2))
        more.setStyleSheet(f"QPushButton {{ color: {C.TEXT_DIM}; background: transparent;"
                           f" border: 1px solid {C.BORDER_A}; padding: 0 8px; }}"
                           f"QPushButton:hover {{ color: {C.WHITE}; border-color: {C.PRI}; }}")
        more.clicked.connect(self.custom_colour.emit)
        sw.addStretch()
        sw.addWidget(more)
        row("COLOUR", sw_box)
        self._mark_accent(accent)

        def seg(key, options, label):
            s = _Seg(options, LOOK.get(key))
            s.picked.connect(lambda v, k=key: self._set(k, v))
            row(label, s)
            return s

        seg("panels", (("hud", "ROUNDED"), ("classic", "SQUARE")), "PANELS")
        seg("backdrop", (("grid", "GRID"), ("hex", "HEX"), ("stars", "STARS"), ("plain", "PLAIN")),
            "BACKGROUND")
        seg("motion", (("full", "FULL"), ("calm", "CALM"), ("off", "STILL")), "MOTION")
        seg("perf_mode", (("quality", "QUALITY"), ("balanced", "BALANCED"), ("low_power", "LOW PWR")), "PERF MODE")

        def slider(key, label):
            s = QSlider(Qt.Orientation.Horizontal)
            s.setRange(0, 100)
            s.setValue(int(LOOK.get(key, 50)))
            s.setStyleSheet(
                f"QSlider::groove:horizontal {{ height: 2px; background: {C.BORDER_A}; }}"
                f"QSlider::sub-page:horizontal {{ background: {C.PRI}; }}"
                f"QSlider::handle:horizontal {{ width: 12px; height: 12px; margin: -6px 0;"
                f" background: {C.BG}; border: 2px solid {C.PRI}; border-radius: 7px; }}")
            s.valueChanged.connect(lambda v, k=key: self._set(k, int(v), save=False))
            s.sliderReleased.connect(lambda k=key, w=s: self._set(k, int(w.value())))
            row(label, s)
            return s

        slider("glow", "GLOW")
        slider("glass", "PANEL GLASS")
        slider("anim_speed", "ANIM SPEED")
        slider("particle_density", "PARTICLES")
        slider("orbital_complexity", "ORBITALS")
        slider("audio_sensitivity", "AUDIO SENS")

        def toggles(pairs, label, getter, setter):
            box = QWidget()
            h = QHBoxLayout(box)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(4)
            for key, text in pairs:
                b = QPushButton(text)
                b.setCheckable(True)
                b.setChecked(getter(key))
                b.setFixedHeight(28)
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                b.setFont(px_font(9, QFont.Weight.DemiBold, spacing=1.0))

                def paint(btn=b):
                    on = btn.isChecked()
                    btn.setStyleSheet(
                        f"QPushButton {{ background: {C.PRI_GHO if on else 'transparent'};"
                        f" color: {C.WHITE if on else C.TEXT_DIM};"
                        f" border: 1px solid {C.PRI if on else C.BORDER_A}; }}"
                        f"QPushButton:hover {{ border-color: {C.PRI}; }}")
                paint()
                b.toggled.connect(lambda on, k=key, fn=paint: (fn(), setter(k, on)))
                h.addWidget(b, 1)
            row(label, box)

        toggles((("quantum_reactor", "QUANTUM"), ("parallax", "PARALLAX"), ("scanlines", "SCANLINES"), ("boot", "START-UP")),
                "EFFECTS", lambda k: bool(LOOK.get(k, True)), self._set)
        toggles((("systems", "SYSTEMS"), ("windows", "APPS"), ("network", "NETWORK"),
                 ("status", "STATUS"), ("tasks", "TASKS")),
                "PANELS SHOWN", LOOK.module_on, self._set_module)
        bl.addLayout(grid)

        foot = QHBoxLayout()
        orig = QPushButton("RESTORE ORIGINAL")
        orig.setFixedHeight(26)
        orig.setCursor(Qt.CursorShape.PointingHandCursor)
        orig.setFont(px_font(9, QFont.Weight.DemiBold, spacing=1.2))
        orig.setStyleSheet(f"QPushButton {{ color: {C.TEXT_DIM}; background: transparent;"
                           f" border: 1px solid {C.BORDER_A}; padding: 0 10px; }}"
                           f"QPushButton:hover {{ color: {C.WHITE}; border-color: {C.PRI}; }}")
        orig.clicked.connect(self._restore_original)
        foot.addWidget(orig)
        reset = QPushButton("RESET TO DEFAULT")
        reset.setFixedHeight(26)
        reset.setCursor(Qt.CursorShape.PointingHandCursor)
        reset.setFont(px_font(9, QFont.Weight.DemiBold, spacing=1.2))
        reset.setStyleSheet(f"QPushButton {{ color: {C.TEXT_DIM}; background: transparent;"
                            f" border: none; text-align: left; }}"
                            f"QPushButton:hover {{ color: {C.WHITE}; }}")
        reset.clicked.connect(self._reset)
        foot.addWidget(reset)
        foot.addStretch()
        bl.addLayout(foot)
        bl.addStretch()
        sc = QScrollArea()
        sc.setWidget(body)
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.Shape.NoFrame)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sc.setStyleSheet("QScrollArea { background: transparent; border: none; }" + scroll_css())
        sc.viewport().setStyleSheet("background: transparent;")
        lay.addWidget(sc, 1)

    def sizeHint(self):
        from PyQt6.QtCore import QSize
        return QSize(520, 640)

    def _set(self, key: str, value, save: bool = True) -> None:
        if save:
            LOOK.set(key, value)
        else:
            LOOK[key] = value
            for fn in list(LOOK._listeners):
                try:
                    fn(key)
                except Exception:
                    pass
        self.look_changed.emit(key)

    def _set_module(self, name: str, on: bool) -> None:
        mods = dict(LOOK.get("modules") or {})
        mods[name] = bool(on)
        self._set("modules", mods)

    def _pick_accent(self, hx: str) -> None:
        self._mark_accent(hx)
        self.accent_picked.emit(hx)

    def _mark_accent(self, hx: str) -> None:
        for s in self._swatches:
            s.on = s.hex.lower() == str(hx or "").lower()
            s.update()

    def _reset(self) -> None:
        for k, v in UI_LOOK_DEFAULTS.items():
            LOOK[k] = dict(v) if isinstance(v, dict) else v
        LOOK.set("panels", LOOK["panels"])
        self.centre_picked.emit("deck")
        self.accent_picked.emit(ACCENTS[0][1])
        self.look_changed.emit("*")
        self._close(rebuild=True)

    def _restore_original(self) -> None:
        """Restore the quieter reactor appearance; keep the new workbench."""
        for k, v in UI_LOOK_DEFAULTS.items():
            LOOK[k] = dict(v) if isinstance(v, dict) else v
        LOOK["quantum_reactor"] = False
        LOOK["perf_mode"] = "balanced"
        LOOK.set("quantum_reactor", False)
        self.centre_picked.emit("core")
        self.accent_picked.emit("#b8c0c8")
        self.look_changed.emit("*")
        self._close(rebuild=True)

    def _close(self, rebuild: bool = False) -> None:
        self.setProperty("reopen", bool(rebuild))
        self.hide()
        self.closed.emit()
        self.deleteLater()
