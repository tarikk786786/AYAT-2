# AYAT Main Edition — functionality before optimization

## Non-negotiable architecture
One OpenClaw Gateway is authoritative. Reuse its native ability where possible; integrate each specialized tool behind a replaceable capability adapter. A model provider is not a second controller. Every proposed tool must be license-checked and tested; free means no automatic paid API/hosting, not unlimited free quotas. Do not download model weights or enable sensors without approval. Every user-facing status is derived from real health/permission state, never mocked.

## Stage 1 — core foundation (this release)
Real pinned OpenClaw package, isolated config, initial identity and instruction skills, CLI, official Control UI, configuration validation, tests. Finish by choosing an authorized model, confirming healthy Gateway and real multi-turn conversations in all preferred languages. On a Windows machine restart the Gateway and verify continuity. Only then advance.

## Stage 2 — memory, productive intelligence, research and tools
- Native OpenClaw SQLite memory and local files first; use MemOS if tested recall improvement justifies it. No duplicate authoritative stores.
- OpenClaw goals, learning exercises, TS-FSRS scheduling and ActivityWatch optional activity metrics.
- OpenClaw web tools, SearXNG, Trafilatura and academic APIs; GPT Researcher only where needed within authorized budgets.
- MCP tool discovery, browser login handoff, filesystem and Windows automation; use owner approval before write, execution, sharing or posting.
- Implement concrete typed capability manifests: id, version, input/output schema, permission scopes, dependencies, health probe, cancellation and error states, resource metrics and acceptance tests.
- Validate source citations, note persistence, goal progress, correct approval failures and recovery after interruption.

## Stage 3 — real voice, vision, physical devices and connections
- OpenClaw Talk, WebRTC echo cancellation, Silero VAD and barge-in. Evaluate approved speech providers and local Whisper.cpp, Kokoro plus Indic voice candidates.
- Test real natural Hindi/Urdu/Hinglish/English speech and female voice quality with Tarik, including noisy rooms, interruption and language switches. Do not substitute robotic or male voice and call it accepted.
- Optional OpenCV/MediaPipe and small vision-language model; consent, explicit mic/camera indicators, no recording by default, bounded processing of private images. Screen reading via native accessibility and OCR.
- Smartwatch: Wear OS Android companion; ordinary watches through supported Gadgetbridge integrations and authorized bridge; exact-model testing. Room: Home Assistant, MQTT, ESPHome and mmWave/door sensors; personalized greetings based on consent and credible identity events, with cooldown.
- Connect WhatsApp, mail, calendars and other permitted applications through real provider authentication. Verify login, send/draft permissions, dedupe, revocation and recovery. Calling requires compatible authorized APIs or device support.
- Build Windows control center for permissions, model selection, settings, connector onboarding, logs, learning, device status, memory, research, conversation and diagnostics. UI must expose unavailable states honestly.
- Phone paired access and TV workspace; explicitly authorized remote access only. No promise of full operation while the host is off without another powered host.

## Stage 4 — automation, offline operation, protection and maintenance
- OpenClaw standing orders/automations: approvals, scopes, quiet periods, durable checkpoints, bounded retries, idempotency, alerts and escalation. Validate recovery after crash and duplicate events.
- Offline pack: llama.cpp with a compact quantized model for limited conversation, multilingual STT/TTS, local memory, local tool commands and bounded visual inference. Never claim offline feature parity with cloud models or internet research.
- Owner-signed release manifests, OS access control, least privilege, explicit approvals, secrets isolation, device revocation and audit trail. A local administrator can modify local files; protection is not absolute.
- Improvement pipeline: research candidates, assess license/provenance, create isolated patch, run full suite, report before/after, require owner approval and verify signature before production install; rollback and recovery built separately.
- Protect against prompt injection and untrusted connector results; require independent enforcement rather than relying on persona instructions.

## Stage 5 — complete Main Edition acceptance release
Every capability in capabilities.json must have real evidence or a user-approved scope exception. Record:
- Start, stop, restart; single-brain behavior, model selection and multi-turn continuity.
- Real voice all four language modes and physical camera/audio tests.
- Real connected channels, device actions, tools, memory search and persistence, productivity/learning tests.
- Offline fallback with network removed; authorized local commands and no surprise costs.
- Permission-denied negative tests, signed release verification, backup restore and safe update rollback.
- Windows installer/startup and control center tests; paired phone/watch/TV tests on actual hardware.
- Idle/active working set, private bytes, CPU/GPU, disk footprint, first-start time, response latency; use measured baseline, not budget guesses.
- No feature declared complete based on templates, mock results, or only a successful static check.
Tag the approved release `main-v1.0.0` only after acceptance. Preserve Git history and reproducible lockfiles. The user has not approved the tag yet.

## Stage 6 — Lightweight Edition (not started)
Create branch `lightweight` from the accepted Main Edition. Reuse capability contracts and the identical acceptance suite. Optimize the largest measured costs first: Rust/NAPI-RS native modules, C++/ONNX/llama.cpp inference, selective WASM plugins, runtime pooling and on-demand execution, shared dependencies, SQLite and incremental storage, hardware acceleration, native or Tauri UI where appropriate. Do not rewrite OpenClaw merely to meet a size target. Preserve feature parity; explain explicit limitations and obtain owner approval before removing anything. Compare actual baseline and optimized results in a report before deployment.
