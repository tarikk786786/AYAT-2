# AYAT release acceptance gates

Scope: Windows-first AYAT-2, zero mandatory paid services, existing frontend, no mandatory offline LLM. This is a release checklist, not a declaration of production readiness.

## Verified in isolated tests
- [x] 48 targeted tests passed on Python 3.12 (Linux): 25 isolated regression tests, 16 cost-policy and voice-maintenance regression tests and 7 real FastAPI in-process route tests with simulated controller/devices.
- [x] Patched files compile in Python 3.12.
- [x] Direct upstream merges fail closed; discovery no longer activates unpriced model candidates.
- [x] Default setup does not download Playwright browser binaries; opt in with `python setup.py --with-browsers`.
- [x] Piper repairs incomplete model/config pairs and retries failed catalogs. This is not checksum verification or audio quality validation.

- [x] Dashboard one-time login, unauthorized access, command payload limits, bounded queue, emergency stop/resume, websocket stop and stopped phone-mic rejection tested in-process.

- [x] MultiBrain and OpenAI-compatible generation admit only documented OpenRouter free IDs on the exact official HTTPS endpoint; send zero-price limits and no paid fallback. OmniRoute generation remains blocked pending verified upstream billing controls. Core Gemini Live/REST now require an explicit owner-attested free project; MultiBrain Sarvam and core ElevenLabs speech are blocked until billing is verified. Other independent connectors remain outside these guards.

- [x] Kokoro runtime no longer silently upgrades packages or clears offline settings; core Hindi Kokoro choices are limited to female presets.

- [x] Core Edge/Kokoro utterance cancellation, queue-failure recovery, playback serialization and stale-audio checks: 11 new deterministic regressions and seven existing voice/cost tests passed together on Python 3.12 Linux. A native inference that does not return may outlive the consumer but cannot overlap a new inference on the same engine. Physical barge-in and the separate streaming provider path remain unverified.

## Gemini Live: owner-attested free project
A key by itself does not establish the account's billing tier. Only after confirming in Google AI Studio/Cloud Billing that the exact key's project has no billing account, paid tier or prepaid credits, launch from PowerShell with a key fingerprint (the key is typed privately, not printed):

```powershell
$env:AYAT_GEMINI_FREE_KEY_SHA256 = py -3.12 -c "import getpass,hashlib; print(hashlib.sha256(getpass.getpass('Verify exact Gemini API key: ').strip().encode()).hexdigest())"
py -3.12 main.py
```

This is an owner assertion, not live billing verification. Never set it for a billable project; clear it if the project billing changes. Key changes invalidate the assertion. Without it, Gemini generation is blocked and the text fallback can use the permitted OpenRouter route. A configured speech pipeline is still needed for voice if Gemini is blocked.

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
py -3.12 -m unittest discover -s tests -p test_gemini_voice_safety.py -v
py -3.12 -m unittest discover -s tests -p test_tts_cancellation_regressions.py -v
```

These tests do not start AYAT or verify Windows packaging. The full test suite and Windows executable remain pending. Canonical development branch is main; do not publish a production release until the relevant acceptance gates have evidence.

## Historical recovery evidence (2027-01-01)
- [x] 82 recovered regression tests for screen privacy, memory and profile protection, authenticated and portable recovery, registry contract and ordinary/credential restore conflict handling.
- [x] 68 existing/current regression tests passed after recovery, 150 total in this targeted Linux run.
- [ ] Complete historical reconciliation (Windows platform, streaming voice, durable tasks and integrity inventory, remote sessions/transport, call media and routing policy), full CI and System Doctor with dependencies, Windows and real-device gates. See `docs/AYAT_HISTORICAL_RECOVERY_AUDIT.md`.
- [x] Rev51 durable task effect/checkpoint, Rev52 strict source manifest and candidate checks, Rev44/61 streaming speech bounds and main dispatch: 49 additional focused fixture cases passed. All 12 protected source digests match; System Doctor's security lint remains blocked by missing Ruff.
- [x] Rev59 room/token scope and revoke APIs plus Windows foundation: 19 additional offline fixture cases passed. Existing dashboard and candidate-inspection tests passed again. Real Windows/device/LiveKit server checks remain open.
- [ ] Hosted CI follow-up: run 53088541967 failed (884 passed, 9 failed, 4 skipped, 300 subtests); repaired stale free-policy fixtures and actual Windows cp1252 memory log crash. Local focused checks pass, new hosted run must be green before release.
- [ ] Batch 3 hosted Windows run 53088793497: 991 passed, 14 failed, 4 skipped, 307 subtests. The five additional diagnostics fixtures have now been reconciled; require a new green exact-commit run.
- [x] [Hosted CI 53092297887](https://github.com/tarikk786786/AYAT-2/actions/runs/53092297887) passed on preceding main head `8c129575`.
- [x] Rev55–57/60 historical remote security recovery: 82 focused fixture tests and seven legacy call tests passed locally, including loopback TCP and ASGI PCM streaming; all 12 source pins verified. No paid generation enabled.
- [ ] New exact-commit hosted CI and installed Windows candidate verification. Historical recovery is not a replacement for actual deployment, physical device checks, full coverage, strict FOSS license clearance, or production integration acceptance.

## Windows personal-use candidate pipeline
For an opt-in hosted build, submit an explicitly authorized main commit with `[ayat-candidate]` in its message or open **Actions → AYAT CI → Run workflow**, select `main`, enable `build_candidate`, and leave `require_complete` disabled for an evaluation candidate. The job waits for both verification gates, builds from committed public runtime assets, compares protected hashes, smoke-tests a separate copy, and uploads the clean candidate ZIP and hash/acceptance/dependency evidence only if successful. The job uses the existing standard hosted Windows runner on the public repository; no paid runner or service is added. A strict release still requires complete license and dependency review, 100% coverage target, actual device acceptance and owner-host performance verification.

On Windows, existing runtime dependencies and PyInstaller must already be installed in the build environment. From a clean committed checkout run `py -3.12 tools/candidate_acceptance.py --build --smoke`. No existing installed candidate is overwritten. The original noncommercial license remains applicable; no unrestricted redistribution or commercial release is approved.
