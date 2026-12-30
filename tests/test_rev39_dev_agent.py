"""Developer agent filesystem, process and human approval regressions."""
import json
import subprocess
from unittest.mock import Mock

import pytest

from actions import dev_agent as dev
from core import confirm, security_hub


@pytest.fixture(autouse=True)
def isolate(monkeypatch, tmp_path):
    monkeypatch.setattr(dev, "PROJECTS_DIR", tmp_path / "projects")
    monkeypatch.setattr(dev, "_JOB", {})
    monkeypatch.setattr(dev, "_player_ref", None)
    monkeypatch.setattr(dev, "_coding_provider", lambda: "")
    monkeypatch.setattr(dev.time, "sleep", lambda *_: None)
    monkeypatch.setattr(security_hub, "tool_execution_blocked", lambda: False)


@pytest.mark.parametrize("rel", ["../escape.py", "/outside.py", "C:\\outside.py", ".git/config",
                                  ".GIT/config", "NUL.txt", "aux", "folder/COM1.py", "x. /a.py",
                                  "bad?.py", "abc:payload", ".", "folder/../escape"])
def test_invalid_model_paths_rejected(tmp_path, rel):
    assert dev._safe_rel(tmp_path, rel) is None


@pytest.mark.parametrize("dep,valid", [("requests>=2,<3", True), ("httpx[http2]==0.28.1", True),
                                        ("--index-url=https://example.invalid", False), ("https://example.invalid/a.whl", False),
                                        ("-r requirements.txt", False), ("../local", False), ("foo @ https://example.invalid", False)])
def test_dependency_plan_rejects_options_and_urls(dep, valid):
    assert dev._valid_dependency(dep) is valid


@pytest.mark.parametrize("command", ["", "nonexistent-ayat-fixture"])
def test_invalid_run_command_not_success(tmp_path, command):
    result = dev._run_project(command, tmp_path, timeout=2)
    assert dev._has_error(result, command)


def test_real_process_exit_status_and_quoted_file(tmp_path):
    script = tmp_path / "file with spaces.py"
    script.write_text("raise SystemExit(7)\n", encoding="utf-8")
    command = 'python "file with spaces.py"'
    result = dev._run_project(command, tmp_path, timeout=5)
    assert "exit code 7" in result and dev._has_error(result, command)
    script.write_text("print('verified output')\n", encoding="utf-8")
    result = dev._run_project(command, tmp_path, timeout=5)
    assert "verified output" in result and not dev._has_error(result, command)


def test_timeout_never_reports_success(tmp_path, monkeypatch):
    monkeypatch.setattr(dev.subprocess, "run", Mock(side_effect=subprocess.TimeoutExpired("fixture", 2)))
    result = dev._run_project("python main.py", tmp_path, timeout=2)
    assert "not verified" in result and dev._has_error(result, "")


def test_traceback_disambiguates_nested_and_windows_paths():
    files = ["main.py", "app/main.py", "other/main.py"]
    output = 'File "C:\\project\\app\\main.py", line 7'
    assert dev._parse_traceback(output, files) == ("app/main.py", 7)
    assert dev._parse_traceback('File "unknown.py", line 4', files) == (None, None)
    assert dev._classify_error("ImportError: cannot import name x") == "import_error"
    assert dev._classify_error("ModuleNotFoundError: no module named x") == "dependency_error"


def model(monkeypatch, text):
    fake = Mock()
    fake.generate_content.return_value = Mock(text=text)
    monkeypatch.setattr(dev, "_get_model", lambda *_: fake)
    return fake


def test_write_new_file_without_overwrite(tmp_path, monkeypatch):
    fake = model(monkeypatch, "<think>private</think>\n```python\nprint('okay')\n```")
    info = {"path": "src/file.py", "description": "fixture", "imports": []}
    assert dev._write_file(info, "fixture", [info], "python", tmp_path, {}) == "print('okay')"
    assert (tmp_path / "src/file.py").read_text() == "print('okay')"
    with pytest.raises(FileExistsError):
        dev._write_file(info, "fixture", [info], "python", tmp_path, {})
    fake.generate_content.assert_called_once()


def test_write_refuses_invalid_output_and_protected_path(tmp_path, monkeypatch):
    fake = model(monkeypatch, "not valid python ???")
    info = {"path": "bad.py"}
    with pytest.raises(ValueError):
        dev._write_file(info, "", [info], "python", tmp_path, {})
    assert not (tmp_path / "bad.py").exists()
    with pytest.raises(ValueError):
        dev._write_file({"path": "../escaped.py"}, "", [], "python", tmp_path, {})
    assert fake.generate_content.call_count == 1


def plan(paths=None, **overrides):
    files = [{"path": p, "imports": []} for p in (paths or ["main.py"])]
    return {"project_name": "sample", "files": files, "entry_point": "main.py",
            "run_command": "python main.py", "dependencies": [], **overrides}


