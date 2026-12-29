# AYAT-Next — Rev31 Unified Integration Candidate (on protected Rev30 foundation)
An executable, offline integration project based on the exact Rev10 OpenClaw foundation and Rev12 contract laboratory. **This is a virtual edition, not the actual Windows AI assistant.** It deliberately disables live OpenClaw startup and real provider/connector actions. Rev14 adds explicitly requested browser-local microphone measurement and retained diagnostic WAV playback; neither is continuous voice or actual AI. No model download, account credentials, paid service, or npm installation is needed for the default virtual edition. Optional voice/model integrations require separately installed local resources.

## Rev31 — isolated Python worker, capability broker & encrypted legacy migration

Branch: `integration/rev31-unified` (rollback tag: `rev30-baseline`). Preserves the entire Rev30 frontend, backend, animation engine, voice controller, entry points, settings, `src/`, and `catalog/` untouched. Adds fail-closed capability packs (`virtual/capability-packs.mjs`, `GET /api/capabilities`), HMAC-SHA256 authenticated on-demand Python 3.12 worker (`virtual/python-worker.mjs` ↔ `workers/ayat_worker.py`, `ayat.worker.v1`), encrypted secret-stripping Legacy-AYAT migration (`virtual/legacy-migration.mjs`), Indian female voice & Bluetooth recovery policy (`virtual/voice-routing-policy.mjs`), and `CC BY-NC 4.0` attribution (`THIRD_PARTY_NOTICES.md`). See [`docs/REV31_INVENTORY_AND_MAPPING.md`](docs/REV31_INVENTORY_AND_MAPPING.md), [`docs/REV31_ARCHITECTURE_AND_ACCEPTANCE.md`](docs/REV31_ARCHITECTURE_AND_ACCEPTANCE.md), and [`CHANGELOG.md`](CHANGELOG.md). Production remains blocked (`0/107`).



## Rev30 — encrypted recovery and runtime isolation

See [Rev30 evolution and acceptance delta](docs/REV30_EVOLUTION.md). An optional browser-local encrypted workspace recovery export/import protects selected notes, goals and artifacts with PBKDF2 and authenticated AES-GCM. The existing plaintext format remains explicitly labelled. The disabled OpenClaw dependency graph is preserved as a non-installable historical snapshot and no longer enters the default npm graph; the legacy helper now denies execution. Device grants have independent monotonic expiry. Voice prompts honor the selected language and AYAT persona without splitting UTF-16 surrogate pairs at speech boundaries. No offline conversational model, paid service, or new runtime library. Production remains blocked.

## Rev29 — bounded requests and a real local device foundation

See [Rev29 evolution and acceptance delta](docs/REV29_EVOLUTION.md). Request bodies are authenticated and bounded, delayed commands cannot cross Stop/Resume, and the dedicated Stop route bypasses JSON reader saturation. The Control workspace now supports ephemeral, Ed25519-proven read-only local adapters, with actual key proof status and revocation. No additional runtime dependencies, remote device transport, offline chat model or production certification.

## Rev28 — verified tool selection and speech detection

See [Rev28 research, speech, and visual upgrade](docs/REV28_TOOL_RESEARCH_AND_VAD.md). CPU Whisper b5907 uses a pinned Silero VAD speech-only model; the retained English diagnostic now uses its actual phrase. No offline chat LLM or second controller. The Windows and external-service acceptance gates remain closed.

## Rev27 — interruption recovery and deeper speech diagnostics

See [Rev27 interruption and diagnostics](docs/REV27_INTERRUPTION_AND_DIAGNOSTICS.md). A cancelled individual recognition turn no longer invalidates the entire owner session, interrupted processing waits for confirmed idle, and delayed text bodies cannot cross Stop/Resume. The explicit Windows Check command also runs local-file recognition and exact female synthesis probes. Prior installed revisions remain intact; production acceptance is still required.

## Rev26 — unified pipeline reliability

See [Rev26 pipeline reliability](docs/REV26_PIPELINE_RELIABILITY.md) for unified compute admission, safe upload cancellation, live pipeline monitoring, speech endpointing and actionable failures. The installer keeps Rev24 and Rev25 intact. The owner-host production gate remains closed.

## Rev25 — microphone and voice reliability

See [Rev25 voice reliability](docs/REV25_VOICE_RELIABILITY.md) for the new microphone device selector, actionable permission errors, exact-female-voice preflight, explicit text-reply mode, bounded quiet-window recovery, complete manual interruption and actual Chromium/Whisper retest. Install the new revision in its separate user-local Rev25 folder. No offline conversational model, external account, production certification or Windows voice pack is added.

## Rev24 — bundled Windows application

