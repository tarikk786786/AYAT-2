# AYAT Rev23 application candidate — Windows owner setup

This is one local controller with a dedicated workbench window, not an installed
native executable or complete production personal assistant. It builds on Rev22;
earlier documents describe historical revisions. All real integrations remain
opt-in. The shipped ZIP contains source, launcher scripts and virtual gate
evidence; it does not contain an AI model, API keys, account sessions, downloaded
voice runtime or installed browser.

## 1. Install and launch

- Extract to a new folder. Do not overwrite a working AYAT installation.
- On Windows 11 x64, run Install-AYAT-Voice.cmd. Review its pinned download
  and disk requirements in REV20_VOICE_SETUP.md and type INSTALL only if you agree.
  This installs portable Node and CPU multilingual Whisper speech recognition.
  It does not download a conversational LLM or start a local model server.
  Actual speech models and runtime dependencies are not bundled.
- Run Start-AYAT-App.cmd. It checks the installed voice runtime and opens
  the workbench in the installed Edge/Chrome app window. For text-only operation,
  a separately installed compatible Node allows Start-AYAT.cmd instead.
  Do not bypass PowerShell or browser policy.
- Keep the backend terminal open. Use Ctrl+C for clean shutdown; close the
  workbench window. Relaunch the same folder to restore the local workspace.
  Local data is private and separate from the source, under .ayat-virtual.
  The desktop launch uses a short-lived, single-use owner bootstrap code.
- Core is the main chat/voice workspace; Canvas provides preview and MCP;
  Pulse displays activity and compact monitor; Radar, Nexus and Control keep
  the existing local/fixture workflows, notes and settings.

## 2. Connect online AI

Start your separately managed trusted local OmniRoute service first. Configure
a provider and model that you have authorized and configured for zero cost
(no paid fallback); obtain a restricted router-issued client key. AYAT does
not configure OmniRoute upstream provider credentials or certify its costs.
In Control > AI model connection:
1. Enter the local router port (default 20128; change to the actual port).
2. Enter only the router's client key. Select Discover router models.
3. Select an exact discovered model ID, review the forwarding/cost consent,
   and click Connect selected model.
4. Use ordinary text in Core. If the router is missing, no model response
   is silently replaced by a sample answer in desktop mode.
5. Disconnect in Control or Stop to clear the configured route. The key is
   memory-only and needs re-entry after shutdown. Do not enter a Google
   password, OTP, or provider secret into the router key box.

AYAT calls only the numeric loopback /v1/models and /v1/chat/completions routes;
no direct cloud call, automatic paid fallback, remote URL, redirect, tool
execution or automatic retry. The upstream router may forward text externally,
and its own security, availability, pricing, logs and routing are unverified.
Online text responses are unverified endpoint text. No production claim.
The pre-existing separately opt-in offline inference path is retained for
future use, but the desktop launcher never enables it.

## 3. Voice

In Core verify audio device diagnostics, record a short microphone clip and
play it back locally. Use reviewed STT and correct the transcript as needed.
Enumerate installed female Windows System.Speech voices, select the exact
available name for the chosen locale, and test synthesis before conversation.
If the female voice for the selected locale does not exist, synthesis is blocked,
not silently switched to a male voice. Urdu availability remains a Windows
dependency. Hindi/Urdu/Hinglish/Indian English recognition and naturalness must
be checked with your physical devices; code tests cannot measure that accuracy.

After an online router model is connected, opt in to hands-free conversation.
Audio goes to the local STT adapter; recognized text goes to the selected
router, its response to local TTS, then the microphone reopens. This is a
bounded half-duplex conversation (eight turns/five minutes), not uninterrupted
full-duplex listening or always-on wake word. Use manual Interrupt to stop
speech and speak again; during processing Interrupt cancels the session.
Stop, disconnect, device errors and privacy transitions fence pending work.

## 4. Preview and local MCP

Launch Open-AYAT-Preview.cmd, review and type PREVIEW. It opens a separate
Edge/Chrome debug profile (local CDP port 9222). Open a non-sensitive test page;
in Canvas > Browser, find isolated browser tabs and connect the exact tab.
Start the short read-only preview lease. Canvas, Pulse and the compact monitor
share the returned screenshot. This does not navigate, click or sign into sites.
Close that debug browser when finished; do not open private accounts in it.

For Canvas > API/MCP, provide absolute paths to an already installed, trusted
local MCP executable and entry script, a supported protocol and optionally one
named read-only tool. Configure, discover, and explicitly review a bounded tool
call. The executable is not sandboxed and read-only annotations are not proof
of behavior. No automatic package installs, remote account credentials or
model-initiated execution. Local adapter connection settings are session-scoped.

## 5. Verification and remaining real acceptance

The source includes all 351 named tests and a mandatory 10-cycle source-bound
gate; the archived latest receipt lists exact counts. Real localhost HTTP,
router protocol fixtures, actual stdio fixture servers, temporary SQLite,
and simulated browser audio devices cover success, errors, authorization,
cancellation, stop/revoke and restarts. They do not establish actual provider
service, external sign-in, physical speech, visual rendering or native packaging.
Use npm run release:check, npm test and npm run host:doctor on the extracted
copy. No production permission is conferred by fixture success.
The production acceptance matrix remains the authoritative separate host gate.
External WhatsApp, email, phone, camera, news/trends, automation side effects,
real OpenClaw and native EXE/installer have not been completed and certified.
No code was pushed to GitHub.
