# AYAT historical and present repository audit — 2027-01-01

Canonical source: `tarikk786786/AYAT-2/main`. Audited head: `ce9a5f07a73ae490a96b8c514c858b474dc68cea`. Historical cumulative candidate: `ad8dda2c98cc57210398c5219e9a5f6c9e24518e` (branch label Rev58; includes Rev59–61 tests and patches). Existing branches were inspected read-only. No alternative repository, branch, worktree or force-push is used for recovery.

## Evidence and scope

- Complete main commit-list response: 38 reachable commits, from the clean Rev34 snapshot to speech cancellation.
- Main tree: 393 blobs, no truncation. Historical tip trees: 27 non-main branches, no tree-fetch errors. Tags endpoint was unavailable.
- Rev58 candidate: 28 paths absent from main, 61 shared paths with different blobs, and nine main-only files. Against the Rev40 common historical snapshot, 82 candidate changes had no divergent main edit and seven needed explicit reconciliation.
- Inventory comparison is comprehensive for returned trees, not line-by-line review of every historical source file. Exact main source text and 90 candidate/base files were staged with Git blob verification. Seven binary assets were not materialized (icons and optional vision model weights).
- The older Rev31 and prototype trees are distinct architectures, not safe wholesale replacements. Keep native PyQt frontend and one controller. The CC BY-NC root license remains a strict-FOSS distribution blocker; no license change asserted.

## Branch-tip comparison against audited main

| Existing historical ref | Paths absent in main | Shared differing paths | Main-only paths |
|---|---:|---:|---:|
| `ayat-1/rev31-unified` | 191 | 3 | 390 |
| `codex/rev35-root-repair` | 0 | 34 | 32 |
| `codex/rev37-coverage-expansion` | 0 | 27 | 23 |
| `codex/rev38-coverage-root-recheck` | 0 | 23 | 19 |
| `codex/rev39-root-coverage-and-boundaries` | 0 | 18 | 13 |
| `codex/rev40-runtime-and-branch-coverage` | 0 | 14 | 9 |
| `codex/rev41-windows-first-coverage` | 4 | 26 | 9 |
| `codex/rev42-screen-privacy` | 5 | 27 | 9 |
| `codex/rev43-memory-safety` | 6 | 29 | 9 |
| `codex/rev44-voice-reliability` | 7 | 32 | 9 |
| `codex/rev45-free-routing` | 8 | 39 | 9 |
| `codex/rev46-encrypted-memory` | 9 | 42 | 9 |
| `codex/rev47-encrypted-backups` | 11 | 43 | 9 |
| `codex/rev48-portable-recovery` | 13 | 44 | 9 |
| `codex/rev49-protected-settings` | 15 | 45 | 9 |
| `codex/rev50-registry-contract` | 16 | 46 | 9 |
| `codex/rev51-task-effect-recovery` | 18 | 50 | 9 |
| `codex/rev52-brain-integrity` | 20 | 54 | 9 |
| `codex/rev53-ordinary-recovery` | 21 | 54 | 9 |
| `codex/rev54-credential-recovery` | 22 | 55 | 9 |
| `codex/rev55-remote-session-revocation` | 23 | 55 | 9 |
| `codex/rev56-secure-dashboard-transport` | 24 | 55 | 9 |
| `codex/rev57-call-media-isolation` | 25 | 57 | 9 |
| `codex/rev58-integrated-acceptance` | 28 | 61 | 9 |
| `fix/ayat-diagnostics-scheduler` | 0 | 9 | 5 |
| `integration/rev34-reconciled` | 0 | 58 | 42 |
| `prototype/ayat-skeleton` | 14 | 1 | 392 |

