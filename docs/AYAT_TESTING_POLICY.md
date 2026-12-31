# AYAT Testing Policy

- Unified CLI gate: `python tools/ayat_doctor.py --mode <quick|full|integration|security|perf|voice|windows|stability>`
- Required checks before release/commit:
  1. `pytest tests/ -q` (`test_prod_readiness_regressions.py`, `test_qa_failure_injection.py`, `test_e2e_scenarios.py`)
  2. `python tools/test_ayat_upgrade.py`
  3. `python tools/test_priority_requirements.py`
  4. `ruff check core providers memory gui main.py --select F821,PLW0127,B006,E711,E712`
  5. `build_windows_exe.py` + `AYAT.exe` smoke test when packaging
- Never mark mocked or HTTP-200-only checks as live verified.
- Keep dev/test packages in `evaluation/.venv`, separate from production `dist/AYAT/AYAT.exe`.

## Rev41 Windows-first coverage policy
- GitHub Actions measures the complete tracked Python inventory on Windows x64 (Python 3.12), not a Linux surrogate. The combined report includes the actual Windows Qt acceptance journey, legacy deterministic tests and provider self-tests, in addition to the main pytest suite.
- Local offline development may run on other hosts, but coverage results must be labeled with their OS. Neither unsupported-platform implementation nor entry points are silently omitted from the repository-wide metric.
- Run `python tools/coverage_gate.py --native-windows --require-complete --report-dir qa-coverage` on a clean Windows checkout for the exact 100% acceptance target. No missing executable statement, missing branch arc, excluded executable line, or missing branch evidence is permitted. Normal incremental CI preserves minimum floors and reports each gap, but its green result is not a 100% certification.
- Use the hosted Windows artifact for screenshots and synthetic device/Win32 evidence. Actual installed EXE, microphones, speakers, cameras, multi-monitor hardware and authenticated adapters still require real owner-PC verification. No mandatory runtime package or model downloads for this testing work.
