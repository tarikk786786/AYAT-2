"""Regression tests for developer launch and read-only remote network setup."""
import subprocess
from unittest.mock import Mock, patch

import pytest

from actions import dev_agent
from dashboard import server


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    monkeypatch.setattr("core.security_hub.tool_execution_blocked", lambda: False)
    monkeypatch.setattr(server, "_BLOCK_CACHE", None)
    monkeypatch.setattr(server, "_ACCESS_ASKED", False)


def test_remote_setup_never_creates_elevated_script_or_changes_rules(monkeypatch):
    blocked = [("owner-managed rule", r"C:\Python\python.exe")]
    monkeypatch.setattr(server, "blocking_firewall_rules", lambda **_: blocked)
    command = Mock(return_value=Mock(returncode=0, stdout="No rules match"))
    fake_script = Mock(side_effect=AssertionError("must never create an elevated script"))
    monkeypatch.setattr(subprocess, "run", command)
    monkeypatch.setattr("tempfile.mkstemp", fake_script)
    with patch("sys.platform", "win32"):
        server.fix_network_access(8000, 8001)
    fake_script.assert_not_called()
    for call in command.call_args_list:
        assert call.args[0][:5] == ["netsh", "advfirewall", "firewall", "show", "rule"]


def test_remote_setup_nonwindows_is_also_read_only(monkeypatch):
    command = Mock(return_value=Mock(returncode=0, stdout="Status: active"))
    monkeypatch.setattr(subprocess, "run", command)
    with patch("sys.platform", "linux"):
        server.fix_network_access(8000, 8001)
    command.assert_not_called()


def test_windows_rule_query_failure_does_not_claim_network_access(monkeypatch):
    monkeypatch.setattr(subprocess, "run", Mock(return_value=Mock(returncode=1, stdout="Access denied")))
    with patch("sys.platform", "win32"):
        result = server.report_network_access(8001)
    assert result is False


def test_vscode_never_uses_shell_even_with_metacharacters(tmp_path, monkeypatch):
    project = tmp_path / "fixture & echo harmless"
    project.mkdir()
    exe = tmp_path / "code"
    exe.write_text("fixture", encoding="utf-8")
    monkeypatch.setattr(dev_agent.shutil, "which", lambda _: str(exe))
    launch = Mock(return_value=Mock(poll=lambda: None))
    monkeypatch.setattr(dev_agent.subprocess, "Popen", launch)
    monkeypatch.setattr(dev_agent.time, "sleep", lambda *_: None)
    with patch("sys.platform", "linux"):
        result = dev_agent._open_vscode(project)
    assert result is True
    args, kwargs = launch.call_args
    assert args[0] == [str(exe), str(project)]
    assert not kwargs.get("shell", False)


def test_vscode_missing_or_stop_never_launches(tmp_path, monkeypatch):
    monkeypatch.setattr(dev_agent.shutil, "which", lambda _: None)
    launch = Mock()
    monkeypatch.setattr(dev_agent.subprocess, "Popen", launch)
    with patch("sys.platform", "linux"):
        assert not dev_agent._open_vscode(tmp_path)
    monkeypatch.setattr("core.security_hub.tool_execution_blocked", lambda: True)
    with patch("sys.platform", "linux"):
        assert not dev_agent._open_vscode(tmp_path)
    launch.assert_not_called()


@pytest.mark.parametrize("output", ["Zugriff verweigert", "", "不可用"])
def test_unrecognized_firewall_output_is_not_a_verified_clearance(monkeypatch, output):
    monkeypatch.setattr(subprocess, "run", Mock(return_value=Mock(returncode=0, stdout=output)))
    with patch("sys.platform", "win32"):
        result = server.report_network_access(8001)
    assert result is False
    assert server._BLOCK_CACHE is None


