AYAT Next Rev30 - Windows 11 x64 bundled application candidate

1. Extract the ENTIRE archive to a new folder. Keep app and runtime together.
2. Double-click Install-AYAT.cmd. It verifies the packaged source release evidence
   and every speech runtime file, copies to a new user-local versioned installation,
   attempts to add an AYAT Next Rev30 Start menu shortcut, then starts AYAT.
   Or use Start-AYAT.cmd to run directly without copying.
3. The dedicated app window opens using installed Edge or Chrome. If unavailable,
   open the printed local loopback address and use the temporary owner token.
4. Start-AYAT-Router.cmd opens the included official OmniRoute Windows executable
   only after your confirmation. Configure it for local loopback access and your
   authorized free-only online provider, prevent paid fallback, and create a
   restricted router client key. In AYAT Control discover and select the model
   and explicitly authorize forwarding. The router is never started automatically.
   No offline conversational LLM is included or configured by AYAT.
5. Core: refresh and select the microphone, test meter and recorded clip, then
   check installed female voices and connect a model before starting a session.
   If the exact female voice is missing, choose explicit text-reply listening
   or install a compatible Windows speech voice. Check-AYAT.cmd checks runtime startup and voice
   inventory, and explicitly tests the retained synthetic English recognition clip
   and exact female local WAV synthesis for installed languages (no playback).
   A missing locale or reference mismatch reports an incomplete diagnostic.
   If the decoder fails to start, install the official Windows x64 VC++
   runtime if missing; Start-AYAT-Text.cmd can still open AYAT without speech.
6. Canvas: Open-AYAT-Preview.cmd uses a separate local browser debugging profile.
   Select your deliberately opened non-sensitive tab. Trusted MCP servers can be
   connected through Canvas. Review every requested tool call.
7. Keep the backend terminal open and stop with Ctrl+C before relaunching.
   Data is saved in a separate user-local CompleteWorkspace directory. Do not
   remove its lock until you have verified the previous controller has exited.

The separate third-party router can access its own online services and settings;
AYAT has not audited its runtime, auto-update, provider or privacy configuration.
No admin for AYAT, no npm install, no system PATH change, no offline chat model, no paid
service, no automatic account logins, no change to existing AYAT projects.
The installed desktop application is a browser app window, not a native signed EXE.
Microsoft OS components and a compatible VC++ runtime may be needed; Windows
voice packs and real account authorization are not distributable in this archive.

Real runtime packages are bundled, but production is not certified: external
accounts, OpenClaw Gateway, phone/TV/camera, real autonomous workflows and other
107 host acceptance cases are incomplete or need owner-host testing.
Silero speech detection runs inside the existing Whisper decoder; it does not certify live microphone VAD or barge-in.
See app/docs/REV28_TOOL_RESEARCH_AND_VAD.md, app/docs/REV27_INTERRUPTION_AND_DIAGNOSTICS.md, app/docs/REV26_PIPELINE_RELIABILITY.md, app/docs/REV25_VOICE_RELIABILITY.md and app/docs/REV24_BUNDLED_APPLICATION.md.
