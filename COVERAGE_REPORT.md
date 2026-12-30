# Rev36 automated coverage and regression repair

## Measured evidence (2026-12-30)

Production statement scope is unchanged from Rev35: `core/`, `memory/`, `gui/`,
`providers/`, `actions/`, `dashboard/`. Test modules are omitted; no
production modules were removed from the scope. This is **statement coverage**,
not branch coverage, feature acceptance, or a claim that the whole app works.
It does not include entrypoints outside those six packages, JavaScript, external
services, or physical device behaviour.

| Measurement | Rev35 hit/total | Rev36 hit/total | Rev35 % | Rev36 % |
|---|---:|---:|---:|---:|
| Main pytest suite, same scope | 9,978/39,877 | 13,663/40,066 | 25.02 | 34.10 |
| Main + deterministic legacy and provider suites | 12,669/39,877 | 16,111/40,066 | 31.77 | 40.21 |

| Production area | Rev35 main | Rev36 main | Rev36 combined |
|---|---:|---:|---:|
| actions | 1.65% | 12.93% | 12.93% |
| core | 23.74% | 36.38% | 41.90% |
| dashboard | 0.00% | 39.72% | 48.15% |
| gui | 46.06% | 46.06% | 50.98% |
| memory | 47.13% | 47.13% | 67.18% |
| providers | 31.66% | 31.66% | 61.39% |

Local Linux Python 3.12 verification: 265 main tests passed, 242 subtests passed,
5 skipped (optional runtime/hardware and missing BeautifulSoup in the local
test environment); 54 deterministic legacy tests passed, 4 deselected (live
GitHub/weather/provider and physical mic/speaker); 99 provider harness checks
passed, with optional Piper/model checks reported skipped internally. The
Rev36 addition contains 105 passing tests and one optional HTML parser test
that needs the test-only dependency. The CI dependency set includes it.
The legacy/provider suites existed before Rev36, so their added coverage is
reported independently from the new tests.

## Repairs verified by regressions

- Files: destination containment, conflict prevention, safe symlink handling,
  recoverable delete/undo, archive member validation, staged archive extraction
  with expansion bounds, CSV/TSV parsing, literal filtering, real Excel output,
  XML validation without DTD expansion, output collisions, failed code/FFmpeg reporting, stable transcript output.
- Tasks: identifier validation, checkpoint and report recovery, atomic
  copy-on-write store, scheduled/cancelled/quota recovery, duplicate tool calls,
  input isolation, emergency-stop gate, restricted background tools.
- Cloud: pairing fingerprint and port validation, rollback on failed state writes,
  per-chat reminder isolation, durable queues, events and conversation history.
- Dashboard: bounded streaming JSON on command/login/call routes, malformed
  input handling, one-time keys, throttling, expiry/revocation, upload and
  download conflict and symlink checks, scoped device status boundaries.
- Desktop perception: selected state exported, secret field values excluded from
  labels, matching, serialization and digests, disabled/protected/offscreen
  controls refused, app catalog matching without launching real apps.
- Research: rejects non-global DNS addresses and URL credentials, invalid ports,
  redirect without a destination, excessive downloads, and local-address
  redirects; synthetic fixtures do not access the internet.
- Developer checks: fixture project detection, ignored/secret files, config
  deletion detection, syntax and test failure regression checks.

## Repeatable QA

In a disposable checkout, run:

```bash
python -m pip install -r requirements-test.txt
python tools/coverage_gate.py --report-dir qa-coverage
```

The workflow runs its separate Linux coverage job alongside Windows native
acceptance. The test suite includes real temporary files and in-process HTTP,
mocked model/network/OS boundaries, and failure injection. The gate requires
at least **33% main** and **39% combined** coverage; practical headroom accounts
for platform/optional-package variation. JSON, XML and HTML evidence are stored
as CI artifacts, not added to runtime dependencies or the application bundle.
Future coverage gates should ratchet upwards whenever well-tested code raises
the measured floor; do not lower a gate or omit production files to turn CI green.

## Remaining acceptance work

59.79% of statements remain uncovered by the combined suite. Priority order:
1. Desktop/browser/action adapters and their approval and rollback boundaries.
2. Full screen scan/actuation backends, device access, resource limits and
   native Windows fault injection.
3. Developer/research task execution, model/provider failure modes,
   memory isolation, routines and cloud error paths.
4. GUI interaction, responsiveness, animation and accessible controls.
5. Expand branch and integration coverage; add separate checks for main
   entrypoint, plugins and dashboard JavaScript.
6. Real Windows microphone/speaker voice loop, GPU/CPU benchmarks, phone
   pairing, provider credentials and authorized external-service end-to-end
   tests on the owner's machine.

Coverage is not production certification. The web pre-resolution check is
not a complete network sandbox (e.g. DNS rebinding); the dashboard's default
HTTP mode does not encrypt traffic. Physical and external tests are not
claimed as completed.
