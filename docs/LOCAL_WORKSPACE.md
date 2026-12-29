# Rev14 — offline functional workspace and integration test laboratory

The single local controller continues to own SQLite, auth, journal, virtual effects, and scheduler. No second brain or real OpenClaw execution, model/provider integration, new npm dependencies, cloud services, or subscription charges were added. This is not the complete native Windows assistant. All 107 production acceptance cases are still unverified. The new local operations are actual deterministic tools, not model behavior.

## Build and operate

Node 24.24 or later Node 24, Python 3 for the verification gate. From the extracted directory:
```powershell
npm run release:check
npm run release:virtual -- 10
npm start
```
Use the printed exact loopback URL and owner fixture token (never a real account credential). Start only one process per saved session. Ctrl+C gracefully stops it; resume the printed session ID using `node virtual/main.mjs --resume <id>`. Keep the local journal private. Existing host doctor remains available using `npm run host:doctor` (exit 2 = not certified). No npm install is needed for these local features.

### Core
- `/help`, `/status`: explicit supported routes and truthful local-only state.
- `/calc (12+3)*4`: bounded arithmetic with parentheses, decimal, unary sign, + - * / %. No eval or shell, no arbitrary functions. JavaScript number arithmetic, not exact financial calculation.
- `/find keyword`: literal normalized Unicode case-insensitive scan of saved notes (up to 10 hits, 300 characters/hit). No model/semantic search or external call. Read-only commands are not durably cached, so reusing a query command ID after deleting a note does not return the cached result. SQLite deletion is logical, not secure erasure of historical database pages or backups.
- `/remind 5 tea`: create a real private local reminder (1–1440 minutes, 100 active limit, 240-character message). Scheduler checks on a one-second interval while runtime is running. Due state is transactional and idempotent; previous versions prevent stale cancellation. Global pause or emergency Stop prevents due transitions; overdue reminders become due after explicit resume/unpause and a scheduler tick. Does not send system notifications or messages, and does not run when the PC is off. Use `/reminders` to inspect the first 20 records; Core shows up to 20. Private notes, reminders and result replies restricted to owner. No external effects.
- Ordinary free-form chat retains deterministic virtual responses clearly marked in their content; actual LLM is not wired.

### Audio diagnostics
- Click **Start microphone meter** only with physical consent in a private room. Browser getUserMedia permission is required. Web Audio analyser calculates RMS locally, never connects microphone to speaker, never records or uploads PCM, never calls a model. 60-second measurement limit while the timer is running; immediately mute on navigating away, page hide, disconnect, stale connection, denied/revoked permission, observed global Stop, device end, or explicit Mute. Browser/OS may suspend timers; this is not a continuously supervised physical privacy guarantee. Kill/revoke OS permission if uncertain. A permission grant that arrives after Stop is fenced and tracks are released. Physical mic access is unverified on this host.
- **Play English test sample** fetches the retained 5.9-second diagnostic WAV from the authenticated local backend for browser speaker playback. Owner click only, global Stop fences new fetches; local stop pauses/revokes object URL. Backend stop/timeout/revocation observed through polling. No live TTS, no target female Hindi/Urdu/Hinglish guarantee. Playback started merely reports browser API result, does not establish what was physically heard. Lower volume beforehand.
- Physical STT, real wake model, streaming language model, full acoustic AEC, barge-in, voice naturalness, speaker and mic hardware testing all remain blocked. See HOST_STAGING.md for separate optional Whisper/SAPI/FFmpeg host diagnostic commands.

### Canvas and Pulse
Live document preview supports headings, simple bullets, paragraphs and fenced code (4,000 characters / 250 lines). Rendering uses textContent only, so expressions/HTML/scripts remain literal text. Save a local artifact for durable readback. This is not a managed browser, desktop capture, arbitrary executable app renderer, or code runner. Browser/takeover and account-related controls remain explicitly virtual. Pulse shows journal state/automation events. Refresh sends role-bound stream/cursor; unchanged state returns only a small authenticated receipt. Changed state still fetches full overview; no large-history production-scale guarantee or incremental sync introduced. Network failure stops audio diagnostics. UI result is fenced on session epoch changes. Owner can choose theme and reduced motion in Control; they persist. Viewer sees default appearance and cannot change it. Mini screen is CSS layout, not a native always-on-top window.

## Real and simulated verification distinctions
- Actual Linux process launch/reopen, HTTP, SQLite, typed local command, local scheduler state, authenticated sample bytes, UI mock DOM and pure rendering exercised.
- Audio API tests use injected fake MediaStream, analyser, audio element and timers; no audio hardware was available or opened. No actual Windows build, WebView, full browser rendering, desktop, native packaging, external provider, accounts, real STT model or production runtime is certified.
- Previous 160 tests retained, new tested routes freeze named cases in the required manifest. Source-bound release evidence, adversarial gate, clean extraction and package smoke are mandatory. Production remains 0/107; do not override or publish this as a native production assistant.
