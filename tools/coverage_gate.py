"""Reproducible, credential-free statement and branch coverage of the AYAT production tree.

Run only in a disposable checkout: legacy tests deliberately mutate local test
state. Use --report-dir to retain both main-suite and combined evidence.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SCOPED_PACKAGES = frozenset(("core", "memory", "gui", "providers", "actions", "dashboard"))


def tracked_production_paths(root: Path = ROOT) -> list[str]:
    """Inventory source from Git, including never-imported modules and entry points."""
    raw = subprocess.check_output(["git", "ls-files", "-z", "--", "*.py"], cwd=root)
    paths = []
    for path in raw.decode("utf-8").split("\0"):
        if not path:
            continue
        p = Path(path)
        if "tests" in p.parts or p.name.startswith("test_") or p.name == "_tests.py":
            continue
        if not (root / p).is_file():
            raise RuntimeError(f"Tracked Python source is missing: {path}")
        paths.append(p.as_posix())
    if not paths:
        raise RuntimeError("No application Python files found in Git")
    return sorted(set(paths))


def validate_inventory(report: Path, expected: list[str]) -> None:
    """Never report 100% when discovery silently drops an application file."""
    data = json.loads(report.read_text(encoding="utf-8"))
    actual = {p.replace("\\", "/") for p in data["files"]}
    expected_set = set(expected)
    if actual != expected_set:
        raise RuntimeError(f"Coverage inventory mismatch: missing={sorted(expected_set-actual)}, "
                           f"unexpected={sorted(actual-expected_set)}")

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


def statement_percent(total: int, missing: int) -> float:
    return 100.0 * (total - missing) / total if total else 100.0


def enforce_floors(path: Path, statement_floor: float, branch_floor: float | None = None) -> None:
    """Compare exact line and branch ratios, never the mixed coverage percentage."""
    report = json.loads(path.read_text(encoding="utf-8"))
    totals = report["totals"]
    if not report.get("meta", {}).get("branch_coverage") or "num_branches" not in totals:
        raise RuntimeError(f"Branch evidence missing: {path}")
    if totals.get("excluded_lines", 0):
        raise RuntimeError(f"Excluded executable lines: {path}")
    lines = statement_percent(totals["num_statements"], totals["missing_lines"])
    branches = statement_percent(totals["num_branches"], totals["missing_branches"])
    print(f"{path}: statements={lines:.2f}% branches={branches:.2f}%", flush=True)
    if lines < statement_floor:
        raise RuntimeError(f"Statement coverage {lines:.4f}% below {statement_floor}%: {path}")
    if branch_floor is not None and branches < branch_floor:
        raise RuntimeError(f"Branch coverage {branches:.4f}% below {branch_floor}%: {path}")


def write_gap_report(out: Path) -> bool:
    """Track each missing executable line and decision arc, including zero-hit files."""
    report = json.loads((out / "combined.json").read_text(encoding="utf-8"))
    files = []
    areas = {}
    branch_measured = report.get("meta", {}).get("branch_coverage") is True and "num_branches" in report["totals"]
    total_lines = 0
    for path, evidence in sorted(report["files"].items()):
        path = path.replace("\\", "/")  # Windows coverage.py can emit backslash paths.
        summary = evidence["summary"]
        total = summary["num_statements"]
        missing = summary["missing_lines"]
        total_lines += total
        area = areas.setdefault(path.split("/")[0], {"statements": 0, "missing": 0})
        area["statements"] += total
        area["missing"] += missing
        arc_missing = summary.get("missing_branches", 0)
        if missing or arc_missing:
            entry = {
                "path": path, "statements": total, "missing": missing,
                "coverage": statement_percent(total, missing),
                "missing_line_numbers": evidence["missing_lines"],
            }
            if branch_measured:
                entry.update(branches=summary["num_branches"], missing_branches=arc_missing,
                             missing_branch_arcs=evidence["missing_branches"])
            files.append(entry)
    files.sort(key=lambda f: (-f["missing"], -f.get("missing_branches", 0), f["path"]))
    totals = report["totals"]
    exact_statements = totals["missing_lines"] == 0
    exact_branches = branch_measured and totals["missing_branches"] == 0
    excluded = totals.get("excluded_lines", 0)
    result = {
        "metric": "production statement and branch coverage" if branch_measured else "production statement coverage",
        "measured_files": len(report["files"]),
        "platform": platform.system(),
        "python": platform.python_version(),
        "excluded_lines": excluded,
        "target_percent": 100,
        "measured_percent": statement_percent(total_lines, totals["missing_lines"]),
        "remaining_statements": totals["missing_lines"],
        "target_met": exact_statements and exact_branches and excluded == 0,
        "areas": areas,
        "uncovered_files": files,
    }
    if branch_measured:
        result.update(total_branches=totals["num_branches"], remaining_branches=totals["missing_branches"],
                      branch_percent=statement_percent(totals["num_branches"], totals["missing_branches"]))
    (out / "coverage-gaps.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# Coverage gap inventory", "",
        f"Measured on {result['platform']} (Python {result['python']}).", "",
        f"Statement target: 100%; measured: {result['measured_percent']:.2f}%; "
        f"remaining statements: {result['remaining_statements']:,}.",
        f"Excluded executable lines: {excluded}.",
    ]
    if branch_measured:
        lines.append(f"Branch target: 100%; measured: {result['branch_percent']:.2f}%; "
                     f"remaining branches: {result['remaining_branches']:,}.")
    lines += ["", "Automated coverage is not hardware, live provider or feature acceptance.", "",
              "| Production area | Executed | Total | Statement coverage |", "|---|---:|---:|---:|"]
    for name, area in sorted(areas.items()):
        total = area["statements"]
        hit = total - area["missing"]
        lines.append(f"| {name} | {hit} | {total} | {statement_percent(total, area['missing']):.2f}% |")
    lines += ["", "## Files with uncovered statements or branches", "",
              "| File | Missing statements | Total | Statement coverage | Missing branches |",
              "|---|---:|---:|---:|---:|"]
    lines.extend(f"| `{f['path']}` | {f['missing']} | {f['statements']} | "
                 f"{f['coverage']:.2f}% | {f.get('missing_branches', 'not measured')} |" for f in files)
    (out / "coverage-gaps.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"100% target: {'MET' if result['target_met'] else 'NOT MET'}; "
          f"{result['remaining_statements']:,} unexecuted statements, "
          f"{result.get('remaining_branches', 'unmeasured')} unexecuted branches, "
          f"{excluded} excluded lines", flush=True)
    return result["target_met"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report-dir", default="qa-coverage")
    parser.add_argument("--main-floor", type=float, default=45)
    parser.add_argument("--combined-floor", type=float, default=51)
    parser.add_argument("--repo-main-floor", type=float, default=45)
    parser.add_argument("--repo-combined-floor", type=float, default=50)
    parser.add_argument("--combined-branch-floor", type=float, default=37)
    parser.add_argument("--repo-combined-branch-floor", type=float, default=37)
    parser.add_argument("--require-complete", action="store_true",
                        help="fail after retaining evidence unless all tracked Python files have zero missing lines, decision branches and excluded executable lines")
    parser.add_argument("--native-windows", action="store_true", help="Measure the real native Windows Qt acceptance journey too")
    args = parser.parse_args()
    if args.native_windows and sys.platform != "win32":
        parser.error("--native-windows requires a Windows desktop runner")
    out = Path(args.report_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    whole = out / "repository-wide"
    whole.mkdir(exist_ok=True)
    all_paths = tracked_production_paths()
    scoped_paths = [p for p in all_paths if p.split("/")[0] in SCOPED_PACKAGES]
    scoped = "--include=" + ",".join(scoped_paths)
    broad = "--include=" + ",".join(all_paths)
    env = os.environ.copy()
    # Never inherit service proxy credentials; all HTTP in the suite is
    # in-process, local loopback, or mocked. No live integration tests here.
    for key in list(env):
        if key.lower() in {"all_proxy", "http_proxy", "https_proxy"}:
            env.pop(key)
    env.update(QT_QPA_PLATFORM="offscreen", COVERAGE_FILE=str(out / ".coverage"),
               PYTHONIOENCODING="utf-8", PYTHONFAULTHANDLER="1", CI="1")
    with tempfile.TemporaryDirectory(prefix="ayat-coverage-home-") as tmp:
        def isolated_home(home):
            # Keep Windows APPDATA/LOCALAPPDATA separate as well: optional
            # providers and runtime pins otherwise resolve to the host profile.
            home = Path(home)
            for folder in ("AppData/Local", "AppData/Roaming", ".config"):
                (home / folder).mkdir(parents=True, exist_ok=True)
            env.update(HOME=str(home), USERPROFILE=str(home), XDG_CONFIG_HOME=str(home/".config"),
                       LOCALAPPDATA=str(home/"AppData/Local"), APPDATA=str(home/"AppData/Roaming"))

        isolated_home(tmp)

        def run(*args):
            print("+", *args, flush=True)
            subprocess.run([sys.executable, *args], check=True, cwd=ROOT, env=env)

        # Fail immediately if required fixture dependencies are absent: the
        # individual tests can still be run on a minimal developer install.
        run("-c", "import pandas, openpyxl, PIL.Image, docx, pptx, fastapi, multipart, bs4, requests, google.genai")
        # Fail before the expensive suite if a reviewed source pin is stale.
        run("-c", "from core.security_hub import verify_brain_integrity; "
            "import json, sys; r=verify_brain_integrity(); print(json.dumps(r)); "
            "sys.exit(0 if r.get('ok') else 1)")
        run("-m", "coverage", "erase")
        run("-m", "coverage", "run", "-m", "pytest", "tests/", "-q")
        run("-m", "coverage", "json", scoped, "-o", str(out / "main.json"))
        run("-m", "coverage", "json", broad, "-o", str(whole / "main.json"))
        validate_inventory(out / "main.json", scoped_paths)
        validate_inventory(whole / "main.json", all_paths)
        enforce_floors(out / "main.json", args.main_floor)
        enforce_floors(whole / "main.json", args.repo_main_floor)
        run("-m", "coverage", "run", "--append", "-m", "pytest", *LEGACY,
            *[x for item in LIVE for x in ("--deselect", item)], "-q")
        # Provider self-test modifies settings too; give it a separate home.
        provider_home = str(Path(tmp) / "provider")
        Path(provider_home).mkdir()
        isolated_home(provider_home)
        run("-m", "coverage", "run", "--append", "-m", "providers._tests")
        if args.native_windows:
            isolated_home(Path(tmp) / "native")
            env["QT_QPA_PLATFORM"] = "windows"
            run("-m", "coverage", "run", "--append", "tools/native_acceptance.py", "--out", str(out / "native"))
        run("-m", "coverage", "json", scoped, "-o", str(out / "combined.json"))
        run("-m", "coverage", "json", broad, "-o", str(whole / "combined.json"))
        validate_inventory(out / "combined.json", scoped_paths)
        validate_inventory(whole / "combined.json", all_paths)
        write_gap_report(out)
        complete = write_gap_report(whole)
        run("-m", "coverage", "xml", scoped, "-o", str(out / "coverage.xml"))
        run("-m", "coverage", "html", scoped, "-d", str(out / "html"))
        run("-m", "coverage", "xml", broad, "-o", str(whole / "coverage.xml"))
        run("-m", "coverage", "html", broad, "-d", str(whole / "html"))
        enforce_floors(out / "combined.json", args.combined_floor, args.combined_branch_floor)
        enforce_floors(whole / "combined.json", args.repo_combined_floor, args.repo_combined_branch_floor)
        if args.require_complete and not complete:
            raise SystemExit("100% acceptance failed: see repository-wide/coverage-gaps.json for every missing statement and branch.")


if __name__ == "__main__":
    main()

