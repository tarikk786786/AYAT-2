@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -File "%~dp0Setup-AYAT-Voice.ps1" -Action Run
if errorlevel 1 echo AYAT Voice launch blocked. Review the exact error; run approved setup first.
pause
