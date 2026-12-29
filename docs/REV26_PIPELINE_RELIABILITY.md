# Rev26 — unified pipeline reliability

This is an incremental reliability repair of Rev25, not a production certification.
The same authoritative local controller, browser-app workbench, Windows runtime,
Whisper STT weights and separately owner-started OmniRoute are retained. No offline
conversational model, paid service or third-party account is added.

## Fixed defects

- All local STT, TTS, voice inventory, inference, MCP discovery/stage/confirm and
  router discovery/connect admission paths share one controller compute check.
- Speech uploads acquire a controller reservation **before** reading the WAV, so
  a partial HTTP body cannot race other compute jobs. Transition to decoding is
  synchronous at the reservation handover.
- Stop, mute/route changes that cancel STT, revocation and shutdown clear stale
  upload reservations. Identity-bound cleanup cannot clear a later reservation.
  Up to four pending HTTP readers are allowed; each upload remains size-limited
  with a ten-second read deadline. In-flight jobs retain their slot until
  cancellation actually settles.
- The controller reports the current sanitized compute phase even if the event
  journal has not advanced. The companion monitor shows actual pipeline state;
  paired viewers receive OWNER_ONLY, never request IDs, text or credentials.
- Once an utterance has passed the sustained onset threshold, a renewed short
  speech-energy frame resets the silence timer, reducing premature endpointing.
  The initial onset threshold still rejects isolated clicks and quiet noise.
- Voice model or recognition HTTP conflict, authorization, capacity/quota and
  timeout failures display a bounded, actionable reason, stop the session, and
  do not retry automatically, switch providers, or expose raw upstream errors.
- Rev26 installs into its own version folder and shortcut; Rev24 and Rev25
  folders and shortcuts remain intact. Persistent workspace remains shared
  under its existing owner-controlled lock, never open multiple controllers.

## Evidence and limits

The new regressions exercise real loopback HTTP sockets, partial uploads, stop
and resume, revocation, cross-adapter admission, frontend conditional refresh
and viewer isolation, endpointing, failure reporting and installer isolation.
The deterministic tests use fixture decoders, model endpoints, audio and OS
interfaces where applicable. The release gate requires all named cases in
catalog/release-required-tests.json to pass on every cycle and records a source
fingerprint. Run npm test, npm run release:virtual -- 10, npm run release:check,
python -B scripts/adversarial-gate.py and npm run host:doctor.

The bundled Windows runtime and router are pinned to the same digests as Rev25.
Actual Windows mic and speaker behavior, installed female speech voices
(including Urdu), Bluetooth, natural conversation quality, online free-provider
credentials and the 107 owner-host acceptance cases are not certified here.
This remains a Windows browser-app candidate, not a native signed EXE, full
duplex assistant, or completed production deployment.
