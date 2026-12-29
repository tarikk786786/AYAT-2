# AYAT Rev13.3 voice and workflow verification

**Actual audio-file evidence is not production microphone/ASR/LLM/TTS certification.**

## Local voice contract
Default MUTED → explicit owner fixture opt-in → WAIT_WAKE (optional literal fixture wake word) → LISTENING → RECORDING → TRANSCRIBING → THINKING → SYNTHESIZING → SPEAKING → LISTENING. Independent energetic PCM while SPEAKING enters INTERRUPTING and starts a new generation after three consecutive 20 ms frames. Mute, Stop and device loss fence generation, clear bounded in-memory PCM and require explicit new opt-in. Restart never restores active listening. All API events are marked fixture, capture=false, playback=false, realSTT=false and realTTS=false. No raw PCM or transcribed user speech is accepted by the fixture HTTP endpoint.

- Actual Node PCM16 WAV parsing, 16 kHz mono, 320-sample frames, 160 ms pre-roll, maximum 15-second capture clip and bounded playback queue. No raw voice storage in SQLite.
- 60 ms synthetic onset/interruption debounce, 400 ms end-of-utterance silence. Measured PCM frame time is not physical interruption latency.
- Simple energy threshold with bounded noise-floor estimation and short (±3 ms) echo-correlation alignment, not trained VAD, noise suppression or physical AEC. Delayed/attenuated fixture echo is tested; real room acoustics, multi-talker audio, long-delay speaker leakage and noise need real tests.
- Four labelled transcript/response fixtures in Hindi, Urdu, Hinglish and English; same-language response decision, confidence rejection and stale callback fences. Actual speech-to-text and model provider are not wired.
- Fixture TTS PCM queue, silence reject, timeout, delayed provider error/duplicate callback rejects, mute and interruption. No physical speaker playback.
- Actual English SLT synthetic WAV generated offline using installed FFmpeg/Flite; test-only WAV retained in fixtures/voice. This is not an Indian multilingual natural female voice. Speech sample is original diagnostic text, with no music.
- Optional probe generates actual speech WAV and analyzes actual bounded segmented PCM, then attempts FFmpeg PocketSphinx ASR on the segmented clip. Missing successful transcript explicitly blocks the full probe with exit 2. In the available environment the ASR filter failed to initialize (exit 244); no installed model files found. This is not evidence of actual recognition accuracy or the exact cause of initialization failure.

## Reproduce
```powershell
npm run release:virtual -- 10
npm run release:check
npm run voice:probe
npm start
```
The mandatory 127-test virtual gate uses retained WAV and pure Node, no model downloads or FFmpeg required. Optional probe requires FFmpeg built with Flite and ASR; generated diagnostic files land in docs/gate/verification. Exit 0 means only local probe succeeded, exit 1 means TTS/PCM probe failed, exit 2 means actual transcript unavailable. Even if a transcript appears, recognition accuracy and naturalness need dedicated acceptance. The gate cannot authorize production.

## Pipeline coverage
Prior 77 tests remain required. New 36 voice checks (including mock DOM/real HTTP) and 14 independent scheduled workflow checks. Every recipe is exercised from default disabled → enable → schedule → due execution → terminal/task state → receipt or safe blocked status → disable, including approval for the two external-write recipes. Actual source/device/account operations remain unavailable or represented by fixtures. All 110 requirements, 157 controls and 107 production cases remain tracked in the exact acceptance ledger; 0/107 real cases certified.

## Physical voice gate (not run here)
On the owner's actual Windows machine, after effective-policy and stable Gateway approval, test selected audio endpoint and format, mic consent, automatic gain/noise behavior, real keyword false accepts/rejects, actual Hindi/Urdu/Hinglish/English STT word error and code-switching, contextual model answer quality, native Indian female speech and emotional prosody, measured first-audio latency p50/p95, physical barge-in latency with speaker/headphones, echo and multiple talkers, mute/Stop/privacy, unplug/replug, network/model/TTS failure, idle and extended listening resource/thermal behavior. Never store private speech without consent. No paid APIs or production promotion implied.

FFmpeg documentation: https://ffmpeg.org/ffmpeg-filters.html
