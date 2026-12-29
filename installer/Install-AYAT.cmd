@echo off
setlocal
cd /d "%~dp0"
echo AYAT Next Rev30 - install the bundled application and speech runtime.
echo No internet download, offline conversational model or administrator access needed.
echo Install to your user-local AYAT folder and create a Start menu shortcut.
echo Existing AYAT projects and saved data will not be overwritten.
choice /C YN /N /M "Install and open AYAT? [Y/N] "
if errorlevel 2 exit /b 0
if errorlevel 1 goto install
exit /b 1
:install
if not exist "%~dp0runtime\node\node.exe" (
  echo Runtime missing. Extract the ENTIRE ZIP before launching.
  pause
  exit /b 1
)
"%~dp0runtime\node\node.exe" "%~dp0app\installer\portable.mjs" install
if errorlevel 1 pause
