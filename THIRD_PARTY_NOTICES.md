# Third-Party Notices & License Attribution

## AYAT-Next / AYAT-Unified Core
- Base runtime: Node.js `v24.24.0` (MIT License) with built-in SQLite and WebCrypto.
- Quarantined legacy dependency snapshot: `catalog/quarantine/openclaw-2026.12.22/` (non-installable reference only; execution denied by `src/foundation.mjs`).
- Optional speech binaries (distributed separately, SHA-256 pinned in `installer/runtime-pins.json`):
  - `whisper.cpp` `b5907` (MIT License)
  - Silero VAD GGML `v6.2.0` (MIT License)
- Optional loopback router (distributed separately, SHA-256 pinned in `installer/router-pins.json`):
  - OmniRoute `3.8.56` (see `OMNIROUTE-LICENSE.txt` in router payload).

## Legacy-AYAT Capability Donor Attribution (`CC BY-NC 4.0`)
Certain design concepts, schemas, validation policies, and isolated worker algorithms adapted in **AYAT Unified Rev31** derive from **Legacy-AYAT** (`tarikk786786/ayat-assistant`, branch `ayat-upgrade` at `c1cb827`), which is itself derived from:

> **MARK 58 — JARVIS**
> Copyright (c) 2026 **FatihMakes**
> Licensed under the **Creative Commons Attribution-NonCommercial 4.0 International License (CC BY-NC 4.0)**.
> Canonical text: https://creativecommons.org/licenses/by-nc/4.0/legalcode

> **Important License Restriction:** Because Legacy-AYAT / MARK 58 is licensed under **CC BY-NC 4.0**, **commercial use of any derived material is NOT permitted** without separate permission from the copyright holder(s). All adapted designs and worker modules in Rev31 retain attribution and do **not** copy any credentials, tokens, API keys, private memory, or personal runtime state.

### Referenced Legacy-AYAT Files (Read-Only Donor)
- `core/resource_governor.py` — RAM/CPU/power governor mode thresholds (Normal / Balanced / Low-Power / Critical-Memory).
- `core/live_tv.py` — Public IPTV-org / Free-TV stream URL safety validation schema.
- `core/life_intelligence.py` — Contextual quiet-hours/meal/bedtime/cooldown candidate ranking policy.
- `core/security_hub.py` — Emergency-stop non-recursive guard, untrusted content wrapping, SHA-256 integrity checks.
- `core/backup_manager.py` — Manifest-checked SQLite snapshot and non-executable restore policy.
- `core/mcp_registry.py` — Approved server registry, explicit trust gating, masked credential key isolation.
- `core/accounts_hub.py`, `core/account_oauth.py` — OAuth PKCE / read-only provider verification contract inventory (no tokens or accounts copied).
- `core/livekit_calling.py`, `core/call_manager.py`, `core/telecom_adapters.py` — Calling/device architecture inventory (staged as disabled optional pack).
- `providers/tts_kokoro.py`, `core/tts.py`, `core/language_policy.py` — Indian female voice & Hindustani/Urdu/English speech policy inventory.
- `models/face/NOTICE.md` (YuNet MIT / SFace Apache-2.0) and `models/hands/NOTICE.md` (MediaPipe Apache-2.0) — not bundled into Rev31 core.
