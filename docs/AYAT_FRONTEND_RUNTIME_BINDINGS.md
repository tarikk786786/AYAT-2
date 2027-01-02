# Native frontend → authoritative runtime bindings

This pass audits the real native GUI against JarvisUI and JarvisLive on AYAT-2.
It does not establish physical device/provider acceptance.

| Surface | Actual route | Status |
|---|---|---|
| Typed commands, file/folder announcements, quiz and clipboard | MainWindow._dispatch_ui_command → existing JarvisUI callback → JarvisLive._on_text_command | Fresh fail-closed stop check at desktop, worker and backend; retained typed input if desktop rejects. Provider coroutine rechecks stop and session identity. |
| Microphone | MainWindow._muted → JarvisUI.muted → existing runtime microphone permission and capture loop | Existing live control retained. |
| Local conversation speaker | Native button → JarvisUI.speaker_muted → JarvisLive playback and disconnected text fallback | Mute interrupts current response, suppresses future local conversation audio; does not change OS volume, media or telephony. Already-running external TTS may not be cancellable. |
| Camera preview | Native button or existing vision callback → single CameraPreview worker → local OpenCV → bounded latest JPEG mailbox → Qt timer | No camera access unless central permission allows. No duplicate capture workers, late frames cleared, stop/revocation cancels capture, no network or automatic upload. Camera hardware can be busy/unavailable. |
| Emergency stop | Existing Security hub + single Stop all | Command gates and local/phone conversation playback recheck the central stop state. Already dispatched provider requests cannot be recalled. |
| Sound/animation | Existing mic level and playback viseme signals → native HUD | No generated pretend audio level. |
| Tasks and routines | Existing task/routine hubs and rows | Existing backend bindings retained. |
| Logs/conversation | Existing Qt signals and activity filtering | Retained. |
| Browser/radar | Existing explicit permission-gated native workspaces | Retained. |
| System history | Existing coherent sampled metrics | Retained. |

Tests: pure camera permission, single-flight, frame bounds, stale/late
delivery, unavailable state; native button test uses an isolated fixture
JPEG (no peripheral), speaker control verifies actual backend-facing state,
unknown stop state retains typed command. Native screenshot acceptance
checks new controls. Full Windows run and physical hardware/provider tests
are separate. No new required dependency, server, provider or repo.
