"""Isolated native Qt Quick design review — no controller, device, or network access."""
from __future__ import annotations
import argparse
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
from PyQt6.QtCore import QUrl, QTimer, QSize
from PyQt6.QtGui import QGuiApplication, QImage
from PyQt6.QtQml import QQmlApplicationEngine
from PyQt6.QtQuick import QQuickImageProvider
from core.globe_projection import globe_frame


class Earth(QQuickImageProvider):
    """Reuse the bounded production texture projection; no remote imagery."""
    def __init__(self):
        super().__init__(QQuickImageProvider.ImageType.Image)

    def requestImage(self, image_id, requested_size):
        try:
            lon = float(image_id.split("/")[0])
            lat = float(image_id.split("/")[1])
        except (ValueError, IndexError):
            lon, lat = 82.0, 15.0
        pixels = globe_frame(256, lon, lat, "natural")
        if pixels is None:
            img = QImage(1, 1, QImage.Format.Format_RGBA8888)
            img.fill(0)
        else:
            img = QImage(pixels, 256, 256, 256*4, QImage.Format.Format_RGBA8888).copy()
        return img, img.size()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--page", type=int, choices=range(19), default=0)
    parser.add_argument("--radar", action="store_true")
    parser.add_argument("--cinema", action="store_true")
    parser.add_argument("--width", type=int, default=1600)
    parser.add_argument("--height", type=int, default=1000)
    args = parser.parse_args()
    app = QGuiApplication(sys.argv[:1])
    engine = QQmlApplicationEngine()
    engine.addImageProvider("earth", Earth())
    engine.load(QUrl.fromLocalFile(str(ROOT / "gui/design_next/Horizon.qml")))
    if not engine.rootObjects():
        return 1
    window = engine.rootObjects()[0]
    window.resize(args.width, args.height)
    window.setProperty("page", 0 if args.cinema else 5 if args.radar else args.page)
    window.setProperty("radarMode", args.radar)
    window.setProperty("cinema", args.cinema)
    if args.capture:
        def capture():
            args.capture.parent.mkdir(parents=True, exist_ok=True)
            image = window.grabWindow()
            ok = not image.isNull() and image.save(str(args.capture))
            app.exit(0 if ok else 2)
        QTimer.singleShot(1000, capture)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
