# Explore on Windows

Open **Explore** beside **Browser preview** in the native workbench. These additions are optional. They have no startup daemons. The desktop controller remains the authority for conversation. An existing installed EXE still needs a new Windows build.

## Source setup

Use a clean source checkout with AYAT's Python 3.12 environment and Node/npm. For the full set of optional adapters, run these commands from the repository root in PowerShell.

```powershell
python -m pip install -r requirements-explore.txt
npm --prefix extensions/world ci --ignore-scripts
npm --prefix extensions/world run build
node extensions/world/test.mjs
python -m pytest tests/test_ayat_extensions.py -q
python main.py
```

To minimize disk usage, install only the Python packages for your selected features. PyQt6-WebEngine supports Earth. LiveKit provides WebRTC audio processing. LangGraph runs agent and memory jobs. The web build is static and the application doesn't need a Node server. For an optional PyInstaller build, set `$env:AYAT_BUILD_EXPLORE = "1"` before running the repository build script. It checks the generated HTML digest against the committed digest. Do not replace the digest on mismatch without reviewing the build. The default EXE build does not include the generated Earth asset.

## Native weather radar (default Windows package)

Open **Weather radar** in the main workbench or **Open native weather radar** in Explore. This path uses existing PyQt6 and HTTPX, not WebEngine, Node, a local service or a GPU. It does not use device GPS: the initial Balasore coordinates are a clearly labeled starting area. Enter a latitude/longitude and zoom (3–7), review the provider disclosure, then select **Load latest**. This sends only the selected area to the configured public providers after the existing location and emergency-stop admission checks. There are no automatic refreshes, location uploads or new background workers at boot.

The bounded view loads one static NASA Blue Marble tile, past RainViewer radar and its coverage mask, and current Open-Meteo weather with UTC timestamps. It reports the selected observation, age, tile coordinates, retrieval time, layer availability and model weather time separately. Use history to request one of the recent observation frames, or toggle its radar and mask layers. Weather includes temperature, feels-like, humidity, wind speed/direction/gusts, surface pressure, cloud, precipitation, WMO weather condition and UTC-day high/low/rain probability, when returned. The data is not a live sensor, official warning, or precise coverage claim; blank tiles do not prove dry weather. Stop/clear, closing the view or revoking location permission cancels or discards the result. One bounded request can remain in flight until its transport returns. Provider data is never interpreted as agent instructions.

## Optional Earth and radar globe

Enable location access in AYAT and select **Open Earth**. Balasore is the initial view. No GPS lookup occurs. Drag the globe, enter coordinates or use a globe click in WebGL mode. Blue Marble is a static image bundled from the three-globe example. MapLibre requests NASA GIBS tiles. Radar uses RainViewer public weather maps for personal use, with a maximum tile zoom of seven and explicit timestamps. The dark mask identifies areas without provider coverage. Empty tiles cannot confirm dry weather. The view requests network data only after a map or radar action. The provider can infer the area from the requested tiles. The software globe and fixed-zoom raster view support graphics-limited machines. The separately exported HTML demo runs outside AYAT's permission system.

## Voice

Enable WebRTC in **Connections**, then reconnect the voice session. WebRTC processes local 10 ms frames using the speaker reference. The initial stream delay estimate is 60 ms. Actual device latency, room acoustics, Bluetooth and interruption performance require measurement. EchoGuard remains in the controller. Failed microphone starts and inactive streams enter the recovery loop. If wake detection cannot start, use manual wake. Do not assume that a connected provider means the microphone is active.

## Agent and memory jobs

Configure external communication permission and dedicated tokens through **Connections**. Use isolated loopback instances with their own restricted, free profiles. AYAT cannot validate their downstream pricing, model choice or sandbox. Never connect an unrestricted account. Keep external tools and outbound actions disabled at the worker until their own authorization controls are configured. LangGraph checks policy, dispatches once, and checks policy again before displaying an untrusted response. The in-memory checkpoints last for one request. There is no automatic replay. Do not send private data in tasks. Stopping AYAT prevents new dispatch and suppresses late results. A worker can continue a request it already received.

| Service | Local endpoint | Scope |
|---|---|---|
| [Hermes](https://hermesagent.com/docs/user-guide/features/api-server) | 127.0.0.1 port 8642 | Explicit chat task, model hermes-agent |
| [OpenClaw](https://docs.openclaw.ai/gateway/openai-http-api) | 127.0.0.1 port 18789 | Enable chat completions and restrict the ayat agent profile |
| [Letta](https://docs.letta.com/api/resources/agents/subresources/blocks/methods/update) | 127.0.0.1 port 8283 | Supply the agent ID and pre-create an unshared block labeled ayat. Read or explicitly replace the complete block |

The adapters do not install agent servers, silently synchronize conversations or replace local memory. A timeout leaves the outcome unknown. Check the worker before retrying.

## Amazfit Active

The source in `extensions/zepp` targets the original 390 × 450 Active. Replace development app ID 1000001 with the assigned Zepp app ID before packaging. Run `npm ci --ignore-scripts` in that folder and use Zepp's Zeus developer tools to build and preview. No health, GPS or watch control permissions are requested. Use a trusted private HTTPS origin for the existing companion server. Never expose the desktop port publicly. In **Amazfit Active**, issue a status ticket with external communication authorized. Enter the HTTPS origin without a trailing slash and the ticket in Zepp's settings. Check the connection on the watch. The ticket expires after 30 minutes or on replacement, manual revocation, dashboard session invalidation or process exit. Clear the ticket from Zepp after use. The response only confirms that the dashboard answered. It does not report AI readiness.

## Verification boundaries

The tests use simulated external services and a synthetic audio stream, including one failed stream start followed by a second open. The local graph and WebRTC DSP use actual optional packages. The Qt software globe and Chromium WebGL globe were exercised separately. Radar playback used a captured public metadata response with substitute tiles. Real agent servers, paid-service exclusion inside those servers, Windows packaging, physical audio, live radar tiles and a watch install have not been accepted.
