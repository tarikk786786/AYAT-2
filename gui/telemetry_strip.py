"""Native bounded hardware history, rendered with the existing Qt painter."""
from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QPainter, QPainterPath, QPen, QFont
from PyQt6.QtWidgets import QWidget, QSizePolicy

from core.telemetry_history import METRICS, RANGES, TelemetryHistory
from gui.theme import C, qcol
from gui.style import px_font, with_alpha


class TelemetryStrip(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.history = TelemetryHistory()
        self.seconds = RANGES[0]
        self.setMinimumWidth(100)
        self.setFixedHeight(98)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName("Measured CPU, memory, GPU and disk history")
        self.setToolTip("Percent usage, sampled locally. Gaps mean unavailable or stale readings.")

    def set_range(self, seconds):
        if seconds not in RANGES:
            raise ValueError("Unsupported history range")
        self.seconds = seconds
        self.update()

    def ingest(self, snapshot, now):
        self.history.ingest(snapshot, now)
        summary = []
        for key in METRICS:
            value = self.history.latest(key)
            summary.append(f"{key.upper()} {'N/A' if value is None else f'{value:.0f}%'}")
        self.setAccessibleDescription("; ".join(summary))
        if self.isVisible():
            self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        # Keep status semantics in labels; visual emphasis uses the chosen theme.
        width = self.width()
        if width < 100:
            p.end()
            return
        gap = 6
        columns = 2
        cellw = (width-gap)/columns
        cellh = (self.height()-gap)/2
        for i, (key, name) in enumerate(zip(METRICS, ("CPU", "RAM", "GPU", "DISK"))):
            x, y = (i%columns)*(cellw+gap), (i//columns)*(cellh+gap)
            cell = QRectF(x+.5, y+.5, cellw-1, cellh-1)
            p.setPen(QPen(qcol(C.BORDER), 1))
            p.setBrush(qcol(C.BG))
            p.drawRect(cell)
            value = self.history.latest(key)
            value_text = "N/A" if value is None else f"{value:.0f}%"
            p.setFont(px_font(10, QFont.Weight.DemiBold, mono=True))
            p.setPen(qcol(C.TEXT_DIM))
            p.drawText(QRectF(x+5, y+2, cellw-10, 14), Qt.AlignmentFlag.AlignLeft, name)
            p.setPen(qcol(C.WHITE if value is not None else C.TEXT_DIM))
            p.drawText(QRectF(x+5, y+2, cellw-10, 14), Qt.AlignmentFlag.AlignRight, value_text)
            chart = QRectF(x+5, y+19, max(1., cellw-10), max(1., cellh-24))
            p.setPen(QPen(qcol(C.BORDER), 1))
            for frac in (0., .5, 1.):
                cy = chart.bottom()-frac*chart.height()
                p.drawLine(QPointF(chart.left(), cy), QPointF(chart.right(), cy))
            for frac in (.25, .5, .75):
                cx = chart.left()+frac*chart.width()
                p.drawLine(QPointF(cx, chart.top()), QPointF(cx, chart.bottom()))
            p.save()
            p.setClipRect(chart.adjusted(-1,-1,1,1))
            for segment in self.history.series(key, self.seconds):
                pts = [QPointF(chart.left()+a*chart.width(), chart.bottom()-b*chart.height()) for a,b in segment]
                p.setPen(QPen(qcol(C.PRI), 1.4))
                if len(pts) == 1:
                    p.setBrush(qcol(C.PRI))
                    p.drawEllipse(pts[0], 1.4, 1.4)
                    continue
                path = QPainterPath(pts[0])
                for pt in pts[1:]:
                    path.lineTo(pt)
                fill = QPainterPath(path)
                fill.lineTo(pts[-1].x(), chart.bottom())
                fill.lineTo(pts[0].x(), chart.bottom())
                fill.closeSubpath()
                p.fillPath(fill, with_alpha(C.PRI, .16))
                p.strokePath(path, QPen(qcol(C.PRI), 1.4))
            p.restore()
        p.end()
