# AYAT Rev18 — owner Windows staging and actual integration boundaries

This is a virtual-only release with three additional local staging interfaces and one optional reviewed MCP tool call. The purpose is to reduce the gap between deterministic fixture tests and a physical owner PC. It is not production OpenClaw, not a native Windows EXE, not a complete account connector, and not a humanlike live speech model.

## Quick start, no external resources

Extract the verified ZIP to a private folder. Use Node.js 24.24.0 or compatible Node 24 with built-in SQLite. No npm install is needed for the local lab; the upstream OpenClaw dependency remains an unstarted foundation pin. Run:

~~~powershell
npm run release:check
npm test
node scripts/host-doctor.mjs
npm start
~~~

The host doctor intentionally exits 2 until production gates are met. Windows users may double-click Start-AYAT.cmd for the same default server. The CMD starter is a convenience source script and was not executed on this Linux host; it is **not** an EXE or automatic startup installation. Open the printed numeric loopback URL. Paste the ephemeral owner fixture token, not account credentials. Do not expose the port, run as admin, or use a shared account environment. Stop with Ctrl+C.

## 1. Microphone clip to reviewed model turn

Rev17 adds a browser Web Audio worklet. Explicitly configure the local STT executable/model (see LOCAL_VOICE_TURN.md), then in Core click Record microphone clip. Browser permission is requested only then. Echo cancellation, noise suppression and AGC constraints are requested from the browser, not independently verified. The worklet sends batches of mono samples to its own browser main thread and outputs digital silence (no microphone loopback). It never opens the microphone by itself or transmits audio. Main thread captures a maximum of 15 seconds, uses a simple energy endpoint after audible energy and 0.9 seconds of quiet, and converts the sample rate to mono PCM16 16 kHz WAV using area averaging or interpolation. Permission denial, short/silent clips, unsupported rate, device loss, malformed data, cancellation and late callbacks fail closed. The last sub-1024-sample worklet batch may be omitted during finish. Browser scheduling/OS device behavior and input quality must be physically tested.

Click Finish recording to stop sooner, or wait for the energy endpoint/time limit. A valid clip stays in browser memory as a WAV. It is not automatically sent to STT. Click Transcribe selected WAV for the existing authenticated file-STT route, review/correct the unverified transcript and explicitly send reviewed text to an independently configured local model. Speak only the selected output text with an explicitly configured exact-locale Windows female SAPI voice. This is a **half-duplex, user-reviewed** turn, not real-time full duplex interruption handling, wake word, semantic VAD/AEC, continuous microphone, guaranteed Indian accent, or natural multilingual speech. All earlier synthetic voice scenarios remain individually labelled fixtures. Capture stops/clears on local Stop, discard, device loss, switching workspaces/scope, Mini screen and page hiding. Browser remote Stop/mute is observed through polling, not an instantaneous hardware-level control.

Example (replace all placeholder paths with owner-verified local installations and model alias):
~~~powershell
node virtual/main.mjs --owner-local-stt "C:\AI\whisper\whisper-cli.exe" "C:\AI\whisper\ggml-base.bin" --owner-local-inference 8080 ayat-local --owner-windows-tts "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
~~~
No download or inference server startup occurs automatically. The Windows SAPI adapter is optional OS-provided proprietary functionality, not a new paid or open-source voice model. The exact female voice may be unavailable; do not force a male fallback. See LOCAL_VOICE_TURN.md and HOST_STAGING.md.

## 2. Read-only selected-tab browser preview

This route requires a separately owned, already-running trusted Chrome-compatible debugging browser and an explicitly selected page target ID. Never use an existing signed-in everyday browser profile. Debugging endpoints are powerful and can expose sensitive data to other local processes. AYAT's narrow screenshot-only interface is not an OS-level restriction on DevTools. Keep CDP loopback-only; no LAN forwarding, no public port, no credentials in the profile. Close the isolated debug browser when done. Chrome's official security guidance requires a non-default user data directory for remote debugging.

