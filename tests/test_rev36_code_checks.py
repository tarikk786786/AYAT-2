"""Real fixture projects exercise developer analysis without running user code."""
import pytest
from core import code_checks as checks


@pytest.mark.parametrize("path", [".env", ".env.local", "config/api_keys.json", "keys/private.pem",
                                  "config/credentials.yaml", "config\\api_keys.json", "local/state.json", "logs/a.log"])
def test_protected_paths(tmp_path, path):
    (tmp_path / ".gitignore").write_text("local/\n*.log\n!local/ok.json\n")
    assert checks.Protection(tmp_path).reason(path)


def test_code_detection_guides_and_fingerprint(tmp_path):
    (tmp_path / "app.py").write_text("def run(): return 1\n")
    (tmp_path / "test_app.py").write_text("def test_one(): assert True\n")
    (tmp_path / "requirements.txt").write_text("fastapi>=1\n# note\npytest\n")
    (tmp_path / "AGENTS.md").write_text("Preserve existing APIs.")
    stack = checks.detect_stack(tmp_path)
    assert stack["languages"] == ["Python"]
    assert stack["entry_points"] == ["app.py"] and "fastapi" in stack["frameworks"]
    assert stack["test_name"] == "pytest"
    assert "Preserve existing APIs" in checks.project_guide(tmp_path, stack)
    assert "tests: pytest" in checks.describe_stack(stack)
    fingerprint = checks.fingerprint(tmp_path)
    (tmp_path / "test_app.py").write_text("def test_one(): assert 1 == 2\n")
    assert checks.fingerprint(tmp_path) != fingerprint
    assert checks.Protection(tmp_path).reason("api_keys.py") == ""


def test_syntax_and_dropped_config_data(tmp_path):
    problems = checks.syntax_problems(tmp_path, {"a.py":"def bad(:", "a.json":"{", "a.toml":"[",
                                                 "good.py":"value = 1", "good.json":"{}"})
    assert set(problems) == {"a.py", "a.json", "a.toml"}
    assert checks.dropped_data("cfg.json",'{"setting":{"a":1,"b":2},"keep":3}', '{"setting":{"a":2}}') == "keep, setting.b"
    assert checks.dropped_data("cfg.toml","[table]\na=1\nb=2","[table]\na=2") == "table.b"
    assert checks.dropped_data("cfg.json","not json","{}") == ""


def test_test_runner_distinguishes_new_failures(tmp_path):
    (tmp_path / "test_demo.py").write_text("def test_ok(): assert True\n")
    stack = checks.detect_stack(tmp_path)
    baseline = checks.run_tests(tmp_path, stack)
    assert baseline["ok"]
    (tmp_path / "test_demo.py").write_text("def test_bad(): assert False\n")
    changed = checks.run_tests(tmp_path, stack)
    assert not changed["ok"] and "test_bad" in str(changed["failed"])
    assert "fail after" in checks.test_regressions(baseline, changed)
    assert checks.test_regressions(changed, changed) == ""
