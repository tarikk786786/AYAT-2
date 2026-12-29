@echo off
setlocal
cd /d "%~dp0"
echo Starting without speech. No offline conversational model will load.
"%~dp0runtime\node\node.exe" "%~dp0app\installer\portable.mjs" text
if errorlevel 1 pause
