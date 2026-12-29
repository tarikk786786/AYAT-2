"""Native PySide6 main window for AYAT (M00 Foundation)."""

from __future__ import annotations

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ayat import APP_CREATOR, APP_EDITION, APP_NAME, __version__
from ayat.core.contracts import CommandRequest, RuntimeEvent, TaskRecord
from ayat.core.controller import AyatController

_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #0f0d17;
    color: #ede9fe;
    font-family: "Segoe UI", sans-serif;
    font-size: 13px;
}
QFrame#HeaderBar, QFrame#CommandDock {
    background-color: #171326;
    border: 1px solid #2b2345;
    border-radius: 8px;
}
QListWidget, QTextEdit {
    background-color: #141020;
    border: 1px solid #2b2345;
    border-radius: 6px;
    padding: 6px;
}
QLineEdit {
    background-color: #1b162d;
    border: 1px solid #3c3163;
    border-radius: 6px;
    padding: 8px 10px;
    color: #f5f3ff;
}
QLineEdit:focus {
    border-color: #8b5cf6;
}
QPushButton {
    background-color: #5b21b6;
    color: #ffffff;
    border: none;
    border-radius: 6px;
    padding: 8px 14px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #6d28d9;
}
QPushButton#StopButton {
    background-color: #7f1d1d;
}
QPushButton#StopButton:hover {
    background-color: #991b1b;
}
"""


class UiEventBridge(QObject):
    """Thread-safe Qt bridge from controller events to GUI slots."""

    event_received = Signal(object)


class MainWindow(QMainWindow):
    """Single native Qt window for AYAT."""

    def __init__(self, controller: AyatController) -> None:
        super().__init__()
        self._controller = controller
        self._bridge = UiEventBridge(self)
        self._bridge.event_received.connect(self._on_runtime_event)
        self._controller.subscribe(self._bridge.event_received.emit)

        self.setWindowTitle(f"{APP_NAME} — Personal Intelligence ({APP_EDITION})")
        self.resize(1120, 720)
        self.setMinimumSize(820, 540)
        self.setStyleSheet(_STYLESHEET)

        self._build_ui()
        self.refresh_tasks()

    def _build_ui(self) -> None:
        central = QWidget(self)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(12, 12, 12, 12)
        root_layout.setSpacing(10)

        # Top bar
        header = QFrame()
        header.setObjectName("HeaderBar")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(12, 8, 12, 8)
        self.title_label = QLabel(f"<b>{APP_NAME}</b> / PERSONAL INTELLIGENCE")
        self.status_label = QLabel("State: Ready  •  Mode: Offline Deterministic  •  Cost: INR 0")
        header_layout.addWidget(self.title_label)
        header_layout.addStretch(1)
        header_layout.addWidget(self.status_label)
        root_layout.addWidget(header)

        # Main 3-pane splitter
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left navigation
        self.nav_list = QListWidget()
        self.nav_list.addItems(["Home / Companion", "Tasks", "About"])
        self.nav_list.setCurrentRow(0)
        self.nav_list.setMaximumWidth(210)
        splitter.addWidget(self.nav_list)

        # Center stack
        self.center_stack = QStackedWidget()

        home_page = QWidget()
        home_layout = QVBoxLayout(home_page)
        self.viewport_banner = QLabel(
            "M00 Native Foundation Active\n"
            "Enter a deterministic command below (e.g., 'Set a timer for 10 seconds')."
        )
        self.viewport_banner.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.viewport_banner.setStyleSheet("padding: 18px; border: 1px dashed #3c3163; border-radius: 8px;")
        home_layout.addWidget(self.viewport_banner)

        self.transcript_log = QTextEdit()
        self.transcript_log.setReadOnly(True)
        home_layout.addWidget(self.transcript_log, stretch=1)
        self.center_stack.addWidget(home_page)

        tasks_page = QWidget()
        tasks_page_layout = QVBoxLayout(tasks_page)
        tasks_page_layout.addWidget(QLabel("Persisted Tasks (SQLite WAL):"))
        self.full_tasks_list = QListWidget()
        tasks_page_layout.addWidget(self.full_tasks_list, stretch=1)
        self.center_stack.addWidget(tasks_page)

        about_page = QWidget()
        about_layout = QVBoxLayout(about_page)
        about_label = QLabel(
            f"<h3>{APP_NAME} — Personal Intelligence</h3>"
            f"<p>Edition: {APP_EDITION}<br>"
            f"Creator: {APP_CREATOR}<br>"
            f"Version: {__version__}</p>"
            "<p>Independent native Windows PySide6 build.</p>"
        )
        about_label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        about_layout.addWidget(about_label)
        self.center_stack.addWidget(about_page)

        self.nav_list.currentRowChanged.connect(self.center_stack.setCurrentIndex)
        splitter.addWidget(self.center_stack)

        # Right context drawer
        drawer = QWidget()
        drawer.setMaximumWidth(320)
        drawer_layout = QVBoxLayout(drawer)
        drawer_layout.setContentsMargins(0, 0, 0, 0)
        drawer_layout.addWidget(QLabel("<b>Tasks & Receipts</b>"))
        self.task_drawer_list = QListWidget()
        drawer_layout.addWidget(self.task_drawer_list, stretch=1)

        self.cancel_btn = QPushButton("Cancel Selected Task")
        self.cancel_btn.clicked.connect(self._on_cancel_selected)
        drawer_layout.addWidget(self.cancel_btn)
        splitter.addWidget(drawer)

        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)
        root_layout.addWidget(splitter, stretch=1)

        # Persistent bottom command dock
        dock = QFrame()
        dock.setObjectName("CommandDock")
        dock_layout = QHBoxLayout(dock)
        dock_layout.setContentsMargins(10, 8, 10, 8)
        self.command_input = QLineEdit()
        self.command_input.setPlaceholderText("Type a command (e.g. Set a timer for 10 seconds)...")
        self.command_input.returnPressed.connect(self.submit_current_input)

        self.send_btn = QPushButton("Send")
        self.send_btn.clicked.connect(self.submit_current_input)

        self.stop_btn = QPushButton("Stop All")
        self.stop_btn.setObjectName("StopButton")
        self.stop_btn.clicked.connect(self._on_stop_all)

        dock_layout.addWidget(self.command_input, stretch=1)
        dock_layout.addWidget(self.send_btn)
        dock_layout.addWidget(self.stop_btn)
        root_layout.addWidget(dock)

        self.setCentralWidget(central)

    def submit_current_input(self) -> None:
        """Submit the current command dock text to the controller."""
        text = self.command_input.text().strip()
        if not text:
            return
        self.command_input.clear()
        self.transcript_log.append(f"<b>You:</b> {text}")
        receipt = self._controller.submit_command(CommandRequest(text=text, source="ui_text"))
        self.transcript_log.append(f"<b>AYAT [{receipt.status}]:</b> {receipt.message}")
        self.refresh_tasks()

    def refresh_tasks(self) -> None:
        """Reload persisted tasks from the controller store into UI lists."""
        tasks: list[TaskRecord] = self._controller.list_tasks(limit=50)
        self.task_drawer_list.clear()
        self.full_tasks_list.clear()
        for task in tasks:
            line = f"[{task.status}] {task.title} • due {task.due_at_utc} ({task.task_id})"
            drawer_item = QListWidgetItem(line)
            drawer_item.setData(Qt.ItemDataRole.UserRole, task.task_id)
            self.task_drawer_list.addItem(drawer_item)
            self.full_tasks_list.addItem(line)

    def _on_cancel_selected(self) -> None:
        item = self.task_drawer_list.currentItem()
        if item is None:
            return
        task_id = item.data(Qt.ItemDataRole.UserRole)
        if task_id:
            self._controller.cancel_task(str(task_id))
            self.refresh_tasks()

    def _on_stop_all(self) -> None:
        for task in self._controller.list_tasks(limit=50):
            if task.status in ("queued", "running"):
                self._controller.cancel_task(task.task_id)
        self.status_label.setText("State: Stopped pending tasks")
        self.refresh_tasks()

    def _on_runtime_event(self, event: RuntimeEvent) -> None:
        if event.event_type == "task.completed":
            title = event.payload.get("title", event.task_id)
            self.transcript_log.append(f"<b>[Event]</b> {title} ({event.task_id}) completed.")
            self.status_label.setText(f"State: Completed {event.task_id}")
            self.refresh_tasks()
        elif event.event_type == "task.cancelled":
            self.transcript_log.append(f"<b>[Event]</b> {event.task_id} cancelled.")
            self.refresh_tasks()

    def closeEvent(self, event) -> None:  # type: ignore[override]
        """Unsubscribe from controller and shut down cleanly."""
        self._controller.unsubscribe(self._bridge.event_received.emit)
        self._controller.shutdown()
        super().closeEvent(event)
