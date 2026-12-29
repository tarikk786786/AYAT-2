# Rev13.4 — Real host staging without production promotion

The virtual assistant is unchanged in its fundamental safety boundary. The new optional **host doctor** is a separate diagnostic process, not a second AI brain. It never starts OpenClaw, sends a model request, connects accounts, runs autonomous jobs, or feeds personal voice recordings to the virtual controller. The pinned OpenClaw package remains uninstalled/unstarted here. The actual host is Linux, not Tarik's Windows PC.

## Install nothing automatically

Use existing trusted Node 24.24+, Python 3 for the release gate, and your own trusted FFmpeg/ffplay build if available. No dependencies, voice packs, binary/model weights or services are installed by this pack. The FFmpeg build must support the relevant local filters/devices. For local STT supply a vetted whisper.cpp executable and licensed multilingual model (not an English-only model), with total file size up to 1 GiB; review license, origin/hash, memory/time and platform. CPU-only and 2 threads are requested, but file size/thread count do not establish actual resource consumption. No paid API, Ollama, or model download. Local programs run as your logged-in user; this is process argument/time/output bounding, NOT a sandbox against malicious executables, drivers, parsers or descendants. Do not supply unknown binaries, media or weights, or run as admin.

## 1. Verify prior virtual application

From the extracted project directory:
```powershell
npm run release:virtual -- 10
npm run release:check
npm start
```
Virtual UI is a loopback browser prototype; no native preview browser, live capture, real WebView or Windows shell yet. Never input real login credentials in virtual UI. All 14 automation workflows remain fixtures and disabled by default. The gate requires every named case; it cannot authorize production.

## 2. Local audio-file doctor

```powershell
npm run host:doctor
npm run host:doctor -- --wav "C:\\Tests\\consented-sentence.wav"
```

Default uses the included synthetic English diagnostic WAV; capture and playback are NOT started. The report tests FFmpeg/ffplay presence, normalization to 16k mono PCM16, RMS, clipping, simple energy segments, local FFmpeg PocketSphinx ASR and English Flite speech-file synthesis. Silence is blocked before recognition; a 30-second limit hit is conservatively rejected as potentially truncated. The maximum input WAV size is 16 MiB; not all WAV encodings are supported. Energy does not prove speech and is not a trained VAD. Files are temporary, removed in a normal finally block; no secure erase, no crash-proof cleanup and no protection from privileged processes. No raw transcript or raw audio is included in the host report. Use only synthetic or explicitly consented material, and close/review the test before using any private material.

## 3. Actual file STT (requires owner-installed binary and model)

Record the correct reference phrase into a short WAV, or omit --reference-phrase if it is a different phrase. Specify locale and the existing approved binary/weight path:
```powershell
npm run host:doctor -- --wav "C:\\Tests\\hindi.wav" --whisper-bin "C:\\Tools\\whisper-cli.exe" --model "C:\\Models\\multilingual.bin" --language hi-IN --reference-phrase
```
Languages: hi-IN -> hi; ur-IN -> ur; hinglish -> auto (auto-detect does not guarantee code-switching); en-IN -> en. CPU-only, two threads, no translation, no temperature fallback, suppress non-speech tokens. A real transcript is counted but not displayed or retained in the report; WER comparison is optional and limited to the following exact phrases. Higher WER may reflect transliteration/script, not merely semantic error. A transcript is never a certification.
- Hindi: नमस्ते तारिक, आज का कार्यक्रम बताओ।
- Urdu: السلام علیکم طارق، آج کا منصوبہ بتاؤ۔
- Hinglish: Ayat, aaj ka plan kya hai?
- English: Hello Tarik, this is a local voice test.

## 4. Physical microphone and voice audition on Windows (not executed here)
List existing DirectShow capture devices locally (the device-list command may return nonzero after printing; it is not a capture pass):
```powershell
ffmpeg -list_devices true -f dshow -i dummy
npm run host:doctor -- --capture-device "YOUR EXACT MICROPHONE NAME" --consent-mic --seconds 5 --language hi-IN
```
Optional `--whisper-bin` and `--model` can be supplied to the same invocation. This capture is explicitly consented, one-shot 1–15 seconds; not continuous listen, true wake word, streaming speech recognition, AEC or realtime interruption. Test in a private space, never capture other people without consent. It writes a temporary WAV. If capture fails, downstream speech recognition is blocked. No camera or background microphone access.

