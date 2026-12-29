@echo off
setlocal
cd /d "%~dp0"
if not exist "%~dp0runtime\node\node.exe" (
  echo Extract the entire AYAT package first.
  pause
  exit /b 1
)
"%~dp0runtime\node\node.exe" "%~dp0app\installer\portable.mjs" start
if errorlevel 1 pause
