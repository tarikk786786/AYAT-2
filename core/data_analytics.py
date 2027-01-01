"""Bounded local numeric and CSV analysis; malformed data never reports success."""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path
from typing import Any

import numpy as np

MAX_VALUES = 100_000
MAX_CSV_BYTES = 8 * 1024 * 1024
MAX_CSV_ROWS = 50_000
MAX_CSV_COLUMNS = 128
MAX_CSV_CELLS = 250_000
MAX_JSON_CHARS = 2_000_000
MAX_JSON_DEPTH = 128


def analyze_numbers(values: list[float]) -> dict[str, Any]:
    if not isinstance(values, (list, tuple)) or not values or len(values) > MAX_VALUES:
        return {"ok": False, "error": "Provide a non-empty bounded numeric series."}
    try:
        if any(isinstance(x, bool) for x in values):
            raise ValueError("Boolean is not numeric data")
        arr = np.asarray([float(x) for x in values], dtype=np.float64)
        if not np.isfinite(arr).all():
            raise ValueError("Non-finite data")
        # Scaling by magnitude avoids intermediate overflow for large finite inputs.
        scale = float(np.max(np.abs(arr))) or 1.0
        norm = arr / scale
        mean, std = float(np.mean(norm)), float(np.std(norm))
        z_scores = (norm - mean) / std if std > 0 else np.zeros_like(norm)
        anomalies = [{"index": int(i), "value": float(arr[i]),
                      "z_score": round(float(z_scores[i]), 2)}
                     for i in np.flatnonzero(np.abs(z_scores) >= 2.0)]
        if arr.size >= 2:
            x = np.arange(arr.size, dtype=np.float64)
            slope, intercept = np.polyfit(x, norm, 1)
            next_val = float(slope * arr.size + intercept)
        else:
            slope, next_val = 0.0, float(norm[0])
        result = {
            "ok": True, "count": int(arr.size), "min": float(np.min(arr)),
            "max": float(np.max(arr)), "mean": round(mean * scale, 4),
            "median": round(float(np.median(norm)) * scale, 4),
            "std": round(std * scale, 4), "trend_slope": round(float(slope) * scale, 4),
            "next_forecast": round(next_val * scale, 4), "anomalies": anomalies,
        }
        if any(isinstance(v, float) and not math.isfinite(v) for v in result.values()):
            return {"ok": False, "error": "Result exceeds finite numeric range."}
        return result
    except (ValueError, TypeError, OverflowError, FloatingPointError, np.linalg.LinAlgError):
        return {"ok": False, "error": "Invalid numeric series or numerical failure."}


def analyze_csv_file(path: str | Path) -> dict[str, Any]:
    from core.security_hub import tool_execution_blocked
    if tool_execution_blocked():
        return {"ok": False, "error": "Emergency stop active."}
    try:
        p = Path(path)
        if not p.is_file() or p.stat().st_size > MAX_CSV_BYTES:
            return {"ok": False, "error": "CSV file missing, not regular, or exceeds size limit."}
        # A bounded read also handles growth between stat and open.
        with p.open("rb") as f:
            raw = f.read(MAX_CSV_BYTES + 1)
        if len(raw) > MAX_CSV_BYTES:
            return {"ok": False, "error": "CSV exceeds size limit."}
        import io
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
        cols = reader.fieldnames or []
        if len(cols) > MAX_CSV_COLUMNS or len(set(cols)) != len(cols) or any(not c.strip() for c in cols):
            return {"ok": False, "error": "CSV headers are invalid or exceed limits."}
        values: dict[str, list[float]] = {col: [] for col in cols}
        skipped = dict.fromkeys(cols, 0)
        rows = 0
        for row in reader:
            rows += 1
            if (rows > MAX_CSV_ROWS or rows * len(cols) > MAX_CSV_CELLS or None in row):
                return {"ok": False, "error": "CSV exceeds row/cell limits or has extra fields."}
            if rows % 256 == 0 and tool_execution_blocked():
                return {"ok": False, "error": "Emergency stop active."}
            for col in cols:
                val = (row.get(col) or "").strip()
                try:
                    number = float(val)
                except ValueError:
                    skipped[col] += 1
                    continue
                if not math.isfinite(number):
                    return {"ok": False, "error": "CSV contains non-finite numeric data."}
                values[col].append(number)
        summaries = {col: analyze_numbers(nums) for col, nums in values.items() if nums}
        if tool_execution_blocked():
            return {"ok": False, "error": "Emergency stop active."}
        if any(not stats["ok"] for stats in summaries.values()):
            return {"ok": False, "error": "CSV contains a column with unrepresentable statistics."}
        return {"ok": True, "rows": rows, "columns": cols, "numeric_summaries": summaries,
                "skipped_non_numeric": {col: skipped[col] for col in summaries}}
    except (OSError, ValueError, TypeError, csv.Error):
        return {"ok": False, "error": "CSV could not be read or parsed."}


def validate_json_data(raw_text: str) -> dict[str, Any]:
    if not isinstance(raw_text, str) or len(raw_text) > MAX_JSON_CHARS:
        return {"ok": False, "error": "JSON must be text within the size limit."}

    def reject_constant(_):
        raise ValueError("Non-standard JSON constant")

    def finite_float(value):
        result = float(value)
        if not math.isfinite(result):
            raise ValueError("Non-finite JSON number")
        return result

    # Bound nesting before the C parser runs, independent of interpreter recursion limits.
    depth, quoted, escaped = 0, False, False
    for char in raw_text:
        if quoted:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                quoted = False
        elif char == '"':
            quoted = True
        elif char in "[{":
            depth += 1
            if depth > MAX_JSON_DEPTH:
                return {"ok": False, "error": "JSON exceeds nesting limit."}
        elif char in "]}":
            depth -= 1
    try:
        parsed = json.loads(raw_text, parse_constant=reject_constant, parse_float=finite_float)
        return {"ok": True, "type": type(parsed).__name__,
                "size": len(parsed) if hasattr(parsed, "__len__") else 1}
    except (ValueError, RecursionError, OverflowError):
        return {"ok": False, "error": "Invalid or excessively nested JSON."}
