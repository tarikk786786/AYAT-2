# AYAT Rev22 — deep regression and integration retest

## Scope

Rev21 source was retested before changes (320/320). Rev22 preserves the voice-only installation policy: portable Node, Whisper recognition weights and optional existing Windows speech voices. No conversational LLM, provider account, paid service or model process was installed or started. The optional pre-existing local text adapter remains disabled by default. No online model connection is configured and no external repository was changed.

## Reproduced failures and focused fixes

| New regression | Before fix | After fix |
|---|---|---|
| Voice inference delayed until after audio fence changed | Failed | Pass |
| Remote mute while the model is thinking | Failed | Pass |
| Delayed transcription with stale audio fence | Failed | Pass |
| Capture startup with pending permission or initialization | Failed | Pass |
| Readiness lost while awaiting transcription | Failed | Pass |
| Long multilingual transcript after quoted previous context | Failed | Pass |
| Readiness lost during mic startup | Failed | Pass |
| Meter startup without permission response | Failed | Pass |
| Playback load stalls indefinitely | Failed | Pass |
| Playback end signal never arrives | Failed | Pass |
| Stale fence on speech synthesis after mute | Additional passing boundary | Pass |
| Integrated mocked microphone -> real HTTP -> model fixture -> remote mute before next UI poll | Additional passing boundary | Pass |

The browser now carries a session audio fence through automatic STT, text inference and TTS. A stale fence rejects stage dispatch; remote mute also aborts an in-flight voice-bound inference. Ordinary manually submitted text requests are not classified as speech by this header. Existing owner-only explicit routes, bounds and scope checks are retained. Local explicit voice requests include the observed audio fence. This is not a trusted OS-level microphone control or instantaneous remote speaker mute; delivered audio cannot be recalled. A mute observed by polling still clears volatile input and playback.

Microphone startup releases resources after 20 seconds of unresolved initialization; a delayed permission grant is stopped on arrival. Recording remains capped at 15 seconds once started; the meter remains capped at 60 seconds. Playback has a 40-second load/start watchdog and 35-second playing watchdog (expected WAV is under 30 seconds). A delayed result cannot resurrect a cancelled operation. Conversation shuts down when readiness is lost on asynchronous boundaries. The current transcript is not cut to fit prior context; context is omitted when necessary, keeping the request inside its 2,000-character bound. The explicitly consented session still remains half-duplex, with 8 turns or 5 minutes maximum.

## Automated verification

Full new inventory: 332 flat named tests, all retained in required-test catalog. Covers 21 suites including foundation, host/adapter boundaries, model transport, speech file recognition, synthesis, mic capture and encoding, local workspace, frontend/backend real HTTP and mock DOM, browser screenshot protocol, MCP discovery and approved read-only invocation, 14 virtual workflows, recovery, launcher, release gate and voice setup policy. Full suite initial post-fix check 332/332 with no skips or TODOs. The source-bound release receipt in docs/gate records the repeated cycles and their exact test inventory; prospective production remains explicitly denied.

## Actual-host limits

The current environment is Linux. The available Chromium wrapper has no browser executable; Playwright also reports its bundled browser executable missing. No real visual browser/device interaction could be run. No Windows PowerShell installer, physical microphone, speaker output, installed female SAPI identity, actual Whisper recognition accuracy, natural conversation, external provider, live account or native Windows binary is certified. Real OpenClaw startup remains not authorized by this staging source. Production certification stays 0/107. Run the owner-host acceptance procedures in HOST_ACCEPTANCE_MATRIX.md separately; no virtual gate result replaces them.

## Reproduce

Run npm test, npm run release:virtual -- 10, npm run release:check, python -B scripts/adversarial-gate.py, npm run host:doctor. Host doctor may exit 2 because production is blocked; report the missing dependencies accurately. Run Install-AYAT-Voice.cmd only on the target Windows x64 PC with explicit owner approval; it does not install an offline conversational LLM.
