# Rev29 — Controller admission, emergency Stop, and Local Device Hub

Date: 2026-12-29. Baseline: Rev28, commit `0b0b1d566c50c704c256704984615d2dc200912d`.
This is an isolated **staging candidate**, not the production assistant. All 107 original production acceptance requirements are retained; zero are certified. Nothing is deployed or auto-installed.

## Research decisions

- Keep pinned Node 24.24.0, SQLite and the existing single controller. Built-in HTTP timeout and crypto APIs avoid another server runtime or cryptography dependency.
- Native Ed25519 signatures with canonical SPKI and bounded session state instead of inventing a pairing encryption protocol. Signature authentication is **not encryption**. Never expose this local HTTP protocol to a LAN or Internet.
- Retain Rev28's verified CPU Whisper/Silero speech pins, existing optional router, CSS reactor and live CDP workbench. No offline conversational LLM, model or renderer download, no new runtime packages.
- Chromium 158.0.8127.0 from the pinned development-only npm package @sparticuz/chromium 158.0.1, registry SHA-512 checked against its package integrity. No addition to application files, dependencies, or bundled installer. Use the existing actual Chromium/CDP probe rather than bringing a second automation framework into the app.
- For future Windows/macOS/Linux mobile wrappers, evaluate Tauri's application permissions and packaging against the existing browser-app fallback. For Amazfit Active, verify its exact Zepp OS API level and permitted sensors first; Zepp's architecture uses a watch device app, Bluetooth to a phone Side Service, and that service's network bridge. Do not assume direct watch-to-controller networking, location or continuous health access. Wear OS and Apple Watch likewise require separately qualified platform adapters.

Primary sources:
- https://nodejs.org/download/release/latest-v24.x/docs/api/http.html
- https://nodejs.org/download/release/latest-v24.x/docs/api/crypto.html
- https://www.rfc-editor.org/rfc/rfc8032
- https://owasp.org/API-Security/editions/2023/en/0xa4-unrestricted-resource-consumption/
- https://docs.zepp.com/docs/1.0/guides/architecture/arc/
- https://docs.zepp.com/docs/reference/side-service-api/messaging/
- https://v2.tauri.app/security/capabilities/
- https://github.com/Sparticuz/chromium

## Controller defects reproduced and repaired

The Rev29 ingress regression file initially reproduced five failures on Rev28.
Owner/agent authorization is now checked before buffering JSON and again after receiving it. JSON reads are bounded by payload size, an absolute ten-second deadline and concurrent admission limits (8 normal, 2 desktop bootstrap, 2 device status). Unauthorized/oversized incomplete requests close the connection. Unsupported Expect/100-continue is rejected without admitting the body. Capture the controller epoch at admission and recheck it after reading; commands and seeding cannot mutate state across Stop/Resume. The independent empty-body owner Stop endpoint bypasses the JSON reader pool and refuses a stale Stop receipt after Resume. Voice upload's existing dedicated compute reservation and cancellation fences remain.

## Local Device Hub / SDK v1

From Control > Local Device Hub, explicitly pair a trusted local adapter by its label and Ed25519 public key. The UI reports actual `AWAITING_KEY_PROOF` or `KEY_VERIFIED` and allows revocation; fixtures elsewhere remain explicitly simulated.

To exercise the reference adapter, run the controller and note its actual loopback port, then run:
```sh
node scripts/device-probe.mjs PORT
```
Paste its public key in Control. Pair and copy the one-line grant back into the terminal. Two real signed status calls should succeed. Revoke through Control, or Stop AYAT. No private key, owner token, personal record or audio is forwarded to the adapter. Keys and grants are in memory; restart, Stop, owner-token revocation or explicit device revocation invalidates sessions. Closing the UI alone does not revoke backend ownership.

Wire contract:
- `POST /api/device/pair`: owner bearer; header `X-AYAT-Device-Consent: local-status-only`; exact JSON fields `label`, `publicKey` (base64url canonical Ed25519 DER SPKI, 44 bytes).
- Response has protocol `ayat.device.v1`, UUID, random challenge, exact scope `controller.status`, proof deadline 120 seconds and max lifetime 30 minutes. Maximum eight sessions per controller, no duplicate key.
- `POST /api/device/status`: header `X-AYAT-Device-Protocol: ayat.device.v1`; no owner bearer; exact fields `id`, successive positive safe-integer `counter`, `signature` (canonical base64url Ed25519 signature, 64 bytes). Sign UTF-8 JSON array `["ayat.device.v1",id,challenge,counter,"controller.status"]`. Counter starts at 1; at least 500 ms between accepted messages. Never retry an ambiguous consumed counter blindly: re-pair if uncertain. Response is only staging readiness, scope, counter, expiry and false production certification. The reference SDK uses Node crypto and is not a native mobile SDK.
- `POST /api/device/revoke`: same owner header and original pairing owner; exact `id`. No owner/agent scopes are granted to device clients.
- Owner overview and conditional overview show the actual session states. Redacted owner journal events record pair, first successful key proof, and explicit revoke; no key/challenge/label/signature is persisted in events. Revocation on Stop/token loss and expiry clear the in-memory records. No new durable private device storage, telemetry, health readings or personal data.
- Local wall-clock TTL only; no authenticated server response, TLS, encrypted cross-device transport, persistence, QR pairing, discovery, Bluetooth, remote control, handoff or sync **yet**. The transport remains loopback bound. A future adapter must define secure mutual authentication, encrypted transport, platform keychain, permissions, conflict resolution and actual device tests before expanding scopes.

