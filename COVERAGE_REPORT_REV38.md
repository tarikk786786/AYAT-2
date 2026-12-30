# Rev38 — second-pass regression and strict coverage acceptance

Measured 2026-12-30 against merged Rev37, commit
`e971f9c0c51a05c063a1a198d223c5de181b62ad`. The same six production Python
packages and exclusions remain in scope. No runtime dependency or frontend
layout change is introduced.

| Local measurement | Rev37 | Rev38 |
|---|---:|---:|
| Main statements | 16,183 / 40,119 (40.34%) | 16,883 / 40,163 (42.04%) |
| Combined statements | 18,640 / 40,119 (46.46%) | 19,341 / 40,163 (48.16%) |
| Main test cases passed | 438 | 492 |
| Main subtests passed | 242 | 242 |
| Deterministic legacy tests passed | 54 | 54 |
| Provider harness checks passed | 99 | 99 |

The clean GitHub Rev37 PR workflow measured 40.31% main and 46.33%
combined; variation is expected from environment-dependent branches.
Rev38 added 54 actionable tests on top of Rev37. All main tests passed,
four optional tests skipped; four live/physical tests were deselected in
the legacy suite. Compile and critical Ruff lint checks passed.
The total target remains unmet: 20,822 production statements are missing.

## Root repairs

- Accessibility: if Windows cannot establish whether a textual field is
  protected, do not read it; do not query a macOS secure field value.
  Checkbox and selection state changes affect the full screen digest.
  The new synthetic UIA/AX/AT-SPI tests also exercise partial scans,
  inaccessible/slow windows, thin trees and OCR fallback.
- Code helper: subprocess exit status, not the word 'error' in innocent
  stdout, decides execution success. Timeouts and nonzero exit codes
  fail builds. A final untested fix is not saved after the last run.
  Failed saves and empty model output are not reported as success.
  Nested relative script paths work; temporary screenshots are deleted on
  provider failure. Screen analysis no longer overwrites an existing
  source file with a possibly incomplete code snippet; apply an explicit,
  reviewed edit instead.
- Game updater: update does not implicitly install games; AppID-only install
  and exact AppID update work. Reject malformed IDs, unknown platforms and
  invalid schedules. Windows scheduling no longer requests SYSTEM/highest
  privilege or deletes a prior schedule before replacing it. Installation
  is supported only via Steam (Epic is not incorrectly launched as a
  substitute). Delayed shutdown is Steam-only and requires human UI
  confirmation. It needs observed downloads to report successful completion,
  with no known active/pending downloads, and checks the emergency stop.
  No live game install, scheduled job or shutdown is performed by the tests.
- Coverage: normal regression floors rise to 40% main and 46% combined.
  Exact strict acceptance uses zero missing lines rather than a rounded
  percentage and retains the complete evidence before returning a failure.

## Run and inspect

In a disposable checkout:

```bash
python -m pip install -r requirements-test.txt
python tools/coverage_gate.py --report-dir qa-coverage
python tools/coverage_gate.py --report-dir qa-coverage --require-complete
```

The first command sequence passes the measured regression floors.
The second coverage invocation **correctly exits nonzero** after all suites,
JSON/XML/HTML and missing-line reports when the 100% criterion is not met.
The normal CI run must stay green during incremental improvements; it is
not the strict 100% acceptance result.

The branch statement+branch run from Rev37 measured 27.92% branch-only
coverage in the main suite; that is not a Rev38 branch measurement.
Neither statement nor branch coverage establishes real Windows driver,
microphone, camera, GPU, external API, or phone functionality. Main entry
point, plugins, JavaScript and packaging are outside this existing scoped
statement gate and require additional dedicated coverage. Do not remove
production sources to pass the target.