The full distribution contains actual verified Windows x64 Node, Whisper CPU
decoder and multilingual recognition weights, plus the separately owner-started
official OmniRoute Windows executable. This is no longer a source-only archive.
Extract all files and run **Install-AYAT.cmd** or **Start-AYAT.cmd** at the outer
archive root; no Node/npm download or STT model download is required. Use
Start-AYAT-Router.cmd to start the separate router only when you consent, then
configure a legitimate zero-cost-only provider and select its model in AYAT.
No offline conversational LLM is installed or started. The existing Edge/Chrome
and Windows speech voices remain OS requirements. The package contains a
script-based per-user installer, not a native signed AYAT EXE. See the included
[Rev24 bundle documentation](docs/REV24_BUNDLED_APPLICATION.md) for verification,
known limits, and the remaining owner-host acceptance.


## Rev23 — start the application

Extract the complete archive to a new folder on Windows 11 x64. Run
`Install-AYAT-Voice.cmd` once to prepare the explicitly consented speech runtime,
then `Start-AYAT-App.cmd` to open the dedicated desktop workbench in installed
Microsoft Edge or Google Chrome app mode. With a compatible installed Node,
`Start-AYAT.cmd` opens the same workbench without the optional speech runtime.
The desktop app retains the local workspace between clean launches. This is not
a native Windows EXE. No offline conversational model is installed or launched.
Control > AI model connection accepts a separately managed localhost OmniRoute
connection, discovers model IDs, and requires explicit selection and consent.
Core routes regular chat and opted-in voice transcripts through that one model.
Canvas allows explicit browser-tab and trusted local MCP server configuration.
Physical devices, actual external accounts/providers, OpenClaw Gateway and
Windows acceptance are not certified. See [Rev23 application setup](docs/REV23_APPLICATION.md).


## Rev21 voice-only setup

Explicit Windows x64 portable voice-only setup (Node and Whisper STT, optional OS voices).
No conversational LLM or model server is downloaded, installed or started by the launcher.
A bounded, opt-in hands-free session remains disabled without a separately authorized model.
When configured, automatic STT/model/TTS/relisten with manual interruption, one bounded ephemeral turn of context,
and no tool or account actions. This is half-duplex staging, not full duplex or a
guarantee of natural voice. Follow [setup and physical acceptance](docs/REV20_VOICE_SETUP.md)
and run Install-AYAT-Voice.cmd followed by Start-AYAT-Voice.cmd on the owner PC.
Windows availability and Urdu female TTS remain concrete blockers when unsupported.

## Rev19 workbench repair

Microphone recording and local playback now work independently of the optional STT decoder, when browser access and hardware are available. Compare what was recorded before setting up transcription. A selected-tab browser frame is shown in Canvas and Pulse/mini using the same temporary image URL; scope changes and privacy still clear both. The companion sidebar exposes actual controller readiness and direct workspace navigation. No real account sign-in, continuous full-duplex voice, or production acceptance is implied. See [repair and diagnosis](docs/REV19_WORKBENCH_REPAIR.md).

## Rev18 improvements

