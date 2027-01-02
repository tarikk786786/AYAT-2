# Build and Install Guide

## Run the new native frontend (recommended)

1. Close the older AYAT window. Do not launch an old desktop shortcut.
2. Open [AYAT CI](https://github.com/tarikk786786/AYAT-2/actions/workflows/ayat-ci.yml) and select a successful **main** run with the `windows-candidate` job marked successful.
3. Download `AYAT-Windows-personal-use-candidate` from its Artifacts section. Extract the downloaded archive, then extract its inner `AYAT-Windows-candidate.zip` into a **new** folder. Keep the whole `AYAT` directory, including `_internal`.
4. Double-click the newly extracted `AYAT.exe`, not an executable from an existing installation. No separate Python or venv is required for this portable build. Pin a new shortcut only after verifying the graphite workbench is visible. Do not copy old configuration into the new folder until acceptance passes.
5. If troubleshooting, keep `ayat-candidate.json`, `ayat-build-dependencies.json`, and `ayat-archive-sha256.json` alongside the downloaded inner archive; these identify the candidate's tested scope and integrity. An ordinary successful CI run without the candidate artifact is **not** a new executable.

The first confirmed redesigned workbench package is [run 146, commit `1e78466`](https://github.com/tarikk786786/AYAT-2/actions/runs/53171546403). It predates later Explore and adapter changes. Artifact retention is seven days; select a newer successful candidate when available. It is a personal-use candidate, not a signed production release.

## Build from source (developer option)

Use the clean canonical repository checkout and its Python 3.12 environment. Build with `python tools/candidate_acceptance.py --build --smoke` as described below. The output is `dist\AYAT\AYAT.exe`; keep the full folder. Use the generated report for actual package size rather than a historical fixed size.

## Codex candidate acceptance — clean Windows checkout

Use a disposable clean source checkout of canonical main, not the directory containing
your current personal settings. Activate the existing approved build environment
(or create a fresh venv and install the repository requirements and PyInstaller).
Optional Edge TTS, miniaudio and MCP are included if installed; no large models
are downloaded by the build.

```powershell
python tools/candidate_acceptance.py --build --smoke
```

This first-run smoke launches only the new candidate and closes that process.
It rejects known bundled private runtime files, verifies six exact bundled
brain sources, records launcher and full folder bytes, then checks that a
real AYAT setup window opens and remains alive briefly. The JSON report is
`qa-candidate.json`. It does not replace an existing installation, modify
shortcuts, configure accounts, or certify microphone response or live providers.

After it passes, extract/use the full portable folder (not only the EXE).
Manually finish first-run setup using your own approved free provider, test
Hindi/Urdu/Hinglish speech and interruption, check voice selection and camera
permission, then test 55-inch fullscreen/TV mode and any desired integrations.
Do not migrate existing settings until the new candidate passes.

## Current canonical source run and owner hardware acceptance (Windows)

Use only `tarikk786786/AYAT-2` on `main`. Python 3.12 is the hosted verification version. In the existing canonical checkout, back up the owner configuration and memory outside Git, close AYAT, inspect `git status` and only fast-forward. Do not run the commands from `C:\Windows\System32`. Open PowerShell in the canonical checkout (the folder containing `main.py` and `setup.py`), then run the block below. It intentionally stops on failure, rather than attempting to run an interpreter that was never installed.

```powershell
if (-not (Test-Path .\main.py) -or -not (Test-Path .\setup.py)) { throw 'Open the AYAT-2 source folder first.' }
py -3.12 -c "import sys; print(sys.version)"
if ($LASTEXITCODE -ne 0) {
    py install 3.12
    if ($LASTEXITCODE -ne 0) { throw 'Install Python 3.12 from python.org, then retry in the AYAT-2 folder.' }
}
py -3.12 -m venv .venv
if ($LASTEXITCODE -ne 0) { throw 'Virtual environment creation failed.' }
$env:PYTHONUTF8 = '1'
.\.venv\Scripts\python.exe setup.py
if ($LASTEXITCODE -ne 0) { throw 'AYAT setup failed; keep this error output.' }
.\.venv\Scripts\python.exe main.py
```

Setup does not download Playwright browser binaries by default. The hosted browser test installs only its own matching headless Chromium, not a user runtime dependency. Do not enable paid provider features; configure an authorized free project/account and keep credentials out of Git.

Owner acceptance (not simulated certification):

1. In Voice & Communication, select an approved female voice, preview Hindi, Urdu and Hinglish, and verify real pronunciation and response language. Verify the mic and intended speaker on the actual Windows device; switch to/from Bluetooth if used.
2. Enable wake word only after recording **ENROLL 'HEY AYAT' (2.5s MIC)**. The enrolled spectral template is experimental, not a trained phrase verifier or an authentication mechanism. Verify positive wake attempts and negative unrelated speech/noise before relying on it. No silent Hey Jarvis substitution. Disable wake-word mode if recognition is unreliable.
3. During actual speech, interrupt mid-sentence in each supported language. Verify old audio stops, no stale reply is replayed, the mic resumes appropriately, and emergency mute/stop prevents new voice capture and actions.
4. Exercise all 18 Hub sections with real settings, check live reactor response to mic/playback, verify navigation and operator controls. Confirm actual model responses, memory recall after restart, approved tool effects and durable routine scheduling. Use an authorized test account before enabling external communications.
5. Measure AYAT in Windows Task Manager after startup, idle for five minutes, and during conversation/tool execution. Record CPU, private working set/RAM, GPU, storage, hardware model and actual voice latency; hosted Qt fixture RSS is not a full runtime or physical-device benchmark.
6. Pair a real phone only on a trusted private network with verified TLS. Confirm revocation, replay protection, reconnect and logout. Do not change firewall policy to bypass administrator approval.

For a local diagnostic (not a live voice pass), run:

```powershell
.\.venv\Scripts\python.exe tools/ayat_doctor.py --mode voice
.\.venv\Scripts\python.exe tools/ayat_doctor.py --mode security
```

When packaging is approved, use the candidate workflow and the **whole portable folder**, not the launcher alone; keep the current installation until its first-run smoke test and owner checks pass.
