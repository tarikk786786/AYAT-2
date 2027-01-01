"""Real numeric/CSV/JSON core logic: bounded input, honest errors, and finite output."""
import json
import math

import pytest

from core import data_analytics as a


@pytest.mark.parametrize("values", [[], None, [True], [float("nan")], [float("inf")],
                                    ["invalid"], [10**1000], [None], [[1, 2]], [1e308, -1e308]])
def test_invalid_or_unrepresentable_numeric_data(values):
    result = a.analyze_numbers(values)
    assert result["ok"] is False
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("values,mean,forecast", [
    ([0], 0, 0), ([-1, 0, 1], 0, 2), ([1, 2, 3], 2, 4),
    ([1e308, 1e308], 1e308, 1e308), ([1e-200, 2e-200, 3e-200], 0, 0),
])
def test_numeric_boundaries(values, mean, forecast):
    result = a.analyze_numbers(values)
    assert result["ok"]
    assert math.isclose(result["mean"], mean)
    assert math.isclose(result["next_forecast"], forecast)
    json.dumps(result, allow_nan=False)


def test_size_and_anomaly_limits(monkeypatch):
    monkeypatch.setattr(a, "MAX_VALUES", 6)
    assert not a.analyze_numbers([0] * 7)["ok"]
    assert a.analyze_numbers([0, 0, 0, 0, 0, 100])["anomalies"][0]["index"] == 5


@pytest.fixture(autouse=True)
def isolate_permission(monkeypatch):
    monkeypatch.setattr("core.security_hub.is_emergency_stopped", lambda: False)


def test_real_csv_unicode_mixed_values(tmp_path):
    path = tmp_path / "fixture.csv"
    path.write_text("नाम,amount\nسلام,1\n🙂,2\nfixture,\n", encoding="utf-8-sig")
    res = a.analyze_csv_file(path)
    assert res["ok"] and res["rows"] == 3
    assert res["columns"] == ["नाम", "amount"]
    assert res["numeric_summaries"]["amount"]["mean"] == 1.5
    assert res["skipped_non_numeric"]["amount"] == 1
    json.dumps(res, allow_nan=False)


@pytest.mark.parametrize("content", ["x,x\n1,2\n", ",x\n1,2\n", "x\n1,2\n",
                                    "x\nNaN\n", "x\nInfinity\n", 'x\n"unterminated'])
def test_csv_malformed_fail_closed(tmp_path, content):
    path = tmp_path / "bad.csv"
    path.write_text(content, encoding="utf-8")
    assert not a.analyze_csv_file(path)["ok"]


def test_csv_size_rows_columns_and_stop(tmp_path, monkeypatch):
    path = tmp_path / "data.csv"
    path.write_text("x,y\n1,2\n3,4\n", encoding="utf-8")
    with monkeypatch.context() as m:
        m.setattr(a, "MAX_CSV_BYTES", 4)
        assert not a.analyze_csv_file(path)["ok"]
    with monkeypatch.context() as m:
        m.setattr(a, "MAX_CSV_ROWS", 1)
        assert not a.analyze_csv_file(path)["ok"]
    with monkeypatch.context() as m:
        m.setattr(a, "MAX_CSV_COLUMNS", 1)
        assert not a.analyze_csv_file(path)["ok"]
    with monkeypatch.context() as m:
        m.setattr(a, "MAX_CSV_CELLS", 3)
        assert not a.analyze_csv_file(path)["ok"]
    assert not a.analyze_csv_file(tmp_path)["ok"]
    assert not a.analyze_csv_file(tmp_path / "missing.csv")["ok"]
    monkeypatch.setattr("core.security_hub.is_emergency_stopped", lambda: True)
    assert "Emergency stop" in a.analyze_csv_file(path)["error"]


@pytest.mark.parametrize("raw", [None, "", "{", "[NaN]", "[Infinity]", "[1e999]", "[" * 2000 + "]" * 2000])
def test_json_bad_values(raw):
    assert not a.validate_json_data(raw)["ok"]


def test_json_unicode_and_bounded(monkeypatch):
    assert a.validate_json_data('{"سلام":"🙂"}') == {"ok": True, "type": "dict", "size": 1}
    monkeypatch.setattr(a, "MAX_JSON_CHARS", 3)
    assert not a.validate_json_data("[1,2]")["ok"]
