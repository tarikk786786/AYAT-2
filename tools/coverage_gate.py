"""Reproducible, credential-free statement coverage of the AYAT production tree.

Run only in a disposable checkout: legacy tests deliberately mutate local test
state. Use --report-dir to retain both main-suite and combined evidence.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
LEGACY = [
    "tools/test_activepieces_gateway.py", "tools/test_api_hub.py",
    "tools/test_asterisk_bridge.py", "tools/test_ayat_upgrade.py",
    "tools/test_calling_system.py", "tools/test_failure_scenarios.py",
    "tools/test_hyperlocal_awareness.py", "tools/test_improvement_controller.py",
    "tools/test_multi_brain.py", "tools/test_p0_fixes.py",
    "tools/test_p0_integration_gaps.py", "tools/test_priority_requirements.py",
    "tools/test_realistic_workflows.py", "tools/test_voice_p0.py",
]
LIVE = [
    "tools/test_api_hub.py::test_live_github_discovery_and_cached_invoke",
    "tools/test_hyperlocal_awareness.py::test_live_balasore_and_youtube_rss",
    "tools/test_multi_brain.py::test_live_fallback_and_cache",
    "tools/test_voice_p0.py::test_real_mic_and_speaker_hardware",
]


def write_gap_report(out: Path) -> bool:
    """Track every unexecuted statement; do not hide uncovered files."""
    report = json.loads((out / "combined.json").read_text(encoding="utf-8"))
    files = []
    areas = {}
    for path, evidence in sorted(report["files"].items()):
        summary = evidence["summary"]
        total = summary["num_statements"]
        missing = summary["missing_lines"]
        area = areas.setdefault(path.split("/")[0], {"statements": 0, "missing": 0})
        area["statements"] += total
        area["missing"] += missing
        if missing:
            files.append({
                "path": path, "statements": total, "missing": missing,
                "coverage": summary["percent_covered"],
                "missing_line_numbers": evidence["missing_lines"],
            })
    files.sort(key=lambda f: (-f["missing"], f["path"]))
    totals = report["totals"]
    result = {
        "metric": "production statement coverage",
        "target_percent": 100,
        "measured_percent": totals["percent_covered"],
        "remaining_statements": totals["missing_lines"],
        "target_met": totals["missing_lines"] == 0,
        "areas": areas,
        "uncovered_files": files,
    }
    (out / "coverage-gaps.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# Coverage gap inventory", "",
        f"Target: 100%; measured: {result['measured_percent']:.2f}%; "
        f"remaining statements: {result['remaining_statements']:,}.", "",
        "Statement coverage is not branch, hardware, or feature acceptance.", "",
        "| Production area | Executed | Total | Coverage |", "|---|---:|---:|---:|",
    ]
    for name, area in sorted(areas.items()):
        total = area["statements"]
        hit = total - area["missing"]
        lines.append(f"| {name} | {hit} | {total} | {100*hit/max(1,total):.2f}% |")
    lines += ["", "## Files with uncovered statements (largest gaps first)", "",
              "| File | Missing | Total | Coverage |", "|---|---:|---:|---:|"]
    lines.extend(f"| `{f['path']}` | {f['missing']} | {f['statements']} | "
                 f"{f['coverage']:.2f}% |" for f in files)
    (out / "coverage-gaps.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"100% target: {'MET' if result['target_met'] else 'NOT MET'}; "
          f"{result['remaining_statements']:,} unexecuted statements", flush=True)
    return result["target_met"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report-dir", default="qa-coverage")
    parser.add_argument("--main-floor", type=float, default=40)
    parser.add_argument("--combined-floor", type=float, default=46)
    parser.add_argument("--require-complete", action="store_true",
                        help="fail after retaining evidence unless combined coverage has zero missing statements")
    args = parser.parse_args()
    out = Path(args.report_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    # Never inherit service proxy credentials; all HTTP in the suite is
    # in-process, local loopback, or mocked. No live integration tests here.
    for key in list(env):
        if key.lower() in {"all_proxy", "http_proxy", "https_proxy"}:
            env.pop(key)
    env.update(QT_QPA_PLATFORM="offscreen", COVERAGE_FILE=str(out / ".coverage"),
               PYTHONIOENCODING="utf-8", CI="1")
    with tempfile.TemporaryDirectory(prefix="ayat-coverage-home-") as tmp:
        env.update(HOME=tmp, USERPROFILE=tmp, XDG_CONFIG_HOME=str(Path(tmp)/".config"))

        def run(*args):
            print("+", *args, flush=True)
            subprocess.run([sys.executable, *args], check=True, cwd=ROOT, env=env)

        # Fail immediately if required fixture dependencies are absent: the
        # individual tests can still be run on a minimal developer install.
        run("-c", "import pandas, openpyxl, PIL.Image, docx, pptx, fastapi, multipart, bs4, requests, google.genai")
        run("-m", "coverage", "erase")
        run("-m", "coverage", "run", "-m", "pytest", "tests/", "-q")
        run("-m", "coverage", "json", "-o", str(out / "main.json"))
        run("-m", "coverage", "report", "--fail-under", str(args.main_floor))
        run("-m", "coverage", "run", "--append", "-m", "pytest", *LEGACY,
            *[x for item in LIVE for x in ("--deselect", item)], "-q")
        # Provider self-test modifies settings too; give it a separate home.
        provider_home = str(Path(tmp) / "provider")
        Path(provider_home).mkdir()
        env.update(HOME=provider_home, USERPROFILE=provider_home,
                   XDG_CONFIG_HOME=str(Path(provider_home) / ".config"))
        run("-m", "coverage", "run", "--append", "-m", "providers._tests")
        run("-m", "coverage", "json", "-o", str(out / "combined.json"))
        complete = write_gap_report(out)
        run("-m", "coverage", "xml", "-o", str(out / "coverage.xml"))
        run("-m", "coverage", "html", "-d", str(out / "html"))
        run("-m", "coverage", "report", "--fail-under", str(args.combined_floor))
        if args.require_complete and not complete:
            raise SystemExit("100% acceptance failed: see coverage-gaps.json for every missing statement.")


if __name__ == "__main__":
    main()