@pytest.mark.parametrize("bad_plan", [
    plan(["main.py", "../outside.py"]), plan(["main.py", "MAIN.py"]),
    plan(["other.py"]), plan(dependencies=["--target=outside"]),
    plan(files=[{"path": "main.py", "imports": "bad"}]),
])
def test_build_refuses_bad_plan_before_writing(monkeypatch, bad_plan):
    monkeypatch.setattr(dev, "_plan_project", lambda *_: bad_plan)
    assert dev._build_project("fixture", "python", "sample", 2).startswith("Planning failed")
    assert not dev.PROJECTS_DIR.exists()


def test_build_does_not_overwrite_existing_folder(monkeypatch):
    project = dev.PROJECTS_DIR / "sample"
    project.mkdir(parents=True)
    existing = project / "main.py"
    existing.write_text("original", encoding="utf-8")
    monkeypatch.setattr(dev, "_plan_project", lambda *_: plan())
    assert "already exists" in dev._build_project("fixture", "python", "sample", 2)
    assert existing.read_text() == "original"


def test_build_writes_but_never_runs_without_approval(monkeypatch):
    monkeypatch.setattr(dev, "_plan_project", lambda *_: plan())
    model(monkeypatch, "print('fixture')")
    install = Mock()
    run = Mock()
    monkeypatch.setattr(dev, "_install_dependencies", install)
    monkeypatch.setattr(dev, "_run_project", run)
    monkeypatch.setattr(dev, "_approve_build_run", lambda *_: False)
    result = dev._build_project("fixture", "python", "sample", 2)
    assert "not approved" in result and "tests not run" in result
    assert (dev.PROJECTS_DIR / "sample/main.py").read_text() == "print('fixture')"
    install.assert_not_called()
    run.assert_not_called()


def test_build_verified_execution_with_explicit_approval(monkeypatch):
    monkeypatch.setattr(dev, "_plan_project", lambda *_: plan())
    model(monkeypatch, "print('verified fixture')")
    monkeypatch.setattr(dev, "_approve_build_run", lambda *_: True)
    monkeypatch.setattr(dev, "_open_vscode", lambda *_: False)
    result = dev._build_project("fixture", "python", "sample", 5)
    assert "completed its smoke run" in result and "verified fixture" in result


def test_approval_binds_content_and_rechecks_emergency_stop(tmp_path, monkeypatch):
    source = tmp_path / "main.py"
    code = "print('approved')"
    source.write_text(code, encoding="utf-8")
    monkeypatch.setattr(confirm, "withdraw", Mock())
    def approve(key, title, detail, run, **kwargs):
        assert "python main.py" in detail and "none" in detail
        run()
    monkeypatch.setattr(confirm, "request", approve)
    assert dev._approve_build_run(tmp_path, "python main.py", [], {"main.py": code})
    source.write_text("changed", encoding="utf-8")
    assert not dev._approve_build_run(tmp_path, "python main.py", [], {"main.py": code})
    monkeypatch.setattr(security_hub, "tool_execution_blocked", lambda: True)
    assert not dev._approve_build_run(tmp_path, "python main.py", [], {"main.py": "changed"})


def test_missing_dependency_does_not_auto_install_from_output(monkeypatch):
    monkeypatch.setattr(dev, "_plan_project", lambda *_: plan())
    model(monkeypatch, "import this_module_does_not_exist")
    monkeypatch.setattr(dev, "_approve_build_run", lambda *_: True)
    monkeypatch.setattr(dev, "_open_vscode", lambda *_: False)
    auto = Mock()
    monkeypatch.setattr(dev, "_try_auto_install", auto)
    result = dev._build_project("fixture", "python", "sample", 5)
    assert "couldn't fully fix" in result and "ModuleNotFoundError" in result
    auto.assert_not_called()


def test_planner_object_contract_and_bad_timeouts(monkeypatch):
    model(monkeypatch, json.dumps(["invalid"]))
    with pytest.raises(ValueError, match="object"):
        dev._plan_project("description", "python")
    for timeout in ["bad", 0, 121]:
        assert "timeout" in dev.dev_agent({"description": "fixture", "timeout": timeout})


def test_real_confirmation_cancellation_and_acceptance(tmp_path, monkeypatch):
    import threading
    source = tmp_path / "main.py"
    code = "print('fixture')"
    source.write_text(code, encoding="utf-8")
    monkeypatch.setattr(confirm, "_pending", None)
    show = threading.Event()
    monkeypatch.setattr(confirm, "_show_cb", lambda *_: show.set())
    monkeypatch.setattr(confirm, "_hide_cb", lambda: None)
    for accepted in (False, True):
        show.clear()
        result = []
        thread = threading.Thread(target=lambda: result.append(
            dev._approve_build_run(tmp_path, "python main.py", [], {"main.py": code})))
        thread.start()
        try:
            assert show.wait(3)
            assert confirm.pending_title() == "Run generated project?"
            confirm.resolve(accepted)
            thread.join(3)
            assert not thread.is_alive() and result == [accepted]
        finally:
            if thread.is_alive():
                confirm.resolve(False)
                thread.join(3)


def test_missing_confirmation_interface_refuses_execution(tmp_path, monkeypatch):
    monkeypatch.setattr(confirm, "_show_cb", None)
    assert not dev._approve_build_run(tmp_path, "python main.py", [], {})
