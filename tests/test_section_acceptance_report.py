"""Evidence reports must not turn absent, failed or skipped tests into acceptance."""
from pathlib import Path

import pytest

from tools import section_acceptance as matrix


def test_registry_covers_every_actual_hub_section_and_test_module():
    pytest.importorskip("PyQt6")
    from gui.ayat_hub import SECTIONS
    from gui.workspaces import WORKSPACES

    assert [name for _, name, *_ in matrix.SECTIONS] == [title.split(". ", 1)[-1] for title in SECTIONS]
    root = Path(__file__).resolve().parent
    for index, (workspace, _, backend, rules, live) in enumerate(matrix.SECTIONS):
        assert (workspace, next(ids for name, ids in WORKSPACES if name == workspace)) in WORKSPACES
        assert index in next(ids for name, ids in WORKSPACES if name == workspace)
        assert backend and rules and live
        for selector in backend + rules:
            assert (root / (selector.split("::", 1)[0] + ".py")).is_file()


def test_junit_parser_and_missing_failed_skipped(tmp_path):
    source = tmp_path / "pytest.xml"
    source.write_text("""<testsuites><testsuite>
      <testcase classname="tests.test_example.Test" name="test_ok"/>
      <testcase classname="tests.test_example.Test" name="test_fail"><failure/></testcase>
      <testcase classname="test_example" name="test_skip"><skipped/></testcase>
    </testsuite></testsuites>""")
    cases = matrix.load_cases(source)
    assert matrix.summarize(cases, ["test_example::test_ok"])["status"] == "PASS"
    assert matrix.summarize(cases, ["test_example"])["status"] == "FAIL"
    assert matrix.summarize(cases, ["test_example::test_ok", "test_example::test_skip"])["status"] == "PARTIAL"
    assert matrix.summarize(cases, ["test_example::test_skip"])["status"] == "MISSING"
    assert matrix.summarize(cases, ["test_example::does_not_exist"])["status"] == "MISSING"
    result = matrix.report(source)
    assert len(result["sections"]) == 18 and not result["ok"]
    assert all(row["live_acceptance"]["status"] == "NOT VERIFIED BY THIS RUN" for row in result["sections"])
