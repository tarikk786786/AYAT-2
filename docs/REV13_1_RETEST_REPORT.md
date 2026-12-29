# AYAT Rev13.1 — Independent clean-package retest and repairs

**Date:** 28 December 2026 IST. **Owner:** Tarik Islam. **Scope:** disconnected virtual integration only, not production certification.

## Input and environment
- Recovered the exact saved Rev13 ZIP (192,752 bytes); ZIP CRC/integrity verification passed.
- SHA-256: `ce2b9762682572658d986ad510add9a1cfcbf2bd38c6e17e64880a986c899b33`.
- Extracted into a fresh directory. Tested Node.js v24.24.0, Linux, built-in SQLite, actual numeric loopback HTTP; no real account, provider, AI model, device, or production repository changed.
- Previous 49-test baseline rerun from the clean ZIP five times: 245 passing executions, zero failures.
- Expanded the original suite with 16 cases. The independent 10-case backend edge test initially passed 1/10 and failed 9/10. Three new mock-DOM UI scenarios initially failed, while the existing UI case passed. All 12 initially failing scenarios were repaired and retested. Three additional cases and the originally passing long-ID case were retained.
- Final expanded suite: **65 distinct test cases × 10 consecutive passing full runs = 650 test executions, 0 failures**. Counts are not 650 unique tests. Original 107 production acceptance cases remain uncertified.

## Reproduced failures and repairs
| Case | Failure observed in Rev13 / interim code | Rev13.1 behavior |
|---|---|---|
| R01 | Global automation pause stored but scheduler still ran | Pause fences due schedules, manual runs, new schedule creation and linked dispatch; readback visible |
| R02 | Invalid effect ID accepted; missing targets not validated consistently | Command and target IDs validated before SQLite writes |
| R03 | Long linked effect ID | Existing rejection regression retained and explicit external-task ID validation added |
| R04 | Disabled workflow could still dispatch approved fixture effect | Disable cancels pending linked proposal/approval, with task state updated |
| R05 | Acknowledgment loss after fake provider commit could not reconcile in same process | Reconcile checks independent receipt without restart or duplicate dispatch |
| R06 | Pre-provider ambiguous dispatch could not transition without restart | Remains UNKNOWN, no blind retry |
| R07 | Private virtual browser mode lost on reopen | Privacy fence persists, lease epoch rotates; owner explicitly releases it |
| R08 | Duplicate event ID with altered payload accepted | Full replay comparison, unique event IDs and fixture-envelope checks |
| R09 | Wrong Host port, non-origin target and lookalike JSON media type insufficiently fenced | Exact numeric loopback host, origin-form target, exact JSON media type enforced |
| R10 | Split multibyte UTF-8 corrupted Hindi text | Buffered, strict UTF-8 decoding before JSON parse |
| R11 | Unsaved note/artifact text lost during background refresh | Drafts preserved across background updates and cleared on role/disconnect |
| R12 | No usable global pause control on frontend | Owner-only pause/resume and disabled manual run/schedule buttons |
| R13 | Approval lacked visible target/body/hash and no same-session reconciliation control | Exact fixture details, receipt state and reconciliation available to owner; viewer excluded |
| R14 | Additional cancel/re-enable and pause regression | Old cancelled approval cannot revive; paused dispatch denied |
| R15 | Additional malformed UTF-8, oversized fixed/chunked body and viewer-write regression | Requests denied, no journal mutations |
| R16 | Additional real SIGKILL process termination recovery | After fake provider commit, process killed; isolated lock removed only after confirmed exit; reopened privacy fence and recovered exactly one journal receipt, no duplicate dispatch |

R03, R14–R16 passed the added checks; these are not counted as the twelve newly reproduced failing scenarios. R01 initially still lacked overview readback after the first patch, then passed after the second patch. The actual SIGKILL test is a deliberate Linux process termination after fixture commit, not power-loss, remote provider, or Windows validation.

## Verification evidence
| Stage | Passed | Failed |
|---|---:|---:|
| Clean baseline, five full runs | 245/245 | 0 |
| First expanded backend edge run | 1/10 | 9 |
| First edge repair run | 9/10 | 1 |
| Second edge repair run | 10/10 | 0 |
| New UI run, including prior UI case | 1/4 | 3 |
| UI after repair | 4/4 | 0 |
| Integrated suite after UI repair | 62/62 | 0 |
| Extra backend/launcher scenarios | 14/14 | 0 |
| Final expanded suite, 10 cycles | 650/650 | 0 |
| Acceptance ledger mutation recheck | 10/10 rejected | 0 missed |

All failure and final cycle logs are included with source in `docs/recheck/` and `docs/repeat/`.

## Synthetic performance check
Single process, 1,000 synthetic persisted fixture note records, no AI inference, real provider or actual browser rendering. One observed run, not a hardware-independent performance guarantee.
| Metric | Observed |
|---|---:|
| 1,000 journal writes | 162.66 ms |
| Write p95 | 0.34 ms |
| HTTP overview snapshot, 20 requests, median | 25.43 ms |
| HTTP overview snapshot, p95 | 52.02 ms |
| Full snapshot response | 473,018 bytes |
| Replay 1,000 events in 10 pages | 127.67 ms |
| Peak Node process RSS, benchmark process | 132.85 MiB |
| Journal + WAL while running | 4,775,560 bytes |
| Viewer-visible private note records | 0 |

The snapshot grows with history and polling still fetches full snapshots, so these measurements are not a production memory/latency target. Larger data, long-duration tests, OS process tree memory, WebView/browser layout, performance and accessibility remain necessary.

## Run the retest
From the extracted project directory with Node 24.24.0:
```powershell
node scripts/verify.mjs 10
node scripts/benchmark-fixture.mjs
python catalog/build_ledger.py
npm start
```
The verification loop automatically discovers all current `tests/*.test.mjs` and runs the preserved original suites, stops at the first failure, and does not auto-edit code. Use only the ephemeral virtual token printed by the launcher, not real credentials.

## Boundaries and release gate
- No actual Chromium binary available (`/usr/lib/chromium/chromium` missing); UI behavior tested with mock DOM using real HTTP, **no visual/browser render claimed**.
- 14 automation recipes are fixture workflows, disabled by default. Real system-wide routing, login, MCP, real AI, voice, vision, real browser, Windows desktop/phone/TV, actual OpenClaw effective policy and stable Gateway, production packaging and all 107 production acceptances still pending.
- The revised archive is an isolated new copy. Rev13 and the user's actual GitHub project were not modified.
- The hardened candidate virtual API is not a production security broker; no real secrets, file system authorization, secure erasure, remote side effects, native recovery or production release certified.
- Decision: preserve the virtual-only fence; do not promote any actual production capability until the corresponding gate receives physical evidence. Test/fix/retest must remain bounded, with review between changes, rather than an unbounded self-modifying loop.
