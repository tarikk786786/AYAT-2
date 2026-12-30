"""Reproducible, credential-free statement coverage of the AYAT production tree.

Run only in a disposable checkout: legacy tests deliberately mutate local test
state. Use --report-dir to retain both main-suite and combined evidence.
"""
from __future__ import annotations

import argparse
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report-dir", default="qa-coverage")
    parser.add_argument("--main-floor", type=float, default=33)
    parser.add_argument("--combined-floor", type=float, default=39)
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
        run("-m", "coverage", "xml", "-o", str(out / "coverage.xml"))
        run("-m", "coverage", "html", "-d", str(out / "html"))
        run("-m", "coverage", "report", "--fail-under", str(args.combined_floor))


if __name__ == "__main__":
    main()
