# AYAT Rev24 — bundled Windows x64 application candidate

This is the actual AYAT code and speech runtime distribution, not merely a
plan or source-only archive. It remains a candidate, not production certified.
The complete package has these sibling directories:

- app: source, tests, setup, documentation, and the latest source-bound gate.
- runtime: publisher-derived Node 24.24.0 Windows x64 executable and notices,
  Whisper b5454 CPU x64 CLI and DLLs, and multilingual ggml-base.bin STT weights.
  Only the 17 pinned speech runtime files are installed. No unrelated Whisper
  demo executables, llama conversational model, remote model server, or npm install.
- router: separate official OmniRoute 3.8.56 Windows EXE and upstream MIT notice.
  It is a third-party binary, not AYAT's controller or a configured provider.
- outer launchers: install or portable launch, text-only fallback, router launch,
  read-only browser preview setup, and runtime checks.

Node publisher ZIP SHA256 97cde0e6f2bfc44422cdb37ea507ca06f257b8bd70852ee532d44684e46561fc;
Whisper publisher ZIP SHA256 6ba69e3482d7826214f90a6a9c84ca07782aec1e1d0c6a7c30c994fd5d816ccb;
STT weights SHA256 60ed5bc3dd14eea856493d334349b405782ddcaf0028d4b5df4088345fba2efe;
OmniRoute EXE SHA256 003039dcc454ac0ed8c0889ff4c8c0fa590cf8356a57083147a18b1907bb336a.
All downloaded bytes matched publisher pins before bundling; Windows executable
headers/imports inspected, but publisher binaries were not executed on Windows.
The per-file pins are inside the source gate; runtime files and router are
outside the source directory and verified in full separately at installation
and launch. Checksum matching does not replace code signing, malware screening,
or upstream trust. The AYAT launcher and release evidence are not signed.

## Use

Extract the entire ZIP into a new directory, not over an existing AYAT project.
Read README-FIRST.txt at its root. Double-click Install-AYAT.cmd, confirm Y,
and allow its normal-user per-user install into %LOCALAPPDATA%\AYAT\Apps\Rev24.
The install copies and verifies before promoting a new version folder; existing
same-version verified installs can be reused, and different or modified ones
are blocked instead of overwritten. It attempts a new Start menu shortcut but
does not replace an existing one. Start-AYAT.cmd can also run from the extracted
folder without installation. The application uses %LOCALAPPDATA%\AYAT\CompleteWorkspace
as its persistent data directory, separate from installed code. No automatic
migration or deletion of previous AYAT data.

Preflight verifies exact installed bytes and checks actual bundled Node and
Whisper loader startup; it inventories Windows female System.Speech voices.
If Microsoft VC++ x64 runtime is missing, install the official redistributable
from https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist
separately, or use Start-AYAT-Text.cmd. This package does not redistribute
Windows, its language packs or proprietary system components. Edge/Chrome must
already be installed, and Windows PowerShell security policy remains enforced.
No admin rights, system PATH edits, public listening port, automatic boot,
automatic dependency installation, or credential import by AYAT.

The separately bundled Start-AYAT-Router.cmd explicitly prompts before launching
the official OmniRoute executable. Configure a trusted local loopback-only
dashboard and restricted client key, an authorized free-only online provider
and disable paid fallback, remote access, tunnels, automatic updates and offline
model features. AYAT does not run the router automatically, inspect its own
runtime, control its pricing, obtain provider keys, or include preauthenticated
accounts. The external router can have its own upstream services and resource
requirements. The existing Control panel opens the exact numeric localhost
dashboard, discovers model IDs, and explicitly tests the selected model with a
non-private test prompt. Conversation uses only the selected route. Authentication,
network availability, provider and zero-cost choices are the owner's responsibility.
Use the separate preview launcher for a non-sensitive browser test tab.

## What was actually verified in this build environment

- All existing 351 named regression cases were retained. Fourteen new installer, connection-control and native-browser-timer tests cover exact pins, corruption and extra files,
  missing data and links, staged install failure/reuse, immutable user data,
  no offline model, separate router launch, exact loopback UI and four strict Window timer regressions.
- Actual Linux CPU Whisper b5454 and the exact bundled recognition weights ran
  successfully against an English synthetic reference WAV. Real HTTP controller
  returned a reviewed transcript in approximately 4.0 seconds; 8 reference
  words, 8 observed words, one edit, measured WER 0.13. Viewer and missing consent
  were blocked. No recognized text retained in the report or projection.
  This is real file-based recognition, not physical device or multilingual
  accuracy acceptance.
- A real Chrome for Testing 159.0.8154.112 headless browser in a temporary local
  test profile visited the actual workbench. One-use owner login, Control model
  discovery and reply using a local protocol fixture, actual 960 × 540 CDP
  screenshots in Canvas and Pulse, preview revocation and responsive layout at
  1440 × 900 and 390 × 844 worked with no page exceptions or horizontal overflow.
  Screenshot inspection revealed the primary composer below the fold and a
  duplicate status panel. These were corrected and rechecked: composer bottom
  686 px on desktop, top 487 px on narrow layout. Actual Chrome was not a Windows
  Edge/Chrome production test. No real account or external model was contacted.
- The first real Chrome file-backed microphone attempts failed at
  PERMISSION_PENDING. A native timer receiver probe reproduced
  TypeError: Illegal invocation. Default browser timer functions had been
  assigned as methods on four classes, unlike Node timers. Bound defaults to
  the actual global receiver for microphone capture, microphone meter,
  SamplePlayback, and VoiceConversation lifetime. Four strict Window-like
  regression cases failed on the old source and all four passed after repair.
  The final actual browser test used a synthetic file-backed 48 kHz mono
  microphone (no physical device), started and muted the meter, recorded with
  AudioWorklet, started real browser clip playback and stopped it, decoded
  the clip with the actual CPU Whisper model, showed the 49-character review
  transcript, and did not send it to the model without review. No page exceptions.
  This does not demonstrate acoustic quality, physical hardware or female Windows
  voice synthesis. See diagnostics/rev24-real-browser.json and
  diagnostics/rev24-real-stt-http.json.
- Reproducible optional probes: installer/probe-real-stt.mjs with a trusted local
  decoder, model and matching synthetic WAV, and installer/probe-browser.mjs
  with a trusted Chrome headless shell. Do not treat protocol fixture responses,
  virtual microphones, or test voices as evidence of a real user device.
- The final source gate and clean archive verification are mandatory; see the
  retained gate receipt and run installer/portable.mjs verify-package from a
  compatible build host to check the extracted bundle.

## Scope still not delivered

No native signed AYAT EXE/MSI, production OpenClaw Gateway, account setup for
Gmail/WhatsApp/social media, full autonomous computer control, phone pairing,
real remote calls/TV/camera/smart-home integrations, live world/trending sources,
real autonomous external automations, continuously always-on wake word or
full-duplex natural conversation. Actual female Urdu/Hindi/Indian English
voices depend on the OS and are never substituted with a male voice; the current
voice session is bounded half-duplex and cannot certify natural speech. These
limitations must not be masked by successful virtual fixtures. Physical Windows,
external services and 107-case owner-host production gates remain outstanding.
No GitHub push, deployment, paid provider, or offline conversational LLM included.

Build the complete archive from a clean git export plus the verified runtime
assets with installer/build-distribution.py. Do not package private journals,
account credentials, router configuration, Windows profiles or cache data.