Check installed Windows System.Speech voices and synthesize only exact female locale:
```powershell
npm run host:doctor -- --sapi --language hi-IN
npm run host:doctor -- --sapi --language ur-IN
npm run host:doctor -- --sapi --language en-IN
```
Add `--play-sapi` to explicitly request playback of the **diagnostic phrase only** through ffplay. Volume is the OS setting; lower it beforehand. Exact locale/gender metadata alone does not establish accent, quality, emotion or actual heard sound. If no enabled exact female voice exists, the test blocks; no male or wrong-locale fallback. Hinglish has no supported exact SAPI locale and is blocked rather than faked. Windows PowerShell 5/System.Speech and ffplay not tested physically here. Execution policy remains intact. A missing Windows female voice may require a separate compatible approved offline multilingual voice model; do not automatically install or claim one exists.

## 5. Optional read-only loopback diagnostic
```powershell
npm run host:doctor -- --gateway-health http://127.0.0.1:18789/health
```
Use only your explicitly approved local endpoint. This performs a direct GET on the specified numeric loopback port/path; rejects redirects, bounds body and time, supplies no auth, stores no body, and makes no other network call by design. It can report HTTP reachable only, not that it is OpenClaw, healthy, authorized, correctly configured, model-ready or safe for effects. No network request by default.

## 6. Physical voice acceptance targets (proposed, not measured)
Use a consenting owner and a fixed held-out corpus: at least 30 utterances per language across quiet room, fans, Bluetooth and code-switching. Record reference and model metadata, raw WER and human semantic correctness (redact content), cold/warm time-to-first-audio p50/p95, utterance ending, acoustic barge-in to audible silence, response cancellation epoch, echo false interruptions, false wake/false dismissal. Suggested starting goals: WER <= 20% clean speech per language (owner-approved script normalization), no stale audio after mute/stop, p95 audible interruption <= 250 ms and p95 first audible response <= 2 seconds on eligible route, 10-minute wake false-trigger exercise, 30-minute mixed interaction and 8/24h soak. These are engineering targets, not measured values or promises; tune for owner hardware. Include multi-talker privacy, device unplug/replug, offline and exhausted route, failing model/TTS and reboot. Compare CPU/RAM/disk process tree and foreground voice under UI, research, camera and automation loads; use adaptive degradation rather than hiding health or dropping required privacy. Owner auditions all supported languages and can reject robotic/wrong voice; never claim religious identity from voice metadata.

## 7. Every other phase, feature, workflow and frontend control
```powershell
npm run host:matrix
npm run host:matrix -- --json
```
The generated docs/HOST_ACCEPTANCE_MATRIX.md and .json preserve 107 exact acceptance criteria, the M00–M11/L01 dependency graph, and all 14 named workflows with trigger, scope, approval, receipt, negative and disable tests. They are a staging register with shared phase procedures, not 107 live tests. Follow order: proof of one authoritative runtime and effective policy before live model, voice/UI, memory, tools/MCP, accounts/browser/workflows, awareness, devices, phone/calls, evolution and shipping. Each must have real evidence and real negative tests before promotion. Use disposable approved accounts/targets and do not publish, message, actuate devices or deploy without exact user approval and readback. Stop new effects on permission loss. Do not replay unknown external effects. Never use this virtual build as the real gateway, overwrite original source, or enable unattended self-upgrade.

**Exit codes:** host doctor 2 means report generated but production remains blocked, even if local diagnostics succeeded; 1 means invalid options/input or probe exception. Virtual release check 0 means the source-bound virtual gate verified only. No physical 107-case certification is issued by any command.

References (tool interfaces, not proof of availability):
- whisper.cpp CLI: https://github.com/ggml-org/whisper.cpp/blob/master/examples/cli/README.md
- FFmpeg DirectShow: https://ffmpeg.org/ffmpeg-devices.html
- Windows voice selection: https://learn.microsoft.com/en-us/dotnet/api/system.speech.synthesis.speechsynthesizer.selectvoice
