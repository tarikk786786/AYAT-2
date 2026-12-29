# AYAT Unified Rev31 — Architecture, Verification & Blocker Report

- **Branch**: `integration/rev31-unified` (rollback tag: `rev30-baseline`)
- **Runtime**: Node.js `v24.24.0` (built-in SQLite + WebCrypto) + isolated Python `3.12` worker (`ayat.worker.v1`)
- **Host Measured**: Windows `win32 x64`, 20 logical CPUs, 16,066 MiB RAM, ~407.7 GiB free disk

## Single-Authority Architecture
1. **Controller**: `virtual/engine.mjs` (`VirtualEngine`) — single task, approval, receipt, epoch and Stop owner.
2. **Permission Broker**: `VirtualEngine.auth()` + `virtual/full-http.mjs` explicit consent headers + `virtual/capability-packs.mjs` (14 packs, fail-closed on Stop).
3. **Event Bus**: SQLite `events` journal + `virtual/projection.mjs` + Pulse inspector.
4. **Memory Store**: SQLite `objects`/`tombstones` + `virtual/recovery-crypto.mjs` (`AYAT_ENCRYPTED_RECOVERY_1`) + `virtual/legacy-migration.mjs` (secret-stripping, reversible rollback receipt).
5. **Model Router**: `virtual/online-router.mjs` (loopback OmniRoute `3.8.56` opt-in). Zero offline conversational LLM / zero Ollama.
6. **Voice-Session Owner**: `virtual/voice-conversation.mjs` + `virtual/voice-routing-policy.mjs` (exact Indian female `hi-IN`/`ur-IN`/`hinglish`/`en-IN` preference, no silent male/robotic fallback, bounded Bluetooth disconnect retry, UTF-16 surrogate-safe streaming chunks).
7. **On-Demand Python Worker**: `virtual/python-worker.mjs` ↔ `workers/ayat_worker.py` (`ayat.worker.v1`) — HMAC-SHA256 authenticated stdio JSON-lines, ephemeral 32-byte key, nonce replay rejection, stripped environment, hard timeout/kill, zero Legacy-AYAT `main.py` import.

## Measured Verification Results (Real Windows `win32 x64` Run)

| Command / Gate | Result | Notes |
| --- | --- | --- |
| `workers/test_ayat_worker.py` (Python 3.12) | **PASS (`4 / 4`, `0.101s`)** | Resource governor, Live TV URL guard, life ranker guards, real stdio HMAC + replay rejection |
| `catalog/build_ledger.py --verify-only` (Python 3.12) | **PASS (`0/107`, `10/10` mutations rejected)** | `SHA256 7475500d4ad798cc6d7cbb313bddb44a9cde8b1d369b25396c6149f21008e7cf` |
| Targeted Node suites (`virtual/test.mjs`, `tests/virtual.test.mjs`, `tests/release-gate.test.mjs`, `tests/rev31-unified.test.mjs`) | **PASS (`56 / 56`, `0` skipped, `1.18s`)** | Includes Windows `t.after()` FIFO fix, `G12` `file://` URL fix, live `/api/capabilities`, real `ayat.worker.v1` IPC, encrypted migration & voice/BT policy |
| Full Node suite (`426` baseline + `5` Rev31 = `431`) | **`424 passed, 7 failed, 0 skipped` (`3.76s`)** | All 7 failures are in `tests/launcher.test.mjs`: on Windows, `child.kill('SIGTERM')` executes `TerminateProcess` without running `cleanup()`, leaving `session.lock` behind |
| `scripts/benchmark-fixture.mjs` (Node `v24.24.0`, 1,000 records) | **Measured** | Write `2816.12 ms` (`p95 3.94 ms`), snapshot median `31.07 ms` (`p95 39.55 ms`, `473,907 B`), replay `225.98 ms`, peak RSS `125.54 MiB` |
| Baseline `release:check` (before Rev31 edits) | **PASS (`426 tests × 10 cycles`)** | `PASS_VIRTUAL_ONLY` on untouched `rev30-baseline` |
| Post-edit `release:check` / `release:virtual -- 10` / `adversarial-gate.py` | **BLOCKED (honest)** | `python3` resolves to Windows Store stub on `PATH` (use `uv` Python 3.12); Windows `SIGTERM` fails `tests/launcher.test.mjs`. **Run full 10-cycle gate + adversarial gate in Linux CI on `integration/rev31-unified`.** |
| `npm run host:doctor` | **Exit `2` (honest blocked)** | `ffmpeg`, `ffplay`, `flite`, `pocketsphinx` are `ENOENT` on `PATH`; `0/107` certified |

## Mandatory Acceptance & Blocker Disclosure (Honest Status)
- **Production Certified**: **`0 / 107`** (`main_release_authorized: false`; `catalog/rev12-ledger.json` untouched).
- **Remaining Blockers**:
  1. **`Happyworld786/AYAT-1` remote access**: GitHub returned `Repository not found` for the `tarikk786786` token. Rev31 is based on the verified local Rev30 snapshot (`c:\Users\tarik\Downloads\Compressed\AYAT-Rev30-Windows-x64\app`). Sync against `Happyworld786/AYAT-1` once access is granted.
  2. **License restriction**: Legacy-AYAT donor (`MARK 58 — JARVIS / FatihMakes`) is **CC BY-NC 4.0** (non-commercial only). Commercial distribution requires separate licensing or clean-room replacement.
  3. **Indian female Windows SAPI voices**: None installed on this PC for `hi-IN`, `ur-IN`, or `en-IN`. Voice output requires installing compatible Windows voice packs or explicitly authorizing a neural cloud female voice.
  4. **Host CLI audio tools**: `ffmpeg`, `ffplay`, `flite`, and `pocketsphinx` are `ENOENT` on `PATH` (`host:doctor` exits `2`, honestly blocked).
  5. **Real accounts / OAuth / hardware**: Gmail, Calendar, Outlook, WhatsApp Business, Telegram, GitHub, Vercel, LiveKit calling, physical mic/speaker/Bluetooth, wake word, acoustic echo cancellation, barge-in, mobile/watch/TV pairing, and signed Windows installer remain **`BLOCKED / NOT_VERIFIED`**.