Optional, owner-configured MCP call path: allow exactly one named local tool, review bounded flat scalar JSON, then confirm the exact staged arguments with a one-use approval expiring in 30 seconds. The server is rediscovered before invocation; only an explicit read-only/non-destructive hint and a supported closed schema are accepted. Results are bounded, unverified text, never sent automatically to any model or saved to the journal. Approval is not restored; stop, privacy, revocation, discard and expiry block reuse. Only a **trusted owner-installed** server may be used: annotations do not prove read-only behavior, subprocess execution is not sandboxed, and cancellation cannot reverse external effects. See [setup and limits](docs/OWNER_LOCAL_INTEGRATION.md#3-local-mcp-discovery-and-optional-reviewed-call) and [repository handoff](docs/REPO_HANDOFF.md). Tested with real local stdio calculator fixtures, not actual provider accounts.

## Rev17 improvements

Three optional real integration boundaries extend the same local staging controller, with no new npm package: explicit bounded browser microphone clips; owner-selected read-only CDP screenshot preview in Pulse and the compact mini screen; and owner-configured local MCP stdio discovery with pinned 2025-11-25 or 2026-07-28 protocol. No continuously listening microphone, actual browser navigation, automatic sign-in, model/tool execution or account access was added in Rev17. All three are disabled or unavailable until the owner enables the relevant local adapter. The included Windows CMD starter launches the existing local workspace, not a native EXE. See [owner setup and acceptance](docs/OWNER_LOCAL_INTEGRATION.md) for exact flags and limitations. Actual WebSocket and subprocess boundaries were verified with fixtures; physical browser/microphone/Windows and actual connected services are not certified.

## Rev16 improvements

An optional owner-configured file-based voice turn now connects to the same Core controller: select a 16 kHz mono PCM16 WAV (0.1 to under 30 seconds), explicitly transcribe with an installed local whisper.cpp decoder, review/correct the result, then explicitly send only the reviewed text to the optional local model. On Windows, a separately configured System.Speech helper can generate a bounded WAV using an installed exact-locale female Hindi, Urdu or Indian English voice. No male/locale fallback, continuous recording, automated model handoff, or automatic playback. One heavy local job (STT, text inference, or TTS) at a time; Stop, mute, revocation, disconnection and restart fence pending work. See [local voice setup and limits](docs/LOCAL_VOICE_TURN.md). Real decoder/model/Windows voice and native playback were unavailable here; fixture subprocess and actual localhost HTTP tests exercise the integration, not speech accuracy or naturalness.

## Rev15 improvements

The default local workspace is unchanged: no model requests. If you already own a trusted offline llama.cpp-compatible server, explicitly launch AYAT with `node virtual/main.mjs --owner-local-inference 8080 ayat-local` and use `/ask <text>` in Core. Only the entered text and fixed system instruction are sent to numeric loopback; one bounded request, no tools, memory, external effects, no default fallback. Response is labelled endpoint text, model identity unverified. See docs/LOCAL_INFERENCE_RECOVERY.md for requirements, limitations and exact startup/Stop behavior. Nexus now exports/imports explicitly selected portable workspace data: notes, goals, artifacts only, checked size/schema/hash, atomic copies, no credentials or automation restore.

## Rev14 improvements

Use the existing Core input for `/help`, `/calc (12+3)*4`, `/find keyword`, `/remind 5 tea`, `/reminders`, and `/status`. Real local arithmetic, literal Unicode memory search and transactional reminders work without an AI model. Reminders appear in the local dashboard when due, not as an OS push or remote notification; global pause/Stop fences them. Canvas App preview renders a safe live text-based document, not an arbitrary browser session. Control exposes actual persisted theme and reduced motion settings. Conditional dashboard polling avoids retransmitting unchanged history. Core also has opt-in mic RMS meter with a 60-second measurement limit and retained English sample playback; browser permission, audio hardware and owner Windows testing are required. See docs/LOCAL_WORKSPACE.md.

## Quick start (Windows PowerShell / Linux)
Use Node.js 24.24.0 or a compatible Node 24 release supporting built-in SQLite. From the extracted folder:
```powershell
node scripts/verify.mjs 5
npm start
```
If npm is unavailable, run `node virtual/main.mjs` instead. The terminal prints a numeric loopback HTTP address, an ephemeral owner fixture token and a read-only fixture token. Open the address in your browser; enter only the printed **fixture token**. Never paste real credentials. The application contains six surfaces: Core, Canvas, Pulse, Radar, Nexus and Control. Load sample data, exercise local virtual chat, create notes/goals/artifacts, simulate connections and device pairing, enable and run fixture workflows, schedule a fixture in ten seconds, approve an exact sample external-write proposal, and observe its actual local SQLite receipt and task state. The mini screen switches layout inside the web UI; it is not a native always-on-top Windows window.

Control offers an owner-only global automation pause; pause blocks manual/scheduled workflow runs and linked dispatch. Disabling an external-write workflow cancels outstanding linked proposals/approvals. Click Stop to fence future fixture dispatch and virtual schedules. Resume is an owner operation in Control. Close the server with Ctrl+C. It stores **local workspace and sample data** in a newly created .ayat-virtual/<session ID> directory (separate journal and fixture-provider SQLite databases). To reopen the same saved virtual session after clean shutdown and obtain new fixture tokens:
```powershell
node virtual/main.mjs --resume <session-id>
```
Do not run two processes for the same session. A session lock is exclusive; after abnormal process termination, manually verify no server owns that session before removing its lock file. Keep this directory private. Do not expose the HTTP port publicly, run the virtual app with admin privileges, or use it as a production service.

## Test -> fix -> retest
```powershell
npm test
node scripts/verify.mjs 5
python catalog/build_ledger.py
```
The runner performs 1–10 bounded cycles, captures each test log in docs/repeat and fails immediately on any test error. It does not autonomously rewrite code. The documented repair cycle requires diagnosis, a focused patch and regression, re-running all tests, then review. No infinite loops. Original Rev13: 49/49. Fresh clean ZIP retest: 49/49 in each of five runs. Rev13.1: 65/65 in each of ten final full runs (650 executions). Sixteen additional regression cases were added; twelve initially failed (nine backend/transport and three UI), then passed after repairs. The original reports and all new evidence are preserved in docs/recheck and docs/repeat. The tests include clean process shutdown/reopen and concurrent same-session denial, separate SQLite fixture-provider commit with simulated loss of journal acknowledgment, explicit virtual schedule tick, HTTP authentication, actual localhost requests, and frontend mock DOM interaction over the actual HTTP server. Chromium binary was unavailable in the test environment; visual layout/accessibility and real Windows/device/model tests remain pending.

## Structure
- src/ and test/: exact isolated foundation, with added candidate virtual-only admission and live-command fence; original foundation tests retained. Existing upstream pin remains in package.json and lockfile but is not installed/started by this virtual app. The historical docs are not evidence of real operation.
- virtual/engine.mjs: one virtual task authority, typed fixture operations and local schedule, journal, exact approval/receipt, note/goal/artifact, simulated connector/device and staged Doctor. Separate dummy provider database never uses external services.
- virtual/full-http.mjs and main.mjs: scoped loopback API and unique isolated session lifecycle.
- virtual/app.html, app.css, app.mjs: six-surface web frontend driven by real fixture backend; source data and controls clearly marked virtual.
- virtual/reference.mjs and previous compact lab files: preserved Rev12 regression reference (not started by npm start). Its old shared transaction fixture is intentionally separate from the new independent-provider fault test.
- catalog/: original 110 requirements, 157 control IDs, 107 backend+frontend acceptance cases, 14 workflow definitions, and exact gate ledger.
- docs/: actual cycle failure/pass outputs, historical foundation docs, and final acceptance disclosure.

## Rev13.1 retest notes
Exact effect details and receipt reconciliation are visible to owner only, private browser fixture state survives a restart, malformed inputs are rejected, UTF-8 requests preserve multilingual text, projection detects conflicting replays, and UI drafts survive background refresh. Run `node scripts/benchmark-fixture.mjs` to repeat the 1,000 synthetic record workload. Results apply only to the local fixture, not an AI model, actual Windows GUI or real provider. A process termination test uses SIGKILL on Linux; native Windows termination semantics still need separate testing.

## Mandatory virtual release gate (Rev13.2)
Run `npm run release:virtual -- 10`, then `npm run release:check`. All 378 named baseline, release-gate, voice, workflow and host-boundary tests are required, with no failures, skips or TODOs. The gate saves source-bound structured evidence and blocks production. See docs/RELEASE_GATE.md. The GitHub workflow is included; run and enforce it in the private repository after publishing. No remote CI pass or branch protection is claimed here.

## Voice and workflow verification (Rev13.3)
Core contains owner-only voice fixture controls with truthful state and journal. A strict PCM16 WAV parser, bounded ephemeral capture clips, energy-based onset/endpoint segmentation, short-alignment echo check, interruption fencing, fixture language handoffs and failure/mute recovery are exercised. The optional `npm run voice:probe` runs local FFmpeg/Flite synthesis and PCM analysis on an English SLT diagnostic sentence, then attempts actual ASR. Exit 2 explicitly means actual speech recognition did not produce a transcript; it is not a full voice pass. No physical microphone/speaker or actual model is opened; all four language transcript paths are labelled fixtures. See docs/VOICE_PIPELINE.md. The recording fixture is a test-only asset; Rev14 permits authenticated owner-triggered local playback.

## Rev13.4 — separate host staging

Run `npm run host:doctor` for real local audio-file and dependency diagnostics, or `npm run host:matrix` for the full 107-case staging register and 14 workflow exercises. Capture, Whisper STT, exact-locale Windows SAPI synthesis and diagnostic playback require explicit owner options and trusted local dependencies. The host doctor exits 2 even after local successes because production remains blocked. All real external integrations and continuous voice remain fenced. See docs/HOST_STAGING.md and docs/HOST_ACCEPTANCE_MATRIX.md.

## Scope and limitations
All 14 workflows were tested as disabled-by-default fixture recipes; no real external effect occurred. Source-based guard candidate denies eight historical wrapper mutations in the virtual-only config, even with a recalculated digest; this is NOT proof that actual OpenClaw effective policy gaps are fixed. Actual runtime startup remains explicitly blocked in this copy. Default replies are deterministic; optional owner-configured local inference and file-based speech are unverified staging routes, not proof of real AI inference or physical audio/video. The original browser takeover is a lease fixture; Rev17 adds optional selected-tab read-only CDP screenshots, with real Chrome runtime unverified here; Radar has no real feed; account/device pairing is fictional. Notes/artifacts are local SQLite fixture records, not general file execution. Sensitive data deletion from SQLite physical storage/backups and end-to-end security are not certified. UI uses authenticated snapshot polling for the small lab, not production transport performance. Native UI, real provider and physical Windows verification are not implemented or certified; production acceptance is still 0/107. The new app must not be merged blindly into the original source or shipped as production. Next project step: actually implement and prove M01 effective policy/healthy Gateway in isolated owner Windows staging, then integrate each real capability with the same contracts, pass its gate, and only then release Main and optimize Lite.

## Rev22 deep retest

No offline conversational LLM is installed or started. See [Rev22 deep retest and limitations](docs/REV22_DEEP_RETEST.md) for the additional voice regressions and release scope.
