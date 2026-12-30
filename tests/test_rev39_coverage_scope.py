"""Repository-wide inventory cannot silently lose unexecuted Python files."""
import json
import subprocess

import pytest

from tools.coverage_gate import tracked_production_paths, validate_inventory


def test_tracked_python_inventory_excludes_tests_but_not_entry_points(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    wanted = ["main.py", "setup.py", "plugins/example.py", "tools/doctor.py", "core/unused.py"]
    other = ["tests/case.py", "tools/test_tool.py", "providers/_tests.py", "README.md"]
    for name in wanted + other:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("pass\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    (tmp_path / "untracked.py").write_text("pass\n", encoding="utf-8")
    assert tracked_production_paths(tmp_path) == sorted(wanted)
    (tmp_path / "main.py").unlink()
    with pytest.raises(RuntimeError, match="Tracked Python source is missing"):
        tracked_production_paths(tmp_path)


def test_report_inventory_detects_missing_and_unexpected_files(tmp_path):
    path = tmp_path / "coverage.json"
    path.write_text(json.dumps({"files": {"core\\example.py": {}, "main.py": {}}}), encoding="utf-8")
    validate_inventory(path, ["core/example.py", "main.py"])
    with pytest.raises(RuntimeError, match="missing=.*unused.py"):
        validate_inventory(path, ["core/example.py", "main.py", "unused.py"])
    with pytest.raises(RuntimeError, match="unexpected=.*main.py"):
        validate_inventory(path, ["core/example.py"])
