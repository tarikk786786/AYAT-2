# AYAT Rev21 — voice-only installation and optional hands-free conversation

## What this delivers and what it does not
Rev21 uses the existing authoritative staging controller, no extra agent. It adds an
explicitly started, five-minute/eight-turn, half-duplex session, using the actual
browser mic, owner-configured loopback STT, a separately configured trusted text model and exact-locale
Windows female speech. It listens again after successful playback, remembers only
one bounded previous text turn in browser memory, and offers manual interruption.
It is **not** a full-duplex, wake-word, streaming, low-latency acoustic barge-in
implementation. Endpoint detection is an energy heuristic; actual quality, latency,
multilingual switching, noise rejection and naturalness need physical testing.

The hosted design cannot reach the private numeric loopback service, install
Windows voices, or connect a private model. Use the local project URL, not the hosted
preview, for connected conversation. The browser can block automatic audio playback;
in that case the session stops and the manual diagnostics remain available.

## Install on Windows 11 x64 (non-admin)

1. Extract the ZIP. Do not merge over an existing production AYAT. Run
   `Install-AYAT-Voice.cmd`; review the PowerShell script and type INSTALL. Existing
   Windows PowerShell execution policy applies; ask your administrator if blocked,
   don't bypass policy. It installs portable user-local files under
   %LOCALAPPDATA%\AYAT\VoiceRuntime-Rev20, leaving PATH and existing projects alone.
2. Pinned Node.js 24.24.0, whisper.cpp b5454 CPU x64 and multilingual Base STT
   weights only. The STT weight is about 148 MB; the Node and decoder archives add
   their own smaller downloads. Reserve at least 1 GB disk including extraction.
   No text generation LLM, llama.cpp, Qwen, model server, paid API, GPU, Python,
   Ollama, OpenClaw install, or npm install. Windows System.Speech is bundled
   proprietary/free-at-no-extra-charge OS functionality, not an OSS replacement.
   Package SHA256 is pinned for Node/weights; GitHub release ZIPs must expose an
   exact matching publisher SHA256 digest on the fixed release tag. If the
   publisher asset or hash is missing, setup blocks; no guessed mirror,
   unsigned-policy bypass or auto-update. Extracted files are hashed before
   launcher execution. GitHub binary release digests are not Authenticode signatures.
   Reuses the previous voice-runtime cache, never removes previously downloaded LLMs
   or modifies existing external model installations.
3. Setup displays actual enabled female SAPI voices for Hindi India, Urdu India,
   English India. Type VOICES to open Windows Speech settings, or Win+Ctrl+N >
   Add legacy voices > Manage voices > Add voices. Install Hindi and English
   (India) as available. Microsoft lists Kalpana and Heera, respectively;
   Narrator availability does not guarantee System.Speech exposure. Urdu is
   absent from Microsoft's published legacy-voice list; if no exact female ur-IN
   is installed, Urdu speaking stays blocked (no male or Arabic fallback).
   Hindi/Indian English TTS quality is not necessarily human-natural. Hinglish
   recognition uses auto language; output explicitly uses Hindi female locale.
4. Run `Start-AYAT-Voice.cmd`. It checks voice runtime and STT integrity and
   starts only the controller with speech adapters. No model launch, GPU probe,
   model-server port, or model RAM requirement. If a DLL is missing, install the
   official Microsoft VC++ runtime separately; no elevation/security bypass.
5. Open the printed numeric loopback URL, paste the temporary fixture owner
   token, not API keys. Core > Audio device diagnostics > mic meter; record
   and playback a clip; use the reviewed manual STT / exact TTS test to validate
   accuracy, output and speaker. For manual voice choose a locale in the
   synthesis panel. Setup inventories names; the engine chooses the first exact
   enabled female in that locale; it does not expose an individual name picker.
6. Hands-free conversation is disabled until a separately authorized model is configured. This revision does not download or connect an online or offline LLM. The pre-existing explicit owner-only offline text endpoint option is retained for future use, but the voice launcher never enables it. When a trusted model is separately configured, Core > Hands-free local conversation. Select Hindi, Urdu, Hinglish or
   Indian English. Click Start local conversation (consent), allow mic access.
   This authorizes automatic local STT and model text for the bounded session;
   unverified transcripts may be wrong and are not separately approved per turn.
   No tool calls, live account effects, long-term memory or external actions.
   The previous reviewed-file workflow remains available if manual review is desired.
7. Speak, pause, then wait for reply. During playback click Interrupt / speak
   again. Output stops first, microphone reopens. During processing, Interrupt
   instead cancels the session; start explicitly again. Stop, disconnect, viewer,
   mini, page hide, timeout, bad capture, blocked TTS or errors stop and clear
   volatile data. Remote Stop is observed through polling (not instant).
8. Close with Ctrl+C. No model process was started by voice setup.

Check setup without downloading:
`powershell -NoProfile -File .\Setup-AYAT-Voice.ps1 -Action Check`.

## Voice privacy and test gates
Audio capture exists only during the foreground listening turn, no microphone
while the model or speaker is active; the selected model receives text only.
No cloud ASR, provider keys, telemetry from AYAT, recording uploads to an
external service, or persisted speech/text journal. OS/browser/runtime behavior
is not sandboxed or independently audited. If the pre-existing local model adapter is explicitly configured in the future,
its loopback service can be reached by other local processes; use a trusted machine.
No API access or account authorization is implied.

Testing: actual local HTTP + mocked microphone and speaker, fixture decoder and
TTS executable, actual local text transport fixture. Dedicated state-machine tests
cover sequential speech, restart, context, interruption, stop fence, timer,
eight-turn bound, blocked adapter/device/speaker and exact Urdu. This environment
is Linux. The Windows installer, downloads, SAPI inventory, physical sound,
real model responses and real latency have not been executed on the user's PC.
The 107-case production gate stays blocked.

Publisher sources:
- https://nodejs.org/en/blog/release/v24.24.0/
- https://github.com/ggml-org/whisper.cpp/releases/tag/b5454
- https://huggingface.co/ggerganov/whisper.cpp
- https://support.microsoft.com/en-gb/accessibility/windows/narrator/appendix-a-supported-languages-and-voices
