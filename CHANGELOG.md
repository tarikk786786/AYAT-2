# Changelog

All notable changes to **AYAT Unified** are documented in this file.

## [Rev31-unified-prerelease] — 2026-12-29 (branch `integration/rev31-unified`, NOT production)
### Added
- **Capability & Permission Broker**: `virtual/capability-packs.mjs` (14 fail-closed packs, zero offline LLM / Ollama, fenced on Stop) and authenticated `GET /api/capabilities` in `virtual/full-http.mjs`.
- **Authenticated Isolated Python 3.12 Worker (`ayat.worker.v1`)**: `virtual/python-worker.mjs` ↔ `workers/ayat_worker.py` (ephemeral 32-byte HMAC-SHA256 key, nonce replay rejection, stripped env, bounded 64 KiB stdio frames; never imports Legacy-AYAT `main.py`).
  - Integrated donor-derived deterministic ops: `resource.evaluate`, `live_tv.validate_url`, `life.rank`, and read-only `connectors.catalog`.
- **Encrypted Reversible Legacy Migration**: `virtual/legacy-migration.mjs` (strips secret keys/patterns, packs into `AYAT_ENCRYPTED_RECOVERY_1`, produces deterministic rollback receipt via `planRollback`).
- **Voice Routing & Bluetooth Recovery Policy**: `virtual/voice-routing-policy.mjs` (exact Indian female `hi-IN`/`ur-IN`/`hinglish`/`en-IN` preference, no silent male/robotic fallback, bounded Bluetooth disconnect retry, UTF-16 surrogate-safe streaming chunks).
- **Tests**: `tests/rev31-unified.test.mjs` (5 Node tests) and `workers/test_ayat_worker.py` (4 Python 3.12 tests).
- **Documentation & Notices**: `THIRD_PARTY_NOTICES.md` (`CC BY-NC 4.0` attribution for `MARK 58 — JARVIS / FatihMakes`), `docs/REV31_INVENTORY_AND_MAPPING.md`, and `docs/REV31_ARCHITECTURE_AND_ACCEPTANCE.md`.

### Fixed
- `virtual/test.mjs` & `tests/virtual.test.mjs`: fixed Windows `t.after()` FIFO ordering so SQLite closes before temp directory removal (`maxRetries: 5, retryDelay: 50`).
- `tests/release-gate.test.mjs`: converted `--test-reporter=` absolute Windows path to `file://` URL via `pathToFileURL`.
- `workers/ayat_worker.py`: included `nonce` in error response frames so HMAC correlation matches `python-worker.mjs`.
- `.gitignore`: added Python cache and `*.ayatenc.json` / `*.tmp` exclusions.

### Known Limitations & Blockers
- Production certified: **`0 / 107`** (`catalog/rev12-ledger.json` untouched, `main_release_authorized: false`).
- `https://github.com/Happyworld786/AYAT-1.git` returned `Repository not found` under the active `tarikk786786` token.
- Legacy-AYAT donor license is **CC BY-NC 4.0** (non-commercial only).
- Windows `SIGTERM` in `tests/launcher.test.mjs` terminates without running `cleanup()` (`424/431` pass on Windows; 7 launcher tests fail due to `session.lock`).
- `python3` resolves to the Microsoft Store stub on `PATH`; `ffmpeg`, `ffplay`, `flite`, `pocketsphinx` are `ENOENT`; no female Windows SAPI voices installed for `hi-IN`, `ur-IN`, or `en-IN`.

## [Rev30-baseline] — 2026-12-29 (tag `rev30-baseline`)
- Protected Rev30 snapshot: encrypted recovery (`AYAT_ENCRYPTED_RECOVERY_1`), OpenClaw quarantine, Ed25519 `ayat.device.v1`, Silero VAD `6.2.0` + Whisper `b5907`, `426 tests × 10 cycles` (`PASS_VIRTUAL_ONLY`).
