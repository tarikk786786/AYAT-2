# Rev27 — interruption recovery and deeper local diagnostics

Incremental repair of the Rev26 candidate. The single local controller, existing
workspace, source gate, pinned Windows Node, multilingual Whisper recognition
weights and separately launched OmniRoute are retained. No offline conversational
LLM, paid provider, real external account or native signed Windows EXE is added.

## Fixed and tested

1. Individual HTTP STT cancellation aborts that exact decoder job and preserves
   the owner-wide audio fence. Stop, owner mute, revocation and route change retain
   their wider invalidation behavior. The old job remains fenced by its abort
   signal and identity, and the compute slot isn't released until cleanup settles.
2. During recognition, thinking or synthesis preparation, manual interruption
   aborts the old turn and releases its local browser resources, then polls
   sanitized controller state for up to five seconds. Only an idle response with
   the original fence and active owner session reopens the microphone. No audio
   or text is retried. Stop, role/fence change, timeout or a lost connection blocks
   recovery. Interruption during local playback remains immediate, half duplex.
3. Delayed text request bodies cannot cross a Stop/Resume epoch boundary. A
   disconnected JSON request is not dispatched just because its body parsed.
4. Speech output distinguishes controller conflict, authorization, capacity,
   timeout and exact voice failure; only bounded reason labels leave the UI.
5. An actual owner-initiated `Check-AYAT.cmd` now starts the pinned local decoder
   on the retained synthetic English reference WAV and reports normalized word
   error, not transcript text. It inventories exact female Windows voices and
   generates/validates one short local WAV per installed supported locale.
   Missing voices, invalid/male/mismatched output and timeouts report incomplete
   diagnostics. The diagnostic is sequential and bounded; startup does not run
   it. No mic, speaker playback, provider requests, account credentials or
   stored speech result are involved. Temporary files are cleaned by the normal
   adapters. The command preserves its diagnostic exit code after the pause.
6. Installer Rev27 preserves Rev24–Rev26 separately. All share the existing
   owner workspace with the exclusive controller lock; stop earlier AYAT first.

## Evidence

Regressions cover real local HTTP cancellation, slow JSON requests, real HTTP
frontend/decoder/model integration with simulated devices, pending settlement
and Stop, actionable TTS failures, local file diagnostics through the actual
adapter functions with deterministic fixture runners, and version isolation.
Tests do not prove the installed speech quality or real provider. The gate
requires all prior named cases and Rev27 additions to pass across ten cycles.

Host-only: with all prior controllers stopped, extract the verified archive,
run Check-AYAT.cmd as a normal Windows user, then open the app and test the
selected physical microphone and speaker, exact installed voice, language
accuracy, normal voice turn, manual interruption during recognition/model/
synthesis and playback, and mute/Stop. A reference match is a single synthetic
English diagnostic, not general multilingual recognition accuracy. A validated
WAV is not proof of audible output, expressiveness or a human-like voice.
Production remains blocked until the actual 107-case register is evidenced.
