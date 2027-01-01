# Build and Install Guide

## Building the Windows Production Executable
1. Ensure dev dependencies (`pyinstaller`, `pywin32`) are installed in `evaluation/.venv`.
2. Run:
   ```powershell
   .\evaluation\.venv\Scripts\python.exe build_windows_exe.py
   ```
3. Output is created in `dist\AYAT\AYAT.exe` (`23.66 MB` EXE, `434.03 MB` total folder) with `config/ayat.ico` and **zero** bundled secrets or user memories.

## Running & Upgrading
- **Production EXE**: Launch `dist\AYAT\AYAT.exe`. On first run it creates user data in its local `config/` and `memory/` folders.
- **Workspace Launcher (with your existing `config/api_keys.json` and `memory/long_term.json`)**: `C:\Users\tarik\Desktop\AYAT.lnk`.
- **Asterisk PBX (WSL2 Ubuntu)**:
  ```powershell
  wsl -d Ubuntu -- bash /mnt/c/Users/tarik/.gemini/antigravity/scratch/ayat-assistant/config/asterisk/install_asterisk_wsl.sh
  ```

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

Use only `tarikk786786/AYAT-2` on `main`. Python 3.12 is the hosted verification version. In the existing canonical checkout, back up the owner configuration and memory outside Git, close AYAT, inspect `git status` and only fast-forward. In a clean checkout:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe setup.py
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
