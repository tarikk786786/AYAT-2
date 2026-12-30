# Rev40 — Real runtime, native overlays and strict branch coverage

Baseline: merged Rev39 `58e77a311494c3fc4a28a7d039ed4a5cb1fb1294`.

## Initial verified local evidence (Linux, fixture-only)

Run in a disposable checkout with the existing test-only dependencies:

```sh
python -m pip install -r requirements-test.txt
python tools/coverage_gate.py --report-dir qa-coverage
python tools/coverage_gate.py --report-dir qa-strict --require-complete
python tools/ayat_doctor.py --mode quick
python tools/ayat_doctor.py --mode security
```

- **91 new main-suite tests:** 68 runtime cases, 16 native overlay cases and 7 coverage-policy cases.
- **702 main tests passed**, 4 skipped, 242 subtests passed; 54 deterministic legacy tests passed, 4 live checks deselected; provider harness 99 checks passed, 0 failed.
- Critical Ruff and compilation checks passed. System Doctor quick and security passed. All six recorded brain hashes are valid; only the reviewed `main.py` digest changed, after verifying all six before editing.
- Real offscreen Qt controls were exercised. No protected GUI source, assets, or mandatory runtime dependencies changed.
- Exact local repository-wide statement coverage: **22,476/43,809 (51.30%)**, 21,333 unexecuted; decision branches: **5,230/13,698 (38.18%)**, 8,468 unexecuted. All 193 tracked non-test Python files included, **zero excluded executable lines**. Previous Rev39 local values were 47.23% statements and 35.35% branches, with 23 previously excluded lines and a smaller denominator.
- Original six-package scoped statement coverage: **21,107/40,343 (52.32%)**; decision branches: **4,830/12,640 (38.21%)**. Main-suite statement coverage: 46.54% scoped and 45.94% repository-wide.
- The strict run returned nonzero **after** writing exact line and branch gap inventories, HTML and XML. All ordinary increased coverage floors passed against that evidence. CI can differ slightly from local coverage.

| Focus | Prior local line coverage | Rev40 local line coverage |
|---|---:|---:|
| main.py | 6.04% | 52.42% |
| gui/overlays.py | 14.74% | 77.02% |
| Repository-wide | 47.23% | 51.30% |

## Headless CI audio follow-up

Both first Windows jobs passed. Both first Linux coverage jobs uncovered a genuine startup failure: `sounddevice` can raise a host API `PortAudioError` at module import even when the library is installed; `main.py` previously only caught `ImportError` and `OSError`. Added three isolated import-failure tests (missing module, missing library, host initialization error); reproduced the host-error failure before changing production and verified all 94 Rev40 targeted tests after fixing it. The runtime now logs the unavailable optional audio backend, retains text/phone behavior, and the existing microphone unavailable path reports the limitation. No hardware or live provider test was replaced or skipped. The reviewed `main.py` digest was updated again; other five protected digests are untouched. The full final gates are rerun on this correction; the numbers above describe the initial local evidence.

## Root defects reproduced and fixed

- Invalid non-finite PCM RMS (e.g. `None`) previously rendered full-scale HUD loudness. Return silence for non-finite values.
- A failed screen capture left the vision gate permanently busy; capture errors, empty frames, permission failure, capture cancellation, preview failure, cancelled/disconnected or failed send now clear pending state and release the gate. Camera preview cleanup is attempted, with errors logged, not silently treated as hardware proof.
- Recheck screen/camera permission after capture and immediately before queued frame transmission; on revocation or unreadable permissions discard the frame and release the gate. Explicit close cancels queued camera frames. This is a tested dispatch boundary, not a guarantee of cancelling data already sent or an actual physical camera test.
- Actual runtime module loaded without entering `main()`; fixture tests isolate process-global startup TLS injection, console/environment/Popen changes, legacy migration, actual devices, provider network calls, and background service attachment. Real runtime methods execute with synthetic messages, SDK configs, queues, event loops and worker registries, including barge-in, transcript dedup, model capability selection, connection context, live session reconnect, and tool dispatch.
- Native setup, palette/voice customization, confirmation buttons, clipboard truncation, plugin states, plugin settings workers, and audio device selection/result signals exercised with no hardware or owner-account access.

## Coverage policy

- Enable branch mode by default. Remove reporting-side exclusion and partial-branch pragma patterns, so previously ignored executable paths appear in the inventory. Structural non-executable paths are determined by coverage.py.
- Existing statement gates are strengthened: main-suite scoped/repository floors 45%/45%, combined scoped/repository 51%/50%. New combined decision-branch floors are 37% for each inventory. Floors are exact separate ratios, not the mixed statement/branch score. Missing branch evidence is a failure.
- `--require-complete` only passes when every tracked production Python file is included and there are zero missing executable statements, zero missing measured decision branches and zero excluded lines. The manual GitHub workflow option `require_complete` runs this strict gate and retains evidence even when the target fails. Ordinary CI remains an incremental regression gate, not 100% acceptance.

## Unfinished

100% is **not reached**. The largest remaining gaps are `gui/window.py`, `core/screenview.py`, `core/cloud.py`, `main.py`, `actions/dev_agent.py`, `dashboard/server.py` and `core/screenact.py`. Further dedicated behavioral tests and platform-specific fixtures are needed. The four skipped Rev30 tests need portable source/Node fixtures and actual staged Whisper/router binaries and diagnostic WAV; do not fabricate those artifacts. External authenticated accounts, physical microphone/camera/TV, actual Windows executable and deployment, the missing Telegram plugin files, JavaScript, and live services are outside this statement/branch measurement. No paid APIs or new production packages were added.
