# AYAT release acceptance gates

Scope: Windows-first AYAT-2, zero mandatory paid services, existing frontend, no mandatory offline LLM. This is a release checklist, not a declaration of production readiness.

## Verified in isolated tests
- [x] 40 targeted tests passed on Python 3.12 (Linux): 25 isolated regression tests, 8 cost-policy regression tests and 7 real FastAPI in-process route tests with simulated controller/devices.
- [x] Patched files compile in Python 3.12.
- [x] Direct upstream merges fail closed; discovery no longer activates unpriced model candidates.
- [x] Default setup does not download Playwright browser binaries; opt in with `python setup.py --with-browsers`.
- [x] Piper repairs incomplete model/config pairs and retries failed catalogs. This is not checksum verification or audio quality validation.

- [x] Dashboard one-time login, unauthorized access, command payload limits, bounded queue, emergency stop/resume, websocket stop and stopped phone-mic rejection tested in-process.

- [x] MultiBrain and OpenAI-compatible generation admit only documented OpenRouter free IDs on the exact official HTTPS endpoint; send zero-price limits and no paid fallback. OmniRoute generation remains blocked pending verified upstream billing controls. Existing Gemini Live/REST, Sarvam and other independent connectors are outside this guard.

## Blocking release gates
- [ ] Provenance and license review: root LICENSE is CC BY-NC 4.0 (FatihMakes). Do not represent it as unrestricted open source or relicense without rights. Resolve before a strictly FOSS distribution.
- [ ] Complete dependency and model license audit; reproducible Windows dependency lock and offline-compatible release assets.
- [ ] Enforce zero-cost policy at every inference/tool dispatch including fallback; verify pricing on the user's account. Discovery results are not billing evidence.
- [ ] One authoritative controller; cancellation, job overlap, persistence, emergency stop and resource guards across all adapters.
- [ ] Hindi/Urdu/Hinglish/English approved female voice, pronunciation and real mic/speaker interruption; verify physical devices and recovery.
- [ ] Full automated repository suite, frontend navigation and capability/approval states with genuine backend integration; measure coverage (no percentage inferred from targeted tests).
- [ ] MCP/API authentication, reconnect, timeouts, duplicate prevention, least-privilege execution and encrypted credentials.
- [ ] Persistent memory, restore/backup integrity, approved adoption pipeline, signed release and tested rollback.
- [ ] Local awareness, authorized messaging/email, remote device pairing and calling, with offline/unsupported states accurately shown.
- [ ] Windows 10/11 clean install and launch, hardware resource benchmark on target i5/8GB, installer/EXE and shortcut/startup tests.
- [ ] Verify actual binary hash, release version, dependency inventory, failure reports and rollback on Windows before marking ready.

## Re-run targeted tests without installing packages
From the repository root:
```powershell
py -3.12 -m unittest discover -s tests -p test_ayat_diagnostics_scheduler_regressions.py -v
py -3.12 -m unittest discover -s tests -p test_discovery_piper_regressions.py -v
py -3.12 -m unittest discover -s tests -p test_release_safety_regressions.py -v
# With existing FastAPI/httpx/uvicorn/cryptography dependencies installed:
py -3.12 -m unittest discover -s tests -p test_dashboard_ingress_regressions.py -v
py -3.12 -m unittest discover -s tests -p test_model_cost_policy.py -v
```

These tests do not start AYAT or verify Windows packaging. The full test suite and Windows executable remain pending. Canonical development branch is main; do not publish a production release until the relevant acceptance gates have evidence.
