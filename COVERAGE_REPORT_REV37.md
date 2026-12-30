# Rev37 coverage expansion and root-cause repair

## Reproducible measured evidence — 2026-12-30

Base: merged Rev36 `7af332250702dc1329596b70e5dd93b17803d45b`.
Measured both revisions with the same disposable Linux Python 3.12 test
environment and the same production statement scope: core, memory, gui,
providers, actions, dashboard. No coverage exclusions or runtime packages
were added. Test coverage is not equivalent to passing feature acceptance.

| Suite | Rev36 executed / total | Rev36 | Rev37 executed / total | Rev37 |
|---|---:|---:|---:|---:|
| Main pytest | 13,696 / 40,066 | 34.18% | 16,183 / 40,119 | 40.34% |
| Main + deterministic legacy + provider harness | 16,154 / 40,066 | 40.32% | 18,640 / 40,119 | 46.46% |

The expanded main suite passed **438 tests** (+171 versus the fresh Rev36
baseline), 242 subtests, 4 skips. Legacy suite passed 54 tests (4 live/hardware
tests deselected). The provider harness passed 99 checks, with optional
model/hardware checks internally skipped. Critical Ruff lint and compile
checks passed. A separate main-suite branch run measured 3,493 / 12,512
branches (27.92%); 9,019 branches remain uncovered. This is a separate
metric, not the statement coverage above. The Playwright Python package is
added to test-only requirements so clean CI can load the mocked browser
boundary; no browser binaries need to be downloaded.

The target is **100%**, not achieved: 21,479 statements remain uncovered
(53.54%). The coverage calculation does not include branch coverage, plugins,
main.py, dashboard JavaScript, external service acceptance or physical devices.

## Regression repairs

- Research: whole-word evidence checks, early finish without a plan, and
  global investigation budget enforcement.
- Audio: signed-int16 minimum sample measures correctly, invalid host API
  indices cannot select the wrong audio endpoint, partial device matching
  cannot pick a blank or unrelated short name, and rate changes invalidate
  cached probes.
- Desktop: organization and archiving do not move files into a linked
  destination or overwrite an existing destination; source links are skipped.
- Developer: absolute model-supplied paths and symlink targets are rejected;
  linked source files are named but not read into model context.
- Computer settings: actual volume/brightness read-back must be near the
  requested value to report verified success.
- Browser: search query encoding, alias-aware session close, refusal of
  unknown actions before launching, failed navigation cannot report the old
  page as newly opened, and screenshots stay within the home directory.
- Screen actuation: refuse an identified occluding process or self-targeted
  slider; release already-held modifiers when later input fails; refuse
  typing if the assistant has focus or explicit field clearing failed.
- Process closing: reuse the inspected process handle, distinguish
  disappearing target from successful delivery and uninspectable result from
  confirmed exit; never escalate to forced kill.
- Cloud link: invalid/oversized JSON response rejected, HTTP status maintained,
  linked files excluded from workspace listing, direct background workspace
  send/delete refused. Loopback TLS tests exercise certificate pinning and
  authentication; no external cloud/phone/account is contacted.

## Coverage by production package (combined)

| Package | Executed / total |
|---|---:|
| actions | 2,097 / 7,790 |
| core | 9,295 / 18,785 |
| dashboard | 520 / 1,080 |
| gui | 4,744 / 9,306 |
| memory | 526 / 783 |
| providers | 1,458 / 2,375 |

The CI floors rise from 33% to 38% main and from 39% to 44% combined.
The headroom is intentional for supported environment variation. Floors are
regression safeguards, not the 100% acceptance target. The CI artifact
now includes `coverage-gaps.json` (every missing line, sorted by count) and
`coverage-gaps.md` (per-file and per-package summary). The exact target is met
only when there are zero missing statements, even if a displayed percentage
rounds to 100.

Run in a disposable checkout:

```bash
python -m pip install -r requirements-test.txt
python tools/coverage_gate.py --report-dir qa-coverage
# Strict acceptance attempt: currently fails, intentionally.
python tools/coverage_gate.py --report-dir qa-coverage --main-floor 100 --combined-floor 100
```

## Remaining work

Largest statement gaps in this measured run: gui/window.py (1,392),
core/screenview.py (1,357), core/cloud.py (1,224), gui/overlays.py (986),
actions/dev_agent.py (786), actions/game_updater.py (732), dashboard/server.py
(560), core/screenact.py (548), gui/widgets.py (527), and
actions/computer_settings.py (467). These ten alone represent 8,579 missing
statements. Prioritize deterministic native UI/control state tests and
platform-boundary failure injection; expand branch coverage independently.
Verify Windows COM/device operations, actual microphone/speaker/voice
barge-in, camera, GPU/CPU usage, real provider credentials, phone pairing and
external service connections on the owner's hardware. No physical or
external integration test is represented as passed by these synthetic tests.
