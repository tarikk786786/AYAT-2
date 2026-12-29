# AYAT Rev30 evolution — controlled staging
Date: 2026-12-29. Base: Rev29 commit 99dd5be43a38c6d9338d06dec7243de7981684a8. Preserve all 107 original owner-host gates, previous records/configuration, prior candidates, and one controller. This cycle deliberately does not admit external accounts, enable remote device control, install an offline conversational model, or deploy production.

## Research and selection
- [OpenClaw releases](https://github.com/openclaw/openclaw/releases), including the newer 2026.12.23 tag: newer is not evidence that the prior dependency issues are resolved. The Rev29 lock audit reported 24 affected dependency entries (10 high, 14 moderate), zero critical. OpenClaw was already disabled in staging; remove its active dependency graph rather than install an unverified replacement or duplicate orchestration framework. Keep exact legacy manifest and lock as non-installable snapshots. The direct exported helper must fail closed even if a previously installed runtime exists.
- [npm ci](https://docs.npmjs.com/cli/v11/commands/npm-ci/) lifecycle controls: no default third-party production packages are necessary. Clean install uses the root lock only, offline, with scripts ignored. The new root lock audit reports zero affected entries (does not scan the legacy snapshot, Node executable, or optional runtime binaries).
- [OWASP password storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html), [MDN Web Crypto deriveKey](https://developer.mozilla.org/en-US/docs/Web/API/SubtleCrypto/deriveKey), [MDN AES-GCM parameters](https://developer.mozilla.org/en-US/docs/Web/API/AesGcmParams): choose native browser WebCrypto, rather than adding a cryptography dependency. PBKDF2-HMAC-SHA-256 600,000 iterations, 128-bit random salt, AES-256-GCM 96-bit random IV and 128-bit authentication tag. Fixed envelope metadata is authenticated as AAD. Browser keys nonextractable, passphrase not persisted or sent to server. Legacy plaintext recovery preserved and explicitly labelled. No claim of full DB encryption.
- Existing Chromium, Node test runner, actual local HTTP, pinned Whisper/Silero staging bundle and existing locale-specific female speech route retained. No new graphics library, speech model or agent framework without a measurable advantage. Source-level persona prompt improves guidance only; naturalness and language accuracy need actual hardware/provider evidence.

## Implementation and evidence
Baseline: 415 of 415 tests passed. Initial new regressions reproduced default package graph, direct helper execution, clock rollback expiry, stale recovery import and missing encrypted UI. The voice-specific regression separately reproduced missing persona/language guidance. These cases are retained in the mandatory named test inventory. No production promotion.

| Requirement | Implementation / evidence | Scope and limitation |
|---|---|---|
| Runtime isolation | package.json, package-lock.json, src/foundation.mjs, src/cli.mjs; rev30-security.test.mjs | No live helper even with installed legacy stub; doctor shows quarantine. Legacy graph preserved for later review, not repaired upstream. |
| Recovery encryption | virtual/recovery-crypto.mjs, virtual/app.mjs, tests/rev30-recovery-crypto.test.mjs, tests/ui.test.mjs, actual Chromium probe | Export/import creates copies, max 100 records and 96 KiB plaintext. Wrong passphrase/tampering rejected; canonical encoding and fixed parameters validated before KDF. Browser-only passphrase/key. Restored plaintext is sent to the authorized loopback server. No full encryption-at-rest, deleted record recovery, keychain or remote backup. Existing memory objects not changed. Passphrase must be retained independently; unrecoverable if forgotten. |
| Cancel stale restore | virtual/full-http.mjs, tests/rev30-security.test.mjs, tests/ui.test.mjs | Encrypted UI sends current controller fence; Stop/Resume rejects stale import. Leaving Nexus/disconnect drops pending UI results. Legacy API remains compatible. |
| Device grant expiry | virtual/device-hub.mjs, tests/rev30-security.test.mjs | Both wall-clock and monotonic deadlines enforced for proof and grant; no new permissions, remote pairing, TLS or mobile verification. |
| Voice | virtual/voice-conversation.mjs, tests/voice-conversation.test.mjs | Explicit Hindi, Urdu, Hinglish, Indian English guidance, truthful AI persona and well-formed bounded responses. Existing manual interrupt and auto-relisten tests retained. Actual Chromium file-backed capture, meter, mute and playback; no decoder/model/female voice hardware certification in this run. |
| UI and device | installer/probe-browser.mjs | Actual Chromium WebCrypto round-trip, device proof/revocation, two 960×540 live CDP previews, responsive 1440×900 and 390×844, reduced motion, no JS exceptions. Router endpoint was a fixture. |
| Upgrade/rollback isolation | installer/portable.mjs, windows-setup.ps1, tests/bundled-application.test.mjs | Rev30 separate installation directory, Rev29 preserved, no differing-bundle overwrite. Fixture filesystem only; actual Windows installation, shortcut and uninstall unverified. |
| Release | catalog/release-required-tests.json, scripts/release-gate.mjs, docs/HOST_ACCEPTANCE_MATRIX.md | Repeated source-bound verification and adversarial evidence checks; actual provider, device, Windows, signed updates and production ledger remain blocked. |

## Synthetic performance comparison
Three paired alternating-order runs on the same Linux host, 1,000 writes and 20 snapshots per run. Medians of run metrics. Not a Windows benchmark or proof of latency improvement.

| Metric | Rev29 | Rev30 |
|---|---:|---:|
| Write total | 265.53 ms | 218.88 ms |
| Write p95 | 0.67 ms | 0.43 ms |
| Snapshot median | 39.29 ms | 40.08 ms |
| Snapshot p95 | 102.40 ms | 98.68 ms |
| Replay | 266.62 ms | 302.96 ms |
| Peak process RSS | 127.29 MiB | 126.71 MiB |
| Snapshot bytes | 473907 | 473907 |

Replay median increased in this small noisy sample; no replay code was modified and no performance superiority claimed. Profile on target hardware. WebCrypto KDF intentionally costs computation only at explicit encrypted backup/restore, not during normal voice or rendering. No new runtime framework or large assets.

## Verification / next acceptance
Run npm test; npm run release:virtual -- 10; npm run release:check; python -B scripts/adversarial-gate.py; npm run host:doctor. Retain logs and exact source fingerprint with staging artifacts. Run the actual browser probe with an authorized test Chromium and retained diagnostic WAV. Install the candidate side-by-side only after owner reviews and authorizes. Next unresolved work: verify actual Windows microphones and Bluetooth, multilingual STT accuracy, exact native Indian female voices, real model route under authorized free quotas, external connector OAuth, encrypted persistent personal storage/keychain, remote device transport, signed installer/update and rollback on real devices. All 107 production gates remain unverified.
