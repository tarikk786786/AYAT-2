"""Application entry point for python -m ayat and packaged AYAT.exe."""

from __future__ import annotations

import getpass
import os
import sys
from pathlib import Path

from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from ayat.core.controller import AyatController
from ayat.ui.main_window import MainWindow


def get_data_dir() -> Path:
    """Return the user-data directory separate from bundled application resources."""
    override = os.environ.get("AYAT_DATA_DIR")
    if override:
        return Path(override)
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "AYAT" / "Independent"
    return Path.home() / ".ayat" / "independent"


def _instance_server_name() -> str:
    user = getpass.getuser() or "default"
    safe = "".join(ch if ch.isalnum() else "_" for ch in user)
    return f"AYAT_Independent_{safe}"


def _forward_to_running_instance(server_name: str) -> bool:
    socket = QLocalSocket()
    socket.connectToServer(server_name)
    if not socket.waitForConnected(400):
        return False
    socket.write(b"FOCUS\n")
    socket.waitForBytesWritten(400)
    socket.disconnectFromServer()
    return True


def main(argv: list[str] | None = None) -> int:
    """Launch the single-instance native AYAT application."""
    app = QApplication(sys.argv if argv is None else argv)
    app.setApplicationName("AYAT")

    server_name = _instance_server_name()
    if _forward_to_running_instance(server_name):
        return 0

    QLocalServer.removeServer(server_name)
    instance_server = QLocalServer()
    instance_server.listen(server_name)

    data_dir = get_data_dir()
    controller = AyatController(data_dir / "ayat.sqlite")
    window = MainWindow(controller)

    def _on_new_connection() -> None:
        conn = instance_server.nextPendingConnection()
        if conn is not None:
            conn.close()
        window.showNormal()
        window.raise_()
        window.activateWindow()

    instance_server.newConnection.connect(_on_new_connection)

    controller.start()
    window.show()
    exit_code = app.exec()
    instance_server.close()
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
