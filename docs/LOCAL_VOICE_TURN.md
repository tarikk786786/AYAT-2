# Rev16 — reviewed audio-file speech turn (owner-only staging)

## What changes

One existing controller, two new owner-only routes. No new autonomous agent, provider, cloud service, data collection, auto-install, or production permission. Default remains disabled.

1. Owner selects a local 16 kHz mono signed PCM16 RIFF WAV under 30 seconds (no raw microphone capture by this feature). The UI shows selection without uploading it.
2. Click **Transcribe selected WAV**. Browser sends binary audio, explicit consent, chosen language, one request ID, owner token to the numeric loopback service. Supported locales: Hindi (hi-IN), Urdu (ur-IN), Hinglish (Whisper auto language), Indian English (en-IN). Audio energy check is only a diagnostic, not speech detection or confidence.
3. Server validates and rewrites normalized PCM; stores it in an OS temporary directory for the duration of a local decoder job. The decoder starts with a fixed command argument list; two threads, CPU-only, no temperature fallback. No shell, inherited service credentials, automatic network request, tool dispatch, or model invocation by AYAT.
4. The transcript is returned to the owner alone as unverified plaintext. Edit it locally; click **Send reviewed text to local model** only if an independently trusted local text endpoint is enabled. No transcript automatically transfers. The text endpoint sees only the edited text and fixed system instruction, not WAV, notes or conversation history. It is not a dialogue memory engine.
5. Optional Windows **Local female speech**: use current reply (if 500 characters or fewer) or independently enter short text, choose exact installed locale, explicitly click **Speak selected text**. The controller invokes a fixed local SAPI helper. It refuses missing/wrong locale or gender, no male fallback, no automatic Hinglish voice. It checks the generated WAV and exact selected-voice metadata; browser attempts explicit playback. Actual intelligibility, naturalness, accent, identity and audible playback remain unverified. Windows voice installation/access depends on the machine.

## Launch (Windows PowerShell)

Use owned, trusted, already-installed binaries. Example paths are placeholders; replace them. Review each tool, version and license before use; no downloads or service is started by this package.

~~~powershell
node virtual/main.mjs --owner-local-stt "C:\AI\whisper\whisper-cli.exe" "C:\AI\whisper\ggml-base.bin"
~~~

Choose a multilingual Whisper model, not an English-only model, for Hindi, Urdu and mixed input. CPU performance and recognition quality depend on the model and PC. AYAT does not verify weight identity or model language support. For local inference and optional Windows SAPI combine the flags:

~~~powershell
node virtual/main.mjs --owner-local-stt "C:\AI\whisper\whisper-cli.exe" "C:\AI\whisper\ggml-base.bin" --owner-local-inference 8080 ayat-local --owner-windows-tts "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
~~~

The local inference server must already be listening on the specified loopback port and configured for the alias you supply. The launcher does not start it. The Windows flag is rejected on Linux. Existing PowerShell execution policy applies; this project does not bypass it automatically. Check installed voices via `npm run host:doctor -- --sapi --language hi-IN` (see HOST_STAGING.md); if an exact female voice is not available, keep synthesis disabled or install an authorized voice for that exact locale. SAPI may sound robotic; this is a bounded fallback staging implementation, not evidence of natural multilingual voice.

To convert an owner-selected audio file using your own existing FFmpeg, then verify duration before selecting:

~~~powershell
ffmpeg -nostdin -i "my-input.wav" -ar 16000 -ac 1 -c:a pcm_s16le -n "my-input-16k.wav"
~~~

No truncation is done by this route; recordings at or above 30 seconds and invalid encodings are rejected. Select a short recording. Audio not matching these explicit constraints cannot enter the decoder. The sample WAV from fixtures is an English diagnostic, not a recording of the owner.

Start with no flags to run the virtual workspace and tests. To resume a workspace, use `--resume <session ID>`, supplying any desired owner speech options again. Neither speech authorization nor model authorization persists.

## Boundary and cancellation

- Raw binary upload limit 964,096 bytes, upload deadline 10 seconds, PCM maximum strictly under 30 seconds. Transcript max 1,000 characters; decode process deadline 120 seconds, combined stdout/stderr budget 1 MiB. Text synthesis max 500 characters, process deadline 30 seconds, WAV maximum under 30 seconds. Silence, malformed RIFF, empty/invalid UTF-8 transcript, wrong response metadata, missing output, subprocess failures, timed out execution or cancellation all fail closed.
- The API uses owner authentication, exact loopback Host and same-origin checking. No caller-supplied executable, resource path or arbitrary command. No default external network route. Request IDs are one-shot within the session; no automatic retry. All three heavy actions share a single controller compute slot.
- Temporary files are cleaned in normal completion and handled failure/cancellation. This is not secure erase and is not crash-proof. Abrupt host termination may leave OS temporary files. Tools and OS may independently log or cache data; owner-supplied executables and voice engines must be trusted. Direct child is cancelled; arbitrary descendant process containment and filesystem quotas are not certified.
- Journal contains coarse states only. Browser keeps selected file, transcript, output text and audio object in memory, not localStorage or journal. Never enter secrets or unapproved sensitive recordings. Stop/mute, scope loss, leaving Core, hiding the page or Mini screen cancels/revokes the local audio UI. Server Stop/revoke fences running work. Global Stop/Resume or remote mute between polling ticks is caught using a generation fence (bounded by frontend polling and network availability; not safety-critical instantaneous remote audio mute). Stop on the active dashboard is immediate for browser playback. No automatic recovery of private audio.
- Pipeline fixture controls remain separately marked synthetic. Existing proprietary/live integrations and production OpenClaw are still gated.

## Reference documentation

- whisper.cpp CLI: https://github.com/ggml-org/whisper.cpp/blob/master/examples/cli/README.md
- Microsoft System.Speech output format: https://learn.microsoft.com/en-us/dotnet/api/system.speech.synthesis.speechsynthesizer.setoutputtowavefile
- Microsoft SpeechAudioFormatInfo constructor: https://learn.microsoft.com/en-us/dotnet/api/system.speech.audioformat.speechaudioformatinfo.-ctor?view=netframework-4.8.1

## Evidence

The independent test corpus exercises actual Node subprocesses, real retained PCM and actual HTTP, with injected deterministic decoder/synthesis fixtures. The fixture's metadata and audio are **not** voice identity or accuracy evidence. The UI tests use a mock DOM and mock browser audio playback. Linux cannot execute the Windows helper; the Windows source and fail-closed path are checked, not physical behavior. No safe claim of a real multilingual conversation is made. Run the authorized host acceptance suite on Windows after supplying the target runtime, voices and devices. All 107 production cases remain blocked until independent production verification.
