# AYAT Rev25 — microphone and voice reliability repair

Candidate, not production-certified. Rev25 preserves all Rev24 runtime pins,
existing source tests and workspace safeguards. It installs separately under
`%LOCALAPPDATA%\AYAT\Apps\Rev25` and creates an independent Rev25 Start menu
shortcut. Stop Rev24 before using Rev25; both use the existing owner workspace
and its exclusive lock. No old installation or data is removed. No offline
conversational LLM or paid service is added.

## What changed and why

- The browser now explicitly lists input and output devices on owner request.
  The exact selected microphone is used by both meter and recording, with
  echo cancellation, noise suppression and AGC requested. Where supported,
  `setSinkId()` routes every diagnostic/clip/speech WAV to the selected speaker
  or headphones. Selection is local and session-only; absent/disconnected
  devices fail closed rather than silently switching. A default option remains
  available for browsers which cannot select specific audio output.
- Capture and playback provide bounded reason codes for denied permission,
  missing/busy input, unsupported device/format, startup timeout, worklet
  failure, audio-output selection failure, autoplay denial or unavailable
  exact-female voice. Device labels, IDs, raw audio and private failure content
  are not written to the controller journal. An active session has its own
  live microphone level, turn count and stage status.
- Hands-free capture requires 100 ms of sustained energy over a quiet-adaptive
  threshold. Quiet clips and isolated clicks no longer go to the decoder or
  model. The energy gate is a heuristic, not trained speech segmentation or
  a promise of noisy-room accuracy. Three consecutive 15-second quiet windows
  terminate after releasing devices; each preceding quiet window re-arms.
  Exact decoder non-speech placeholders are not forwarded to the model.
- Manual Interrupt now cancels recognition, inference, speech preparation or
  playback and reopens the microphone (not a full-duplex barge-in). Old jobs are
  generation-fenced and late replies cannot speak. Session duration and turn
  limits (five minutes/eight turns) and explicit Stop/mute/privacy remain.
- The Core conversation card can check the exact installed female locale,
  choose an explicitly named voice and independently play a test sentence;
  the known-missing locale disables the spoken option. Hindi/Hinglish use
  hi-IN, Urdu uses ur-IN, Indian English en-IN. No substitute male or mismatched
  locale is chosen. Windows installed System.Speech voices remain a prerequisite,
  not bundled assets. An explicitly chosen listening-with-text-replies mode
  can use microphone, recognition and the selected text model without TTS.
  No automatic downgrade from spoken to text or silent male fallback.

## Actual test evidence

The preserved baseline 365 tests passed before changes. Eight initial new
regression cases failed on Rev24, including quiet capture, isolated click,
permission reason, quiet retry, interrupts during recognition/thinking/synthesis,
non-speech decoder placeholder and explicit text-only voice mode. All passed
after repair. Added input/output selection, exact-female preflight, selected
voice test and isolated install cases; all 378 named tests are mandatory. The
real Chromium probe uses a local Chrome headless test profile, a synthetic
English recording with a trailing pause and the actual CPU Whisper decoder
with the exact bundled multilingual recognition weights. It exercises two
consecutive hands-free turns, automatic end-of-utterance, actual browser WAV
playback, manual interruption, automatic relisten after playback ends and Stop.
The model endpoint and female synthesis are deliberately controlled protocol/WAV
fixtures: this does NOT verify real online inference, OS female voice or hardware.
See `docs/diagnostics/rev25-real-browser.json`. The raw test recording and all
browser profiles remain outside the distributable source. The same package
validation and ten-cycle release gate apply; the production verdict remains
blocked at 0/107.

## Windows owner test sequence

1. Extract the full ZIP to a new folder. Close older AYAT/backend windows.
   Run `Install-AYAT.cmd` or the root `Start-AYAT.cmd`. If startup fails, run
   `Check-AYAT.cmd` and review the decoder and female-voice inventory; if the
   Microsoft VC++ x64 runtime is missing, install the official redistributable
   separately. Use `Start-AYAT-Text.cmd` for diagnosis without speech runtime.
2. Open Core → **Audio device diagnostics**. Refresh microphone devices; choose
   the actual microphone (e.g. headset) and speaker/headphones. If names are
   withheld until permission, start meter first, allow permission, stop and
   refresh again. Check Windows Settings → System → Sound for matching defaults.
3. Start microphone meter, speak, verify RMS moves, click Mute. Play English
   test sample and confirm audible sound. Record a microphone clip, Finish,
   Play recorded clip, then Transcribe selected WAV and review the transcript.
4. In Core choose conversation language, check installed female voices, choose
   the exact matching name and Test selected female voice. If missing, install a
   compatible speech voice in Windows Settings only if available for that
   locale, or select a supported language explicitly. If direct output selection
   is blocked, explicitly select system default and set Windows output device.
   If no matching female voice exists, use explicit text-reply voice session;
   no male voice substitution or offline chat model occurs.
5. Start the bundled separate OmniRoute only with consent. Configure an
   authorized free-only online route and restricted client key; connect in
   Control and test the selected model. Then return to Core and start a spoken
   or text-only session. Pause between utterances, verify transcript, speech
   and relisten. Interrupt during recognition, thinking and playback; test Stop,
   unplug/replug, browser permission denial, network error and a quiet room.
   Do not use a signed-in debug browser or sensitive test phrases.
6. Verify actual Hindi, Urdu and Hinglish with native speakers, Bluetooth
   acoustic conditions, microphone/speaker selection, real provider usage,
   voice quality, latency and resource use. The backend is not a real-time
   full-duplex acoustic AEC engine. These tests require the owner hardware and
   authorized accounts; do not promote the candidate based on fixtures.

No actual WhatsApp/Gmail or production Gateway connection, calling, wake-word
always-on capture, real autonomous workflow or other missing Rev24 capability
was implemented in this voice repair. Read REV24_BUNDLED_APPLICATION.md for the
complete distribution and its remaining boundaries.
