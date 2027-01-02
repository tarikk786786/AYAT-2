"""Local-only controls. No agent output is sent to the conversation or tool bus."""
import threading
from PyQt6.QtCore import QTimer, QUrl, pyqtSignal, Qt
from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QWidget, QTabWidget, QPlainTextEdit,
                             QPushButton, QLineEdit, QComboBox, QMessageBox, QFormLayout,
                             QCheckBox, QLabel)
from core import security_hub as policy, watch_link
from core.extension_tasks import ACTIONS
from core.paths import resource
from gui.theme import C
from gui.style import px_font
from memory.config_manager import load_api_keys, update_config_values


class ExtensionPanel(QDialog):
    reply = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("AYAT · Explore")
        self.resize(1060, 700)
        self.setFont(px_font(14))
        self.setStyleSheet(f"""
            QDialog, QWidget {{ background:{C.BG}; color:{C.TEXT}; }}
            QTabWidget::pane {{ border:1px solid {C.BORDER}; }}
            QTabBar::tab {{ background:{C.PANEL}; padding:12px 18px; color:{C.TEXT_DIM}; }}
            QTabBar::tab:selected {{ color:{C.WHITE}; border-bottom:2px solid {C.PRI}; }}
            QPushButton, QComboBox, QPlainTextEdit, QLineEdit {{
                background:{C.PANEL}; border:1px solid {C.BORDER}; padding:9px; border-radius:6px;
            }}
            QPushButton:hover {{ border-color:{C.PRI}; }}
            QLabel {{ color:{C.TEXT_DIM}; padding:6px; }}
        """)
        self.abort = threading.Event()
        self.view = None
        self.tabs = QTabWidget()
        QVBoxLayout(self).addWidget(self.tabs)
        world = self.page("Earth and radar")
        intro = QLabel("Map and radar requests share the visible area with NASA and RainViewer.")
        intro.setWordWrap(True)
        world.addWidget(intro)
        native = QPushButton("Open native weather radar (no WebEngine required)")
        native.clicked.connect(self.native_radar)
        world.addWidget(native)
        self.world_button = QPushButton("Open Earth")
        self.world_button.clicked.connect(self.earth)
        world.addWidget(self.world_button)
        self.world_layout = world
        work = self.page("Agent tasks and memory")
        self.action = QComboBox()
        self.action.addItems(ACTIONS)
        work.addWidget(self.action)
        self.prompt = QPlainTextEdit()
        self.prompt.setPlaceholderText("One task, or the entire replacement value for your Letta ayat block")
        work.addWidget(self.prompt)
        self.run = QPushButton("Review request")
        self.run.clicked.connect(self.dispatch)
        work.addWidget(self.run)
        self.out = QPlainTextEdit()
        self.out.setReadOnly(True)
        self.reply.connect(self.finish)
        work.addWidget(self.out)
        devices = self.page("Amazfit Active")
        devices.addWidget(QLabel("Status only · 30 minutes · enter the ticket in Zepp on your phone"))
        self.ticket = QLineEdit()
        self.ticket.setReadOnly(True)
        self.ticket.setEchoMode(QLineEdit.EchoMode.PasswordEchoOnEdit)
        devices.addWidget(self.ticket)
        for label, issue in (("Create and show ticket", True), ("Revoke ticket", False)):
            b = QPushButton(label)
            b.clicked.connect(lambda _, flag=issue: self.pair(flag))
            devices.addWidget(b)
        devices.addStretch()
        settings = self.page("Connections")
        settings.addWidget(QLabel("Local service tokens · leave blank to keep existing values"))
        form = QFormLayout()
        settings.addLayout(form)
        self.fields = {}
        for name in ("hermes_token", "openclaw_token", "letta_token", "letta_agent_id"):
            entry = QLineEdit()
            if name.endswith("_token"):
                entry.setEchoMode(QLineEdit.EchoMode.Password)
            form.addRow(name.replace("_", " ").title(), entry)
            self.fields[name] = entry
        self.dsp = QCheckBox("Use WebRTC echo and noise processing on next voice connection")
        self.dsp.setChecked(load_api_keys().get("webrtc_audio") is True)
        settings.addWidget(self.dsp)
        save = QPushButton("Save local settings")
        save.clicked.connect(self.save)
        settings.addWidget(save)
        settings.addStretch()
        self.tabs.currentChanged.connect(lambda idx: self.close_world() if idx else None)
        self.guard = QTimer(self)
        self.guard.timeout.connect(self.refresh)
        self.guard.start(500)
        self.finished.connect(self.shutdown)

    def page(self, title):
        page = QWidget()
        self.tabs.addTab(page, title)
        return QVBoxLayout(page)

    def save(self):
        try:
            values = {n: w.text().strip() for n, w in self.fields.items() if w.text().strip()}
            update_config_values(dict(values, webrtc_audio=self.dsp.isChecked()))
            for item in self.fields.values():
                item.clear()
            QMessageBox.information(self, "Connections", "Saved. Service reachability has not been tested.")
        except Exception:
            QMessageBox.warning(self, "Connections", "Could not protect or save these settings.")

    def pair(self, issue):
        try:
            watch_link.revoke()
            self.ticket.clear()
            if issue:
                self.ticket.setEchoMode(QLineEdit.EchoMode.Normal)
                self.ticket.setText(watch_link.issue())
        except Exception:
            QMessageBox.warning(self, "Watch", "Check external communication permission and stop status.")

    def refresh(self):
        if policy.tool_execution_blocked():
            self.abort.set()
            self.out.clear()
            self.pair(False)
        if self.view and (policy.tool_execution_blocked() or not policy.is_permitted("location_monitoring_enabled")):
            self.close_world()

    def close_world(self):
        if self.view:
            self.view.stop()
            self.view.setUrl(QUrl("about:blank"))
            self.view.deleteLater()
            self.view = None
            self.world_button.show()

    def shutdown(self, *_):
        self.guard.stop()
        self.abort.set()
        self.close_world()

    def dispatch(self):
        action = self.action.currentText()
        text = "" if action == "Read Letta" else self.prompt.toPlainText()
        if len(text) > 4000 or (action != "Read Letta" and not text.strip()):
            self.out.setPlainText("Enter 1–4000 characters.")
            return
        box = QMessageBox(self)
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(action + "\n" + text)
        box.setInformativeText("Confirm this exact request. Use only isolated, free agent profiles with external tools disabled. "
                               "Closing AYAT cannot undo a dispatched operation. Replace Letta overwrites the whole ayat block.")
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        if box.exec() != QMessageBox.StandardButton.Yes:
            return
        self.run.setEnabled(False)
        self.out.setPlainText("Checking permissions and dispatching…")
        cancel = self.abort = threading.Event()

        def worker():
            try:
                from core.extension_tasks import run_job
                answer = run_job(action, text, cancel, approved=True)
            except Exception as exc:
                answer = f"Unconfirmed ({type(exc).__name__}). Check permissions, local profile and service log before retrying."
            try:
                self.reply.emit(answer)
            except RuntimeError:
                pass
        threading.Thread(target=worker, daemon=True).start()

    def finish(self, answer):
        self.run.setEnabled(True)
        if not self.abort.is_set() and not policy.tool_execution_blocked():
            self.out.setPlainText(answer)

    def native_radar(self):
        from gui.native_radar import NativeRadarDialog
        dialog = NativeRadarDialog(self)
        dialog.exec()
        dialog.deleteLater()

    def earth(self):
        if not policy.is_permitted("location_monitoring_enabled"):
            self.world_button.setText("Location permission required · check privacy settings and retry")
            return
        try:
            from PyQt6.QtWebEngineWidgets import QWebEngineView
            from PyQt6.QtWebEngineCore import QWebEngineSettings, QWebEngineProfile, QWebEngineUrlRequestInterceptor
            folder = resource() / "extensions" / "world"
            if not (folder / "build" / "earth.html").is_file():
                raise FileNotFoundError

            class OnlyMaps(QWebEngineUrlRequestInterceptor):
                def interceptRequest(self, request):
                    u = request.requestUrl()
                    if u.scheme() in ("data", "blob", "about"):
                        return
                    if u.isLocalFile() and u.toLocalFile() in {
                        str((folder / f).resolve()).replace(chr(92), "/")
                        for f in ("build/earth.html",)
                    }:
                        return
                    if (u.scheme() == "https" and u.port(443) == 443 and u.host() in
                        {"gibs.earthdata.nasa.gov", "api.rainviewer.com", "tilecache.rainviewer.com"}
                            and policy.is_permitted("location_monitoring_enabled")):
                        return
                    request.block(True)

            profile = QWebEngineProfile(self)
            self.interceptor = OnlyMaps(profile)
            profile.setUrlRequestInterceptor(self.interceptor)
            self.view = QWebEngineView(profile, self)
            self.view.destroyed.connect(profile.deleteLater)
            self.view.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True)
            self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
            self.world_layout.addWidget(self.view, 1)
            self.world_button.hide()
            url = QUrl.fromLocalFile(str(folder / "build" / "earth.html"))
            from core.resource_governor import determine_resource_mode
            if policy.is_permitted("reduced_motion") or determine_resource_mode() != "normal":
                url.setFragment("still")
            self.view.load(url)
        except Exception as exc:
            self.close_world()
            self.world_button.setText(f"Earth unavailable ({type(exc).__name__}) · check WebEngine and world build")
