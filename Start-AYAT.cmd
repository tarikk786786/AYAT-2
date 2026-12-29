@echo off
setlocal
cd /d "%~dp0"
where node.exe >nul 2>nul
if errorlevel 1 (
  echo Node.js 24.24.0 or compatible is required. Install an approved local Node runtime first.
  pause
  exit /b 1
)
echo AYAT local staging workspace. No automatic account access or model downloads.
echo AYAT opens an isolated app window when Edge or Chrome is installed. Manual local token fallback is available.
node virtual\main.mjs --desktop
if errorlevel 1 pause
