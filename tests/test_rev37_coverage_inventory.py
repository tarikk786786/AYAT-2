"""The 100% target requires exact statements and measured branches."""
import json

from tools.coverage_gate import write_gap_report


def test_gap_inventory_keeps_uncovered_files_and_exact_total(tmp_path):
    report={
        "files":{
            "actions/zero.py":{"summary":{"num_statements":4,"missing_lines":4,"percent_covered":0},"missing_lines":[1,2,3,4]},
            "core/completed.py":{"summary":{"num_statements":10,"missing_lines":0,"percent_covered":100},"missing_lines":[]},
            "core/partial.py":{"summary":{"num_statements":3,"missing_lines":1,"percent_covered":66.6667},"missing_lines":[9]},
        },
        "totals":{"missing_lines":5,"percent_covered":100*12/17},
    }
    (tmp_path/"combined.json").write_text(json.dumps(report))
    assert not write_gap_report(tmp_path)
    gaps=json.loads((tmp_path/"coverage-gaps.json").read_text())
    assert gaps["target_percent"]==100
    assert not gaps["target_met"] and gaps["remaining_statements"]==5
    assert [f["path"] for f in gaps["uncovered_files"]]==["actions/zero.py","core/partial.py"]
    assert gaps["uncovered_files"][1]["missing_line_numbers"]==[9]
    assert gaps["areas"]["core"]=={"statements":13,"missing":1}
    assert "actions/zero.py" in (tmp_path/"coverage-gaps.md").read_text()


def test_rounding_cannot_pass_100_percent(tmp_path):
    report={"files":{"core/large.py":{"summary":{"num_statements":100000,"missing_lines":1,"percent_covered":99.999},"missing_lines":[9]}},"totals":{"missing_lines":1,"percent_covered":99.999}}
    (tmp_path/"combined.json").write_text(json.dumps(report))
    write_gap_report(tmp_path)
    assert not json.loads((tmp_path/"coverage-gaps.json").read_text())["target_met"]


def test_exact_complete_target(tmp_path):
    report={"meta":{"branch_coverage":True},"files":{"core/complete.py":{"summary":{"num_statements":1,"missing_lines":0,"percent_covered":100,"num_branches":0,"missing_branches":0},"missing_lines":[],"missing_branches":[]}},"totals":{"missing_lines":0,"percent_covered":100,"num_branches":0,"missing_branches":0,"excluded_lines":0}}
    (tmp_path/"combined.json").write_text(json.dumps(report))
    assert write_gap_report(tmp_path) is True
    assert json.loads((tmp_path/"coverage-gaps.json").read_text())["target_met"]
