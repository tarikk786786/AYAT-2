"""The strict target includes decision branches and no hidden exclusions."""
import json
from pathlib import Path
import pytest
from tools.coverage_gate import enforce_floors, write_gap_report


def evidence(tmp_path, lines=0, arcs=0, excluded=0, branch_mode=True):
    summary={"num_statements":100,"missing_lines":lines,"num_branches":10,
             "missing_branches":arcs,"excluded_lines":excluded,"percent_covered":100}
    report={"meta":{"branch_coverage":branch_mode},"totals":summary,
            "files":{"main.py":{"summary":summary,"missing_lines":list(range(lines)),
                                 "missing_branches":[[i,i+1] for i in range(arcs)]}}}
    p=tmp_path/"combined.json";p.write_text(json.dumps(report),encoding="utf-8")
    return p


@pytest.mark.parametrize("lines,arcs,excluded,met",[(0,0,0,True),(0,1,0,False),(1,0,0,False),(0,0,1,False)])
def test_exact_statement_branch_and_exclusion_target(tmp_path,lines,arcs,excluded,met):
    evidence(tmp_path,lines,arcs,excluded)
    assert write_gap_report(tmp_path) is met
    data=json.loads((tmp_path/"coverage-gaps.json").read_text())
    assert data["remaining_statements"]==lines and data["remaining_branches"]==arcs
    assert data["measured_percent"]==100-lines and data["branch_percent"]==100-10*arcs
    if arcs: assert data["uncovered_files"][0]["missing_branch_arcs"]==[[0,1]]


def test_floor_uses_exact_statement_not_mixed_percentage(tmp_path):
    f=evidence(tmp_path,lines=5,arcs=4)
    enforce_floors(f,95,60)
    with pytest.raises(RuntimeError,match="Statement coverage"):
        enforce_floors(f,95.01)
    with pytest.raises(RuntimeError,match="Branch coverage"):
        enforce_floors(f,95,61)


def test_branch_evidence_required(tmp_path):
    p=evidence(tmp_path,branch_mode=False)
    with pytest.raises(RuntimeError,match="Branch evidence missing"):
        enforce_floors(p,0)


def test_repository_config_has_no_user_exclusion_patterns():
    import coverage
    config=Path(__file__).resolve().parents[1]/".coveragerc"
    c=coverage.Coverage(config_file=str(config))
    assert c.get_option("run:branch") is True
    assert c.get_option("report:exclude_lines")==[]
    assert c.get_option("report:partial_branches")==[]


def test_statement_only_report_cannot_meet_strict_target(tmp_path):
    evidence(tmp_path,branch_mode=False)
    assert write_gap_report(tmp_path) is False
    result=json.loads((tmp_path/"coverage-gaps.json").read_text())
    assert result["target_met"] is False and "branch_percent" not in result


def test_windows_paths_normalized_and_platform_reported(tmp_path):
    p=evidence(tmp_path,lines=1,arcs=1)
    data=json.loads(p.read_text())
    data["files"]={"core\\windows.py":data["files"]["main.py"]}
    p.write_text(json.dumps(data))
    assert write_gap_report(tmp_path) is False
    result=json.loads((tmp_path/"coverage-gaps.json").read_text())
    assert result["uncovered_files"][0]["path"]=="core/windows.py"
    assert set(result["areas"])=={"core"}
    assert result["platform"] and result["python"]


def test_incremental_floors_refuse_excluded_executable_lines(tmp_path):
    p=evidence(tmp_path,excluded=1)
    with pytest.raises(RuntimeError,match="Excluded executable lines"):
        enforce_floors(p,0)