Example (use the correct executable path; this starts a separate fresh local browser profile, not the default profile):
~~~powershell
& "$env:ProgramFiles\Google\Chrome\Application\chrome.exe" --remote-debugging-address=127.0.0.1 --remote-debugging-port=9222 "--user-data-dir=$env:LOCALAPPDATA\AYAT-Preview-Only" about:blank
~~~

In a separate PowerShell, inspect the owner-created local page targets manually:
~~~powershell
Invoke-RestMethod http://127.0.0.1:9222/json/list | Select-Object id,type,title
~~~
Select exactly one non-sensitive page target that you opened intentionally. Replace OWNER_TAB with its ID:
~~~powershell
node virtual/main.mjs --owner-browser-preview 9222 OWNER_TAB
~~~

In Canvas → Browser click Take control to request a 30-second lease, then Start browser preview. Frames appear inside Pulse and remain visible in Mini screen until the lease expires or you stop preview. The fixed CDP adapter only sends Page.getLayoutMetrics and Page.captureScreenshot to numeric local WebSocket /devtools/page/<explicit target>. It captures the top-left area of the current visual viewport, up to 960×540 CSS pixels, JPEG quality 60, no beyond-viewport capture. Output bounds 512 KiB and 1920×1080 decoded header dimensions; actual browser may reject parameters or return a larger image, which fails closed. Application byte limits are checked after the WebSocket transport receives the message, not a hard process memory cap. Preview uses one frame request at a time and a minimum 750 ms server interval; frontend requests the next frame after 1 second. This is not video streaming, remote desktop, native always-on-top overlay, actual browser navigation, input automation or sign-in. Images and target contents are not put in SQLite; one coarse successful-frame event per lease is emitted. Browser object URLs are removed on privacy/lease change, Stop, disconnect, scope/navigation or hide. Mini screen retains the explicitly running read-only preview within the valid lease, with Stop available. To sign in or view anything private, **stop the preview and close the debug session first**; the simulated Private sign-in mode is an additional fence, not an authentication feature. Browser screenshots already delivered cannot be recalled; no secure-erasure guarantee.

## 3. Local MCP discovery and optional reviewed call
The owner provides a trusted absolute local executable and an independently installed local entry script, not npx, remote URL or auto-install. Explicit chosen protocol: legacy 2025-11-25 (initialize, notifications/initialized, then tools/list) or 2026-07-28 (stateless server/discover and tools/list, request _meta). No automatic downgrade. By default, fixed discovery-only methods, no invocation. Rev18 adds an explicitly enabled one-tool path described below. No resources/read, sampling, elicitation, account sign-in or credential transfer. The child process runs with restricted inherited environment, no shell and bounded stdio (128 KiB total, 64 KiB per line, 32 KiB stderr, maximum three pages and 50 valid unique tool names, deadline 8 seconds). Trusted server executable may independently access resources or network; this is not an OS sandbox. Do not configure unknown software. No tool arguments or descriptions sent to any model; frontend lists names only as inert text. Tool discovery does not establish real account authorization and is not proof that the tools are safe or work.

Example for an existing local server entry script:
~~~powershell
node virtual/main.mjs --owner-mcp "C:\Program Files\nodejs\node.exe" "C:\AI\my-approved-mcp\server.mjs" 2026-07-28
~~~
In Canvas → API / MCP click Discover local MCP tools. Names are ephemeral in the current owner view, not persisted in journal or visible to viewer. A test-only server exists under tests/fixtures/mcp-discovery-server.mjs for a local protocol exercise; its names are intentionally fictional. Real Gmail/WhatsApp/Instagram/GitHub/calendar OAuth and general/model-driven tool execution remain disabled pending provider authorization and effective production policy. No unofficial login, cookies or browser credential material imported. These adapters are local opt-in launch options and never restored automatically; combine flags with the voice options in one launch rather than starting another controller.

### Optional one-time read-only tool invocation (Rev18)

For a local server you have independently audited and trust, add **one** exact tool name to the existing launch options:

~~~powershell
node virtual/main.mjs --owner-mcp "C:\Program Files\nodejs\node.exe" "C:\AI\my-approved-mcp\server.mjs" 2026-07-28 --owner-mcp-readonly-tool my.readonly.tool
~~~