## Commit history (newest first)
- [ce9a5f07a7](https://github.com/tarikk786786/AYAT-2/commit/ce9a5f07a73ae490a96b8c514c858b474dc68cea) — Fix core speech cancellation and bounded synthesis recovery
- [cadec01089](https://github.com/tarikk786786/AYAT-2/commit/cadec010897ef3c27ef4781fa492a9550b595d6f) — Document Gemini free project attestation and 48-test safety evidence
- [ad54f8db0e](https://github.com/tarikk786786/AYAT-2/commit/ad54f8db0edd627717a65539ab9b795420701af3) — Add offline Gemini and speech maintenance regressions
- [b22ea21081](https://github.com/tarikk786786/AYAT-2/commit/b22ea21081d8d4642f3f0b233db4edc3e0e124eb) — Cover Sarvam speech cost admission
- [9c8925f72e](https://github.com/tarikk786786/AYAT-2/commit/9c8925f72e8e888adc174f2726d6cd5fc8f73f93) — Prevent silent voice package upgrades and unverified paid speech
- [efabcce2d6](https://github.com/tarikk786786/AYAT-2/commit/efabcce2d6f5a02cb2a3a28fa42a7203ecd639a4) — Block Sarvam speech when cost eligibility is unknown
- [a9b096f8b5](https://github.com/tarikk786786/AYAT-2/commit/a9b096f8b515095980739325ba58c9ece3523be3) — Show blocked Gemini connection state without retrying unverified billing
- [f5cc900487](https://github.com/tarikk786786/AYAT-2/commit/f5cc9004876688547a981b61a25958867bb20542) — Prevent unattested Gemini REST and Live requests
- [f5581eacc4](https://github.com/tarikk786786/AYAT-2/commit/f5581eacc41691e37cbda06a879a196b37f97152) — Require explicit key-bound Gemini free-project attestation
- [4cb2b1e567](https://github.com/tarikk786786/AYAT-2/commit/4cb2b1e567bb1bc20b3f52d8443904fd6c16f4c8) — Record free-route policy test evidence and remaining billing blockers
- [7645fc88ad](https://github.com/tarikk786786/AYAT-2/commit/7645fc88ad44f4f411d1a46d0c717d1fd4ae115d) — Enforce zero-price limits in OpenAI-compatible generations
- [6f6e4499fe](https://github.com/tarikk786786/AYAT-2/commit/6f6e4499feb84c62466c249ff0e0573c41cee06d) — Restrict MultiBrain fallback to explicit free inference routes
- [4b62081885](https://github.com/tarikk786786/AYAT-2/commit/4b6208188558c699f2388562e90b3aedcac6b6c4) — Add zero-cost model routing regressions
- [addac871b7](https://github.com/tarikk786786/AYAT-2/commit/addac871b74439f9219bec4794f896695910cd1a) — Add conservative free model admission policy
- [f940b104db](https://github.com/tarikk786786/AYAT-2/commit/f940b104dbf2ecda0e4572c09785f7f79e9c1368) — Record canonical main consolidation and dashboard integration evidence
- [574994903c](https://github.com/tarikk786786/AYAT-2/commit/574994903cb4e38cbbfce83d94c0611c5d1ec2bf) — Exercise dashboard authentication, stop, queue and phone ingress
- [e78c61a793](https://github.com/tarikk786786/AYAT-2/commit/e78c61a793688d2c9f3cce8e0be2af086a6b7dbb) — Recheck emergency stop before dispatching remote commands
- [d277abe665](https://github.com/tarikk786786/AYAT-2/commit/d277abe665bb7fb1709fcf822ebb71907abbafbf) — Fail closed at remote dashboard command and audio ingress
- [63d41c0d7e](https://github.com/tarikk786786/AYAT-2/commit/63d41c0d7eaca48df53ae2195b01792c7f702701) — Consolidate AYAT release hardening into canonical main
- [be00be5d47](https://github.com/tarikk786786/AYAT-2/commit/be00be5d4712d566a4a8cd4fd34b7462f6de7705) — Rev40: expanded runtime/UI tests and strict branch coverage
- [addcc23a57](https://github.com/tarikk786786/AYAT-2/commit/addcc23a5715f87aa4df2eb4313a15162ec5225e) — Rev40: preserve startup on optional PortAudio host initialization failure
- [5644afda0d](https://github.com/tarikk786786/AYAT-2/commit/5644afda0da5b8a46c850fe138bbd1999c0a83aa) — Rev40: real runtime coverage, vision privacy and strict branch gate
- [58e77a3114](https://github.com/tarikk786786/AYAT-2/commit/58e77a311494c3fc4a28a7d039ed4a5cb1fb1294) — Rev39: full Python inventory and behavior regressions
- [8054b724c9](https://github.com/tarikk786786/AYAT-2/commit/8054b724c95e9d8eb5acaff4d395c3def71d07b6) — Rev39: deterministic provider Qt teardown
- [022052f3b3](https://github.com/tarikk786786/AYAT-2/commit/022052f3b3b27d41c0f519dd8c5219b6d00cd02e) — Rev39: expand root coverage and fix cloud, coding and native widget boundaries
- [d81ec5a5a8](https://github.com/tarikk786786/AYAT-2/commit/d81ec5a5a83783441df740194916ffdfc25714f9) — Rev38: repeat root test and coverage verification
- [0d8b277123](https://github.com/tarikk786786/AYAT-2/commit/0d8b277123ac5723e8e08850c7818f0425a1df5a) — Rev38: repeat root coverage repairs and enforce exact 100% acceptance mode
- [e971f9c0c5](https://github.com/tarikk786786/AYAT-2/commit/e971f9c0c51a05c063a1a198d223c5de181b62ad) — Rev37: broaden automated coverage with root-cause regressions
- [9c95ae20e9](https://github.com/tarikk786786/AYAT-2/commit/9c95ae20e994c456c0adfa2174735c3b5d0aa0d2) — Rev37: declare Playwright test-only dependency and record branch measurement
- [3524743fce](https://github.com/tarikk786786/AYAT-2/commit/3524743fcec85b6c2f794904164ba3c408e32767) — Rev37: expand behavior coverage and harden device, desktop, browser, cloud, research boundaries
- [7af3322507](https://github.com/tarikk786786/AYAT-2/commit/7af332250702dc1329596b70e5dd93b17803d45b) — Merge AYAT Rev35–36 root repairs and automated coverage expansion
- [9abcfaea0f](https://github.com/tarikk786786/AYAT-2/commit/9abcfaea0fa6c095799f3d51ab7e624e6fd3d549) — fix(voice): survive unavailable PortAudio host service on import
- [ea0de53ae1](https://github.com/tarikk786786/AYAT-2/commit/ea0de53ae19dead8575fbe0691b3222a73c68f9f) — fix(ci): install existing provider fixture SDK and audio dependencies
- [38d5392662](https://github.com/tarikk786786/AYAT-2/commit/38d5392662c1cb280724a57390f888389e7c5865) — test(rev36): expand deterministic production coverage and fix security regressions
- [f2ec85de3f](https://github.com/tarikk786786/AYAT-2/commit/f2ec85de3fb8e6d7d4b38719ebf97f3e87f1468a) — fix(qa): isolate Asterisk settings and report secure-store failures
- [0d20756e47](https://github.com/tarikk786786/AYAT-2/commit/0d20756e470757eee75de3f414f15d1cd7ba4e2f) — fix(rev35): secure root settings, wire OmniRoute, repair female fallback and regression gates
- [2d35e33b7b](https://github.com/tarikk786786/AYAT-2/commit/2d35e33b7b2b1296d8335e77cf93fb60363f7c39) — fix(ci): pin mcp>=1.0,<2, install cryptography, and split test fixture key literal
- [f7187df450](https://github.com/tarikk786786/AYAT-2/commit/f7187df450ceb85ef78e7265d5f6fe0439d14ee2) — feat: AYAT Native Unified Rev34 (clean history, secret-free snapshot from ayat-assistant@8d076dd)

## Recovery batch 1

- Rev42 screen-reader privacy; Rev43/46 protected concurrent memory; Rev47/48 authenticated and portable recovery; Rev49 protected settings; Rev50 registry contract; Rev53/54 rollback/credential recovery.
- Preserved newer main zero-cost admission, dashboard ingress and speech cancellation. Reconciled the encrypted backup file listing with main's prune-error reporting; adjusted old backup fixtures for the authenticated format.
- 82 restored isolated tests + 68 existing/current regression tests = 150 passed in Python 3.12 Linux. 25 selected Python files compile. Full System Doctor quick attempted: WARNING (Ruff missing); full pytest/Qt/Windows suite is pending. No actual user data, paid services, hardware or credentials used.
- Encryption migration is one-way for legacy runtimes; keep a protected recovery copy. Do not claim all live SQLite or logs are encrypted, or rollback is globally atomic. Portable backup scope excludes credentials.

Restored or reconciled paths:
- `.gitignore`
- `actions/background_monitor.py`
- `actions/computer_control.py`
- `core/archive_crypto.py`
- `core/backup_manager.py`
- `core/mcp_registry.py`
- `core/protected_profile.py`
- `core/screenview.py`
- `core/settings_service.py`
- `core/system_diagnostics.py`
- `core/voice_guard.py`
- `docs/AYAT_CURRENT_STATUS.md`
- `docs/AYAT_DECISION_LOG.md`
- `docs/AYAT_RELEASE_ACCEPTANCE.md`
- `memory/config_manager.py`
- `memory/memory_manager.py`
- `tests/test_ayat_diagnostics_scheduler_regressions.py`
- `tests/test_internal_repairs.py`
- `tests/test_rev35_root_repairs.py`
- `tests/test_rev42_screenview_privacy.py`
- `tests/test_rev43_memory_safety.py`
- `tests/test_rev46_memory_protection.py`
- `tests/test_rev47_encrypted_backups.py`
- `tests/test_rev48_portable_recovery.py`
- `tests/test_rev49_protected_settings.py`
- `tests/test_rev50_registry_contract.py`
- `tests/test_rev53_ordinary_recovery.py`
- `tests/test_rev54_credential_recovery.py`
- `tools/portable_recovery.py`

## Outstanding historical candidate paths (not yet restored or individually accepted)

These differences are candidates, not guaranteed missing features. Some must be merged semantically to avoid weakening main or breaking integration. Prioritize Windows root/packaging, streaming voice, task effect ledger and brain integrity, device session/transport and call isolation. Do not re-enable unverified paid providers or overwrite protected current code.

- `.github/workflows/ayat-ci.yml`
- `actions/window_control.py`
- `build_windows_exe.py`
- `config/brain_hashes.json`
- `core/asterisk_bridge.py`
- `core/audio_devices.py`
- `core/brain_manifest.py`
- `core/call_manager.py`
- `core/connection_settings.py`
- `core/installed_apps.py`
- `core/livekit_calling.py`
- `core/multi_brain.py`
- `core/runtime_pins.py`
- `core/security_hub.py`
- `core/tasks/effects.py`
- `core/tasks/engine.py`
- `core/tasks/research.py`
- `core/tasks/store.py`
- `core/tasks/tools.py`
- `core/tts.py`
- `core/voice_routing_policy.py`
- `dashboard/server.py`
- `dashboard/static/app.html`
- `docs/AYAT_MASTER_REQUIREMENTS.md`
- `docs/AYAT_TESTING_POLICY.md`
- `main.py`
- `plugins/ayat_suite.py`
- `providers/engine_pipeline.py`
- `tests/test_adaptive_intelligence.py`
- `tests/test_candidate_acceptance.py`
- `tests/test_livekit_calling.py`
- `tests/test_qa_failure_injection.py`
- `tests/test_rev30_omniroute_provider.py`
- `tests/test_rev37_coverage_inventory.py`
- `tests/test_rev37_devices.py`
- `tests/test_rev40_coverage_gate.py`
- `tests/test_rev40_runtime.py`
- `tests/test_rev41_platform_security.py`
- `tests/test_rev41_windows_audio.py`
- `tests/test_rev41_windows_control.py`
- `tests/test_rev41_windows_foundation.py`
- `tests/test_rev44_voice_reliability.py`
- `tests/test_rev45_free_routing.py`
- `tests/test_rev51_task_effect_recovery.py`
- `tests/test_rev52_brain_manifest.py`
- `tests/test_rev55_remote_sessions.py`
- `tests/test_rev56_transport_security.py`
- `tests/test_rev57_call_isolation.py`
- `tests/test_rev59_livekit_room_security.py`
- `tests/test_rev60_asterisk_isolation.py`
- `tests/test_rev61_speech_bounds.py`
- `tools/candidate_acceptance.py`
- `tools/coverage_gate.py`
- `tools/test_ayat_upgrade.py`
- `tools/test_realistic_workflows.py`

## Release gates
Full native Windows CI, missing test dependencies, measured repository-wide statement and branch coverage, signed installer and clean-install smoke test, hardware mic/speaker and account/service checks remain open. Earlier historical CI evidence is not a pass for this merged main.


## Recovery batch 2
Restored the task-local effect ledger and checkpoint recovery (Rev51), strict source manifest/candidate acceptance (Rev52), bounded STT and speech output (Rev44/61). Main was manually reconciled for mic revocation only; the divergent remote/session/media work remains to be integrated. Ten protected source digests matched the historical inventory and the two deliberately different current sources (main.py and core/gemini.py) were re-pinned. The actual 12-file source verification passed. This is not a signed release.

Additional validation: 13 task functions run directly with temp-path fixtures, 11 manifest tests, 11 streaming voice tests, seven speech-bound tests, two extracted actual main dispatch tests and five candidate tests (49 additional passes). Full pytest, native Qt, device tests and Ruff are unavailable here. Combined with batch 1, 199 focused case executions; not a measured repository-wide coverage percentage.

Newly reconciled paths (supersede the outstanding list above for these paths):
- `config/brain_hashes.json`
- `core/brain_manifest.py`
- `core/security_hub.py`
- `core/tasks/effects.py`
- `core/tasks/engine.py`
- `core/tasks/research.py`
- `core/tasks/store.py`
- `core/tasks/tools.py`
- `core/voice_routing_policy.py`
- `main.py`
- `providers/engine_pipeline.py`
- `tests/test_candidate_acceptance.py`
- `tests/test_main_mic_recovery.py`
- `tests/test_rev40_runtime.py`
- `tests/test_rev44_voice_reliability.py`
- `tests/test_rev51_task_effect_recovery.py`
- `tests/test_rev52_brain_manifest.py`
- `tests/test_rev61_speech_bounds.py`
- `tools/candidate_acceptance.py`
- `tools/test_ayat_upgrade.py`

## Recovery batch 3
Restored the Windows safety foundation and Rev59 LiveKit room isolation, with current dashboard authorization retained and rechecked after body reads. Ten LiveKit tests, three direct legacy LiveKit function calls and six portable Windows behavior fixtures passed (19 additional cases; 218 total distinct case executions across the three recovery groups). Seven existing dashboard and five candidate checks passed again. Restored Windows Rev41 pytest suites remain unexecuted locally; hosted Windows CI is separate. Server-issued LiveKit tokens may remain valid to expiry after revocation. No real device or executable acceptance.

Newly reconciled paths (supersede the outstanding list for these paths):
- `actions/window_control.py`
- `build_windows_exe.py`
- `core/audio_devices.py`
- `core/installed_apps.py`
- `core/livekit_calling.py`
- `core/runtime_pins.py`
- `dashboard/server.py`
- `tests/test_livekit_calling.py`
- `tests/test_rev37_devices.py`
- `tests/test_rev41_platform_security.py`
- `tests/test_rev41_windows_audio.py`
- `tests/test_rev41_windows_control.py`
- `tests/test_rev41_windows_foundation.py`
- `tests/test_rev59_livekit_room_security.py`
- `tests/test_windows_historical_recovery.py`

## Hosted CI follow-up
[Run 53088541967](https://github.com/tarikk786786/AYAT-2/actions/runs/53088541967) passed compile/critical lint but failed the full Windows suite (884 passed, 4 skipped, 300 subtests, 9 failures): eight older test assumptions contradict the current billing gates, and a Windows cp1252 Unicode log raised after memory persistence. Linux coverage failed on the eight outdated assumptions before reporting coverage. Fixed the memory log boundary and reconciled old fixtures without relaxing production billing policy. Local reruns: 14 memory tests, 4 router tests, 9 adaptive tests, 2 direct failure injection and 2 legacy direct cases passed. Full CI rerun pending.

[Run 53088793497](https://github.com/tarikk786786/AYAT-2/actions/runs/53088793497) (batch 3, before the preceding follow-up) reached 991 passed, 4 skipped and 307 subtests on Windows, with the preceding nine issues and five new historical diagnostics fixture failures. Updated those fixtures to preserve main's explicit prune errors, encrypted/portable file distinction, enumeration-only audio status, fetchall SQLite integrity contract and required diagnostic health evidence. The existing nine diagnostics/scheduler and eight encrypted-backup tests passed again locally. Do not mistake these fixes for a completed new hosted run.

## Final remote security reconciliation (2027-01-01)
The prior exact canonical head `8c129575598c621f9ead8d5285059f08a78bd560` passed [hosted CI 53092297887](https://github.com/tarikk786786/AYAT-2/actions/runs/53092297887). This batch recovers Rev55–57 and Rev60 remote session generation, HTTPS-only LAN transport (loopback-only on TLS failure), call ownership, nonce-bound audio grants, media epochs, SIP peer isolation, and browser audio lifecycle. Three-way reconciliation retains current exact coverage filters, bounded HTTP ingress, emergency-stop 409 and full-queue 429, Gemini key attestation, free-only generation policy and native UI. WebSockets reject stopped or expired sessions, including after an awaited receive. Previously-issued work is revalidated at provider dispatch. Re-pinned only the changed protected main.py; eleven other source digests were independently unchanged.

Local Python 3.12 evidence: 36 remote/transport/browser-call/LiveKit tests; 8 SIP tests; 7 dashboard regressions; 2 mic dispatch tests; 7 Gemini policy tests; 11 TTS cancellation tests; 11 manifest tests (82 total, all passed). Seven legacy calling/AudioSocket checks also passed, including actual local TCP PCM and ASGI bidirectional audio with synthetic input. The existing pytest runtime stop fixture now explicitly supplies the remote authorization contract; its full hosted run remains required. No external calls, provider bills, or real owner devices involved. The current build source is not a verified Windows binary.

Historical divergent OmniRoute execution is deliberately NOT restored: upstream zero-cost execution is not established by a local route or consent. The current free-only gate and later speech cancellation code remain authoritative. Existing Linux and Windows verification pipelines remain intact. Old prototype/foundation trees are not wholesale imported. This completes the targeted cumulative historical remote security reconciliation, not every aspirational device/integration requirement or 100% coverage.