def test_windows_rule_parser_enabled_direction_and_order(monkeypatch):
    import sys
    program = sys.executable
    output = f"""
Rule Name: owner rule
Action: Block
Enabled: Yes
Direction: In
Program: {program}

Rule Name: disabled rule
Enabled: No
Direction: In
Program: {program}
Action: Block

Rule Name: outbound rule
Enabled: Yes
Direction: Out
Program: {program}
Action: Block

Rule Name: different program
Enabled: Yes
Direction: In
Program: C:\\different.exe
Action: Block
"""
    run = Mock(return_value=Mock(returncode=0, stdout=output))
    monkeypatch.setattr(subprocess, "run", run)
    with patch("sys.platform", "win32"):
        assert server.blocking_firewall_rules(cached_only=True) == []
        run.assert_not_called()
        found = server.blocking_firewall_rules()
        assert found == [("owner rule", program.lower())]
        found.clear()
        assert server.blocking_firewall_rules(cached_only=True) == [("owner rule", program.lower())]
        assert server.report_network_access(8001) is False
    run.assert_called_once()


def test_windows_clear_rules_does_not_claim_phone_connectivity(monkeypatch, capsys):
    monkeypatch.setattr(subprocess, "run", Mock(return_value=Mock(returncode=0, stdout="No rules match")))
    with patch("sys.platform", "win32"):
        result = server.report_network_access(8001)
    assert result is True
    assert "LAN reachability is not verified" in capsys.readouterr().out


def test_developer_launch_rejects_windows_command_wrapper(tmp_path, monkeypatch):
    wrapper = tmp_path / "code.cmd"
    wrapper.write_text("fixture", encoding="utf-8")
    monkeypatch.setattr(dev_agent.shutil, "which", lambda _: str(wrapper))
    for name in ("LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)"):
        monkeypatch.delenv(name, raising=False)
    launch = Mock()
    monkeypatch.setattr(dev_agent.subprocess, "Popen", launch)
    with patch("sys.platform", "win32"):
        result = dev_agent._open_vscode(tmp_path)
    assert result is False
    launch.assert_not_called()


def test_windows_valid_exe_launches_directly(tmp_path, monkeypatch):
    exe = tmp_path / "Code.exe"
    exe.write_text("fixture", encoding="utf-8")
    monkeypatch.setattr(dev_agent.shutil, "which", lambda _: str(exe))
    launch = Mock(return_value=Mock(poll=lambda: 0))
    monkeypatch.setattr(dev_agent.subprocess, "Popen", launch)
    with patch("sys.platform", "win32"):
        result = dev_agent._open_vscode(tmp_path)
    assert result is True
    launch.assert_called_once_with([str(exe), str(tmp_path)], shell=False)


def test_qt_remote_panel_uses_cached_status_and_owner_managed_policy(monkeypatch):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt6")
    from PyQt6.QtWidgets import QApplication, QLabel
    from gui.overlays import RemoteKeyOverlay

    app = QApplication.instance() or QApplication([])
    blocked = Mock(return_value=[("fixture rule", "fixture executable")])
    monkeypatch.setattr(server, "blocking_firewall_rules", blocked)
    overlay = RemoteKeyOverlay("https://127.0.0.1:8001", "FIXTURE8")
    try:
        blocked.assert_called_once_with(cached_only=True)
        wording = " ".join(label.text() for label in overlay.findChildren(QLabel))
        assert "AYAT does not alter" in wording
        assert "owner/administrator" in wording
        assert "fixture rule" not in wording
        assert "accept the Windows prompt" not in wording
    finally:
        overlay.close()
        overlay.deleteLater()
        app.processEvents()


def test_refresh_preserves_cached_warning_until_new_query_finishes(monkeypatch):
    import sys
    prior = [("previous known block", sys.executable.lower())]
    monkeypatch.setattr(server, "_BLOCK_CACHE", prior)
    def query(*_args, **_kwargs):
        assert server.blocking_firewall_rules(cached_only=True) == prior
        return Mock(returncode=0, stdout="No rules match")
    run = Mock(side_effect=query)
    monkeypatch.setattr(subprocess, "run", run)
    with patch("sys.platform", "win32"):
        server.fix_network_access(8001)
        assert server.blocking_firewall_rules(cached_only=True) == []
    run.assert_called_once()
