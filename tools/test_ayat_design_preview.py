"""Native, isolated visual prototype smoke; never launches the AYAT runtime."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.ayat_design_preview import Earth
from PyQt6.QtCore import QUrl, QObject, QPointF, Qt
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtQml import QQmlApplicationEngine
from PyQt6.QtTest import QTest
from PyQt6.QtQuick import QQuickItem


def main():
    app = QGuiApplication(sys.argv[:1])
    engine = QQmlApplicationEngine()
    engine.addImageProvider("earth", Earth())
    engine.load(QUrl.fromLocalFile(str(ROOT / "gui/design_next/Horizon.qml")))
    assert engine.rootObjects()
    window = engine.rootObjects()[0]
    window.resize(1600, 1000)
    QTest.qWait(200)
    assert len(window.property("sections").toVariant()) == 19
    for i in range(19):
        window.setProperty("page", i)
        QTest.qWait(35)
        assert window.property("page") == i
        assert not window.grabWindow().isNull()
    window.setProperty("page", 5)
    QTest.qWait(80)
    def click(name):
        item = window.findChild(QQuickItem, name)
        assert item is not None and item.isVisible(), name
        pos = item.mapToScene(QPointF(item.width()/2, item.height()/2)).toPoint()
        QTest.mouseClick(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos)
        QTest.qWait(80)
    click("radarButton")
    assert window.property("radarMode")
    window.setProperty("page", 0)
    window.setProperty("draft", "Keep this draft")
    QTest.qWait(60)
    click("stopButton")
    assert window.property("stopped") and window.property("draft") == "Keep this draft"
    assert not window.findChild(QQuickItem, "commandPreview").property("enabled")
    click("stopButton")
    assert window.findChild(QObject, "stopDialog").property("visible")
    window.setProperty("stopped", False)
    window.findChild(QObject, "stopDialog").setProperty("visible", False)
    click("cinemaButton")
    assert window.property("cinema")
    window.setProperty("cinema", False)
    for w,h in [(820,680),(1280,720),(1920,1080)]:
        window.resize(w,h)
        QTest.qWait(70)
        assert window.width() == w and not window.grabWindow().isNull()
    print("PASS: 19 routes, radar selection, blocked draft, stop review, cinema, four sizes")
    app.quit()


if __name__ == "__main__":
    main()