In Canvas → API / MCP, enter a flat JSON argument object, click Review read-only call, inspect the exact tool and arguments, then click Confirm exact read-only call within 30 seconds. An approval is bound to the owner principal, session epoch, exact hash and immutable arguments. It is consumed before execution, cannot be replayed, is not restored on restart, and can be discarded. Stop and privacy mode revoke it; token revocation and client cancellation fence active work. Do not put credentials or sensitive data in arguments. The UI clears its result on navigation/scope change and the result is not put into the journal or any model. Metadata-only event states may remain. A separate trusted local test server at tests/fixtures/mcp-readonly-server.mjs provides fixture.sum with arguments {"a":7,"b":8}; the expected result is 15.

The client rediscovers the tool and requires explicit readOnlyHint=true, destructiveHint=false, a closed object schema with bounded string/number/integer/boolean arguments, and only a bounded text result. Unsupported schemas and error/partial results fail closed. **This is not an OS sandbox, proof of read-only behavior or a guarantee of no external effects.** A configured binary/script can access the filesystem and network independently; do not use unknown servers or real provider write tools. If a timeout, cancellation, disconnect or invalid reply occurs after dispatch, the outcome is unknown. No automatic retries, rollback promise, or production certification.

## 4. Actual Windows acceptance sequence (not executed here)

Follow the existing 107-case host matrix and record evidence of each actual test independently:
1. Verify executable/model hashes and versions, licenses, owner Windows hardware and available free disk/RAM. Run host doctor and address blockers without modifying production.
2. Test physical mic consent/deny, unplug, noisy room, silence, speaker echo, BT headset, language code-switching, actual transcription quality; compare reference text, human judge required. Confirm no upload before explicit Transcribe. Verify actual exact female locale and human listening quality, not just file metadata. Measure latency, CPU and memory. True continuous full-duplex/interrupt/wake engine is NOT delivered by this revision.
3. Test isolated Chrome debugging tab, preview lease, resizing, Mini, disconnection, failed decode, scope/privacy and actual pixels. No private profile or sign-in. Then separately validate native desktop/browser control implementation before enabling such a capability.
4. Exercise owned actual MCP server with each supported version, first discovery only, then one audited read-only tool if appropriate. Implement authorized per-provider OAuth, token storage/rotation, account read scopes, exact approvals, provider receipts, rate limits and revocation before general production calls or account writes. No credentials used here.
5. Run real isolated OpenClaw Gateway healthy-policy checks from foundation acceptance; do not bypass the virtual-only release gate. Real assistant persona/control loop, safe actual tools, camera, phone/TV, actual browser actions, recurring self-upgrade and native EXE remain separate production gates. Do not mark a test PASS based solely on fixture protocol compatibility.
6. Only after actual physical and service acceptance, run a signed/verified Windows packaging workflow, fresh install/uninstall, restart, shortcut, startup (owner opt-in), rollback, and extended soak. No Windows native binary built in this workspace.

Virtual verification: run `npm run release:virtual -- 10`, `npm run release:check`, `npm test`; repeat local synthetic PCM microbenchmark `node scripts/benchmark-rev17.mjs`. Tests use Node subprocesses, real local HTTP/WebSocket transports, mock DOM and mock hardware, not genuine Chrome or actual microphone/connected services. All 107 production cases remain uncertified. No paid service or additional npm package added.

## Reference documentation
- MDN AudioWorklet: https://developer.mozilla.org/en-US/docs/Web/API/AudioWorklet
- CDP Page screenshot protocol: https://chromedevtools.github.io/devtools-protocol/tot/Page/
- Chrome isolated debugging profile guidance: https://developer.chrome.com/blog/remote-debugging-port
- MCP current transport: https://modelcontextprotocol.io/specification/2026-07-28/basic/transports
- MCP version change: https://modelcontextprotocol.io/specification/2026-07-28/changelog
- MCP current tools: https://modelcontextprotocol.io/specification/2026-07-28/server/tools
