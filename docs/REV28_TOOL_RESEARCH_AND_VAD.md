# Rev28 — Lightweight visual core and speech-only modernization
Reviewed 2026-12-29. Staging candidate, not production acceptance. Maintain a single local controller and existing six surfaces, live browser preview, event feed (Now, Past, Upcoming, Trending, Updates, Required, Automation, Logs, System), local memory, connectors/approval workflows, and existing interfaces. Do not replace tested features with a new framework.

## Research and actual selection

| Component | Selected candidate / decision | Why |
|---|---|---|
| Runtime | Keep Node 24.24.0 LTS | Already pinned and lightweight. Includes SQLite, native HTTP and test runner. No redundant application runtime. |
| Recognition | Upgrade CPU Whisper.cpp to publisher b5907/v1.9.6 | Existing C++ speech path; no Python runtime or conversational LLM. Existing multilingual base model remains. |
| Decoder voice activity detection | Silero VAD GGML 6.2.0 | Exactly compatible model format published for Whisper. 885,098 bytes; MIT. Newer standalone v6.3 is not automatically compatible. |
| Animation | CSS-only orbital intelligence reactor with real state and input-level binding | Static gradients, transform/opacity-only bounded animation; no extra assets, JS frame loop, WebGL dependency or GPU-specific failure mode. Off/stopped/compact/reduced-motion static. Speaker playback state is not a measured audio waveform. |
| 3D growth path | Three.js/WebGL or Rive Canvas Lite, feature-gated | Real 3D/complex character art is a future benchmark option; neither is necessary for current small-screen core. Avoid second renderer until actual Windows FPS/RAM evidence. |
| Online model routing | Keep separate optional OmniRoute 3.8.56 | Explicit owner setup with legitimate free-eligible routes only; do not download an offline chat model or start additional brain. |
| Browser testing | Playwright 1.66.1 (dev-only) + CDP | Latest test package installed in isolated review environment. Official Playwright browser CDN was blocked, so verified npm registry integrity of development-only @sparticuz/chromium 158.0.1 and ran actual Chromium 158.0.8127.0 through the existing CDP probe. No browser package included in AYAT. |
| MCP diagnostics | MCP Inspector 2.21.0 (dev-only candidate) | Inspect handshake/schema/read-only actions after owner explicitly connects a test server. No second tool controller. Do not bundle without runtime test and license review. |
| Speech output | Keep exact Windows female locale selection | sherpa-onnx is a viable optional native TTS/ASR/KWS extension, but the identified Urdu voice is not confirmed female; reviewed Hindi dataset has noncommercial terms. No model added without exact-language voice identity, source license and physical audition. IndicF5 is not a complete Hindi/Urdu/English solution. |
| Live endpointing | Evaluate self-hosted browser Silero ONNX/VAD-web separately | Current new VAD operates on submitted clips, not streaming capture. Preserve existing local energy gate and half-duplex loop; validate quiet speech, overlap, code-switching, echo and actual interruption before replacing. |

## Actual behavior and evidence

- Pinned verified publisher Windows CPU ZIP b5907, SHA-256 `ecca07b277d943e9b9f4712856a144b857271a6b333104e511e1988e80db582b`. Per-file hashes recomputed from that archive; the package verifies every runtime member and retains only the existing STT weight plus one declared VAD weight and notices.
- Silero model SHA-256 `2aa269b785eeb53a82983a20501ddf7c1d9c48e33ab63a41391ac6c9f7fb6987`. Exact MIT notice included. No offline conversational LLM. Developer test browser/runtime not included.
- Actual Linux b5907 through AYAT HTTP: same 5.9 s retained synthetic English recording with and without VAD, 15 reference words, 15 recognized, 1 edit, normalized WER 0.07 (the name Tarik is misspelled). Single-run elapsed without VAD 3,618 ms, with VAD 2,826 ms; not a statistical benchmark or demonstrated speed guarantee. Linux direct decoder reported one speech segment, 3.2% fewer samples; actual network-free host doctor with VAD also observed WER 0.07. This is not real Hindi/Urdu/Hinglish speaker accuracy.
- The previous diagnostic compared audio with an unrelated shorter test sentence. The shared retained fixture reference is now used by generation, doctor, HTTP probe and Windows Check. The other locale-specific reference phrases are unchanged. The previous 1.25 WER was an invalid comparison, not a baseline for improvement.
- Explicit owner-selected `--owner-local-vad <absolute file.bin>` is validated, optional for manual launches, required in the verified new normal Windows bundle, never exposed to viewer and not used in text-only mode. Existing cancellation, consent, 30-second limit, bounded process and no inference on file-review are preserved.
- Reactor has honest disconnected/stopped/ready/listening/processing/speaking states, input RMS quantization (0–5), no invented microphone or speaker telemetry. Screen-reader visible label remains, decoration is hidden from assistive technology.
- Actual Chromium test using the upgraded Linux Whisper decoder (initial run without VAD): 1440×900 desktop composer visible, 390×844 narrow view without horizontal overflow, 960×540 live local browser image in both workspace and Pulse, cleared upon disconnect, zero page exceptions. File-backed microphone meter/mute, recording, playback, consented STT, two complete conversation turns, manual interruption and automatic relisten succeeded. Conversation model and TTS are local fixtures, not real online provider or Windows female output.
- Physical Windows startup, exact female language inventory/audition, real STT with varied speakers, live acoustic interruption, native GPU/CPU resource benchmarks, external provider and account authentication, phone, camera, television and automation effects are still unverified. No guarantee of errorlessness or universal capabilities.

## Future upgrades: qualify, don't blindly install

1. Collect a baseline on the target Windows PC (startup, app/decoder RSS, CPU, GPU frame stability, VRAM, input latency, WER by language, speaker selection, end-to-end turn duration).
2. Test an isolated branch with the same named acceptance inventory. Run licensed local dependency/artifact checks, tests with synthetic files, then physical device and explicit account sandbox probes. Compare old/new results against the target budget; do not accept a worse regression just for a new release tag.
3. Preserve one controller, loopback/private defaults, explicit scope and approvals. Add capabilities via replaceable adapters with capability/health states, no secret in logs. Phone/TV/camera need independent consent, not dormant unrestricted surveillance.
4. Keep the browser workbench as the rendering fallback. A full genuine 3D shader or particle mode must be optional (and disable on low-power/reduced-motion), demonstrate no voice latency regression, and expose real state instead of fake waveforms.
5. Keep versioned installations, report failures and rollback, require owner approval before adding providers, downloading model weights, upgrading, restarting or operating accounts. Never self-modify running source or auto-apply untrusted tool suggestions.

## Publisher documentation
- https://github.com/ggml-org/whisper.cpp/releases/tag/b5907
- https://huggingface.co/ggml-org/whisper-vad
- https://github.com/snakers4/silero-vad/releases
- https://nodejs.org/en/download/releases
- https://github.com/ggml-org/whisper.cpp
- https://developer.mozilla.org/en-US/docs/Learn_web_development/Extensions/Performance/CSS
- https://github.com/mrdoob/three.js/releases
- https://rive.app/docs/runtimes/choose-a-renderer/overview
- https://github.com/microsoft/playwright/releases
- https://github.com/modelcontextprotocol/inspector/releases
- https://github.com/k2-fsa/sherpa-onnx
- OmniRoute publisher executable and notices: exact URLs in installer/router-pins.json
- https://github.com/ricky0123/vad
- https://github.com/ai4bharat/IndicF5
