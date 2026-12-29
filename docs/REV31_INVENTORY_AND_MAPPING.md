# AYAT Unified Rev31 — Donor Inventory & Source-Path Mapping

- **Authoritative Destination**: `AYAT-Unified-Rev31` (branch `integration/rev31-unified`, rollback tag `rev30-baseline`)
  - *Remote Access Note*: `https://github.com/Happyworld786/AYAT-1` returned `Repository not found` under the active `tarikk786786` GitHub token. Rev31 therefore starts from the exact verified local Rev30 snapshot (`c:\Users\tarik\Downloads\Compressed\AYAT-Rev30-Windows-x64\app`, `426 tests × 10 cycles`, `PASS_VIRTUAL_ONLY`, 107 gates intact). Neither the archive nor `Legacy-AYAT` was overwritten.
- **Read-Only Capability Donor**: `Legacy-AYAT` (`tarikk786786/ayat-assistant`, branch `ayat-upgrade` at `c1cb827`)
  - **License**: **CC BY-NC 4.0** (`Copyright (c) 2026 FatihMakes`, MARK 58 — JARVIS). **Commercial use is NOT permitted.** Full notice preserved in [`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md).
  - **Tracked files audited**: `core/` (106), `actions/` (24), `reports/` (21), `tests/` (21), `tools/` (19), `gui/` (15), `providers/` (14), `docs/` (14), `models/` (9), `dashboard/` (5), `plugins/` (4), `memory/` (3), `agents/` (2), `locales/` (2).
  - **Credentials audit**: Only `core/secretstore.py` matched secret keywords in tracked Git tree. Untracked live state (`config/api_keys.json`, `.env`, `cloud_state/`, `config/activepieces/`, `config/asterisk/`, `config/certs/`) was **never** read, copied, or imported.

## Complete Capability & Source-Path Mapping

| Domain | Legacy-AYAT Donor Path(s) | Rev31 Destination / Integration | License / Cost | Disposition & Status |
| --- | --- | --- | --- | --- |
| **Core controller & event bus** | `main.py` (`JarvisLive`) | `virtual/engine.mjs` (`VirtualEngine`) | Rev30 base | **AUTHORITATIVE** — Legacy `main.py` is NEVER executed. |
| **Permission broker & Stop** | `core/security_hub.py` | `virtual/engine.mjs`, `virtual/full-http.mjs` (`/api/control/stop`) | Rev30 + CC BY-NC 4.0 idea | **ACTIVE** — single fail-closed Stop & epoch fence. |
| **Worker IPC bridge** | *(new in Rev31)* | `virtual/python-worker.mjs` + `workers/ayat_worker.py` (`ayat.worker.v1`) | Rev31 | **ACTIVE** — HMAC-SHA256, nonce replay guard, stripped env, bounded 64 KiB frames. |
| **Capability pack broker** | *(new in Rev31)* | `virtual/capability-packs.mjs` + `GET /api/capabilities` | Rev31 | **ACTIVE** — 14 packs, fail-closed on Stop, zero offline LLM / Ollama. |
| **Resource governor** | `core/resource_governor.py` | `workers/ayat_worker.py` (`resource.evaluate`) | CC BY-NC 4.0 | **INTEGRATED** — Normal / Balanced / Low-Power / Critical-Memory advisory. |
| **Live TV URL guard** | `core/live_tv.py` | `workers/ayat_worker.py` (`live_tv.validate_url`) | CC BY-NC 4.0 | **INTEGRATED** — HTTPS-only public host check, loopback/IP/userinfo blocked. |
| **Life Intelligence ranker** | `core/life_intelligence.py` | `workers/ayat_worker.py` (`life.rank`) | CC BY-NC 4.0 | **INTEGRATED** — quiet-hours / busy / Stop gated deterministic ranker. |
| **Voice & speech routing** | `core/tts.py`, `providers/tts_kokoro.py`, `core/language_policy.py` | `virtual/voice-routing-policy.mjs` + `virtual/voice-conversation.mjs` | Rev30 + CC BY-NC 4.0 | **INTEGRATED** — exact female `hi-IN`/`ur-IN`/`hinglish`/`en-IN`, Bluetooth recovery, UTF-16 safe streaming chunks. |
| **Encrypted migration** | `core/backup_manager.py`, `memory/long_term.json`, `memory/routines.json` | `virtual/legacy-migration.mjs` + `virtual/recovery-crypto.mjs` | Rev30 + CC BY-NC 4.0 | **INTEGRATED** — secret stripping, `AYAT_ENCRYPTED_RECOVERY_1`, deterministic rollback receipt. |
| **OAuth / Gmail / Calendar / Outlook** | `core/accounts_hub.py`, `core/account_oauth.py` | `connectors.catalog` (`NEEDS_AUTH`) | Free-tier quota | **STAGED (DONOR SCHEMA)** — requires owner OAuth client & real consent. |
| **Messaging (WhatsApp Biz / Telegram)** | `core/connection_settings.py`, `actions/send_message.py` | `connectors.catalog` (`NEEDS_AUTH`) | Provider terms | **STAGED (READ-ONLY CATALOG)** — explicit approval required; no blind keystrokes. |
| **MCP discovery & staged calls** | `core/mcp_registry.py` | `virtual/local-mcp.mjs` | Local free | **ACTIVE (DISABLED BY DEFAULT)** — owner-trusted stdio, one-time approval. |
| **Knowledge FTS5 / routines** | `core/knowledge_library.py`, `core/routines/` | `connectors.catalog` (`OPT_IN_PACK`) + migration `schedule` disabled | Local free | **STAGED** — disabled by default pending owner review. |
| **Calling / LiveKit / WebRTC** | `core/livekit_calling.py`, `core/call_manager.py`, `core/telecom_adapters.py` | `connectors.catalog` (`BLOCKED_NEEDS_HOST_AND_SERVICE`) | Provider terms | **BLOCKED** — requires LiveKit service + physical audio verification. |
| **Devices (Ed25519 status)** | `dashboard/server.py` pairing | `virtual/device-hub.mjs` (`ayat.device.v1`) | Rev30 base | **ACTIVE (LOOPBACK ONLY)** — read-only `controller.status`, dual deadlines. |
| **Desktop UI / 6 workspaces** | `gui/` (PyQt6) | `virtual/app.html`, `virtual/app.mjs`, `virtual/app.css` | Rev30 base | **AUTHORITATIVE** — Core, Canvas, Pulse, Radar, Nexus, Control preserved. |
| **Model routing** | `core/multi_brain.py`, `core/gemini.py` | `virtual/online-router.mjs` (loopback OmniRoute) | Owner authorized | **ACTIVE (OPT-IN)** — free-first; NO offline conversational LLM / NO Ollama. |
| **Face / hand ONNX models** | `models/face/`, `models/hands/` (YuNet MIT, SFace/MediaPipe Apache-2.0) | Not bundled | MIT / Apache-2.0 | **EXCLUDED** — heavy optional pack; avoids bloating core runtime. |
| **Legacy defects tracked** | `core/security_hub.py` recursion (fixed `f9246a6`), `main.py` post-merge SyntaxError (fixed `c1cb827`), `virtual/test.mjs:18` Windows `EPERM` cleanup | Fixed `virtual/test.mjs:18` (`maxRetries: 5, retryDelay: 50`) | N/A | **REPAIRED** — verified on Windows `win32 x64`. |
