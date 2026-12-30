# Rev39 — Root coverage and execution-boundary verification

Baseline: merged Rev38 `d81ec5a5a83783441df740194916ffdfc25714f9`.

## Reproducible offline evidence

Run from a disposable Git checkout:

```sh
python -m pip install -r requirements-test.txt
python tools/coverage_gate.py --report-dir qa-coverage
python tools/coverage_gate.py --report-dir qa-strict --require-complete
python tools/ayat_doctor.py --mode quick
python tools/ayat_doctor.py --mode security
```

- 611 main tests passed, 4 skipped, 242 subtests passed; 119 new main-suite tests.
- 54 deterministic legacy tests passed, 4 live checks deselected.
- 99 provider harness checks passed, 0 failed (optional model tests are handled by the harness).
- Critical Ruff and compilation checks passed. System Doctor quick and security passed; protected brain hashes intact.
- Main-suite coverage: 44.10% of the original six-package scope, 41.43% of all tracked application Python.
- Combined statement coverage: **50.05%** original scope (20,184/40,327; 20,143 unexecuted) and **47.23%** repository-wide (20,651/43,724; 23,073 unexecuted).
- The broader inventory includes all 193 tracked non-test Python files, including 174 in the original scope; 23 pre-existing coverage-excluded lines are reported explicitly. The first local strict 100% gate correctly returned nonzero after writing both inventories; the final deterministic run still reports the target unmet.

| Focused component | Rev39 combined statement coverage | Missing |
|---|---:|---:|
| core/cloud.py | 50.75% | 921 |
| actions/dev_agent.py | 36.59% | 648 |
| gui/widgets.py | 81.99% | 234 |

First-draft branch diagnostics measured 4,848/13,666 (35.47%) repository-wide branches and 4,711/12,632 (37.29%) scoped branches. These are diagnostic measurements before the shutdown fix, not final CI or a claim of complete branch coverage.

The first push CI uncovered a native shutdown crash after the provider settings assertions had passed; the first PR CI passed. The follow-up keeps the settings round-trip isolated from background network/model preparation, drains deferred Qt rebuild events and destroys both overlays before releasing Qt or the temporary config. The complete provider harness exited successfully five consecutive times (99 checks each), and the complete local gate was rerun. This removes incidental live-discovery coverage; it does not suppress assertions, skip the test, or lower any coverage threshold. Native faults now enable faulthandler diagnostics.

These are local Linux values; CI can differ slightly due to scheduling and platform behavior. Repository-wide statement coverage is not branch, JavaScript, hardware, live provider, or full user acceptance.

## Behavior fixes

- Cloud model output cannot dispatch unoffered tools, tools disabled by the caller, or calls after its round limit. Both tool and HTTP boundaries recheck emergency stop, and queued commands are not delivered during stop.
- Real localhost TLS verifies secret rotation, revocation, invalid secret state, rate limiting, bad request handling, route error redaction, poll and output. File tools normalize action strings, validate explicit destinations, wrap external results, and do not claim completion from empty results.
- Document writes detach caller-owned objects and clear temporary files on failure. Command listeners are registered before notification, retained for active deliveries, and cleared when queued commands expire. Concurrent delivery and restart persistence are exercised.
- New-project creation rejects unsafe/duplicate paths, absent entry points, protected files and existing project directories. Process return codes and timeouts are no longer reported as success. Generated code and named dependencies require an on-screen owner confirmation; changed content requires reapproval. The existing configured Python interpreter is still used for approved dependencies, not an isolated per-project environment. No unapproved traceback-driven package installation.
- Real native Qt widget tests exercise both appearance modes, click/disable, live queued log behavior, bounded graph samples, file/folder drag-and-drop, camera preview dismissal and stale-image rejection. The only deliberate protected frontend source update is `gui/widgets.py` (canonical CRLF SHA-256 `4e7f80cb31377448fe616ffc45b2ef92839038edd9a7b582308d6ed1c8b2dff4`); the original Rev32 manifest and other protected files remain unchanged.
- Cloud deployment preflight now checks source inventory before package/service mutations or upload. The existing manifest **still references two absent files**, `plugins/telegram_remote.py` and `plugins/_telegram_ops.py`: the full Telegram cloud deployment remains blocked, and has not been reconstructed or purportedly tested here.

## Remaining

100% is not reached. Major gaps remain in `main.py`, the native main window and overlays, cloud runtime, screen perception, development agent, dashboard, provider code, root/setup and tooling. Physical Windows audio/camera/display, actual EXE launch, actual accounts and external service provisioning need separate owner-host verification. No new mandatory runtime dependency or paid service was added.
