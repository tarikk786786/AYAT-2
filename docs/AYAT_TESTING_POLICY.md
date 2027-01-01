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

## Evidence scope and browser acceptance

- Run full/coverage/native/browser test harnesses only in a disposable, credential-free developer source fixture (Git archive or isolated CI checkout, not an owner installation). Developer-only test tools do not become runtime dependencies.
- The doctor distinguishes an actual read-only SQLite integrity/soak pass from missing or corrupt data; calling it does not enroll an MCP server or contact external services. Integration, audio-device enumeration/TTS dependency detection, static EXE inspection and doctor-only process measurements are partial or blocked (nonzero CLI exit), not live acceptance. Use the candidate and physical checks for those capabilities.
- Hosted Windows CI requires real Chromium pairing against an isolated loopback ASGI server; it exercises typed key length, replay rejection and QR device-token reconnect. The deterministic Node simulated-DOM regression is additional evidence, not a substitute for a browser or phone. Never change browser secure-origin settings; LAN access requires trusted HTTPS.
- Do not mark the entire system ready based on source hashes, a browser/Qt render, a passing fixture suite, or local diagnostic process memory. Report skips and the exact scope of each test.

- Require per-section JUnit evidence on every full deterministic and hosted Windows run: `tools/section_acceptance.py --junit <pytest.xml> --out <section-acceptance.json>`. All 18 Hub sections must have passing navigation and relevant backend/boundary fixture evidence; missing selectors, completely skipped groups or failures block the gate. Partial specialized groups remain visible and live/physical acceptance is never inferred. See `AYAT_SECTION_TEST_MATRIX.md`.