## Acceptance delta (staging only)

| Requirement | Location / test | Actual result and remaining limitation |
|---|---|---|
| Secure core API, Stop and cancellation | virtual/full-http.mjs, tests/rev29-ingress.test.mjs | Seven actual HTTP tests (includes initial five regressions). Stop works even while JSON slots are occupied; no stale mutation; no unbounded-read claim for all possible local DoS. |
| Device protocol, least privilege, replay, expiration and revocation | virtual/device-{hub,protocol,client}.mjs, tests/rev29-device.test.mjs, scripts/device-probe.mjs | Four real HTTP/crypto tests, generated keys. Local readiness only; eight sessions cap. Public device transport unavailable. |
| Functional Control UI and live monitor | virtual/app.mjs, tests/ui.test.mjs, installer/probe-browser.mjs | UI regression through real local HTTP and actual Chromium pairing, proof, revoke and live 960×540 browser preview in two panels. 1440×900 and 390×844 layout passed no horizontal overflow; reduced motion verified; no JS exceptions. |
| Voice retention | tests/rev26-reliability.test.mjs, tests/ui.test.mjs, speech tests, actual Chromium media-only probe | Existing voice/cancellation regressions retained; actual file-backed browser microphone meter, recording, mute and local playback with no forwarding to model. Decoder not configured in this host probe. Model response fixture; no Windows/physical audio, natural female voice or multilingual accuracy evidence. |
| Non-destructive versioned installation | installer/portable.mjs, installer/windows-setup.ps1, tests/bundled-application.test.mjs | Initial shortcut modernization broke an old assertion; restored the prior Rev24 message and added Rev29 handling. Fixture install/reuse/replacement denial preserve Rev28. No Windows installer run or signed EXE produced. |
| Resource and cost | scripts/benchmark-fixture.mjs | No new production dependency, asset, paid service or offline conversational model. New empty-device overview adds 100 bytes for the benchmark fixture. Performance measurements are documented below; target Windows resource/latency test remains blocked. |
| Production acceptance, account authorization and autonomous evolution | catalog/rev12-ledger.json, docs/HOST_ACCEPTANCE_MATRIX.md, existing release gate | Original ledger unchanged; gate refuses production. Source-only candidate in an isolated branch. No deployment, no automatic repairs to live production, no new account connections. |

## Measured synthetic workload

Six runs per revision, alternating the order, using the same Linux host and existing 1,000-record workload. Reported values are medians across runs (each snapshot run had 20 requests). Single-run initial results varied substantially; this is a synthetic diagnostic, not a guarantee.

| Metric | Rev28 | Rev29 |
|---|---:|---:|
| 1,000 writes total | 248.85 ms | 224.58 ms |
| Write p95 | 0.84 ms | 0.63 ms |
| Snapshot median | 48.03 ms | 38.63 ms |
| Snapshot p95 | 104.40 ms | 86.19 ms |
| Event replay | 223.15 ms | 231.61 ms |
| Peak process RSS | 123.90 MiB | 126.11 MiB |
| Snapshot bytes | 473807 | 473907 |

No meaningful speed claim from this shared runner. Replay and peak RSS were slightly higher in the candidate; measure on the Windows host. The added device capability is bounded and does not introduce a runtime framework or large asset.

## Actual tool commands and reproducibility

```sh
npm test
node --test tests/rev29-*.test.mjs tests/ui.test.mjs tests/bundled-application.test.mjs
node installer/probe-browser.mjs /path/to/verified/chromium /path/to/screenshots --media-only fixtures/voice/english_slt_diagnostic.wav
npm run release:virtual -- 10
npm run release:check
python -B scripts/adversarial-gate.py
npm run host:doctor
```

The browser must be a trusted developer test binary in a temporary profile. Media-only mode uses a retained synthetic test WAV, not a physical device. Browser path/output paths are not distribution inputs. Linux host doctor returned exit 2 (blocked) with missing authorized real gateway/policy, continuous capture/wake/AEC/real-time speech, Whisper binary/weight, unavailable Windows SAPI and no requested physical capture. FFmpeg and PCM diagnostic worked; Flite English diagnostic is not the target voice, and PocketSphinx produced no transcript. The prior Rev28 actual Whisper evidence remains historical, not a new Rev29 decoder run.

## Next acceptance priorities

1. Test on a clean Windows staging PC: physical mic/speaker/Bluetooth, Hindi/Urdu/Hinglish/English recognition and exact female voice audition, wake-word, live echo suppression and interruption, latency distribution, recovery and sustained memory. Do not certify a missing locale or substitute a male voice.
2. Qualify encrypted device transport and platform-specific pairing with permissions on the exact Amazfit Active / Zepp OS version, Android/iOS and TV. No direct device access until owner-authorized physical staging.
3. Review and qualify actual authorized connector, model and MCP integrations; persist encrypted credentials via OS keychain, validate OAuth, verify real results and revocation. No placeholder labels promoted to connected.
4. Benchmark GPU profiles and optional cinematic rendering on target devices; keep the current lightweight reactor and accessible interface. Require real audio frames/state for any audio visualization.
5. Maintain staged evolution, tested backups/rollback, SBOM and pinned dependency advisory review, signed release artifacts and owner approval. Re-run the full acceptance ledger before any production claim.
