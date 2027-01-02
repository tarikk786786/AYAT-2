# Runtime verification follow-up

After the desktop command/camera/speaker update, the Windows and Linux test
suites identified one failure: the approved main.py change was not yet pinned
in the reviewed brain-integrity manifest. The preceding repair independently
verified the exact prior controller digest, the reviewed changed controller
diff, and the eleven unchanged protected source digests. All 12 then passed
the same existing fail-closed verifier. No integrity check was disabled.

This follow-up adds:
* Test-only installation of the exact already-pinned LangGraph and LiveKit SDK
  versions from requirements-explore.txt, enabling existing isolated agent
  request/cancellation and local audio frame boundary tests. No runtime model,
  service, paid account, or API key is added.
* Portable, independent Python/Node standard-library crypto interoperability for
  the current device read-only signature and encrypted recovery envelope
  protocols. Synthetic keys and a fixture passphrase only; stdin transport.
* Actual JarvisLive method fixtures testing central stop before desktop
  dispatch, stop after coroutine scheduling, replaced session, successful
  provider request shape, muted local audio vs paired-phone audio, and
  emergency-stopped output (fake stream, no physical sound).

The historical Rev30 executable/module compatibility tests still require the
original owner-provided installation (hardcoded legacy paths) and the old
Whisper speech assets. The independent portable fixtures are not certification
of that older implementation or of real external agent, watch, microphone,
speaker, camera or provider operation. Do not report the historical skips as
pass or hide them from the acceptance report.
