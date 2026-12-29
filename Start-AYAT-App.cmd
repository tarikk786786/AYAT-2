@echo off
setlocal
cd /d "%~dp0"
echo AYAT application - voice runtime and online model setup
powershell.exe -NoProfile -File "%~dp0Setup-AYAT-Voice.ps1" -Action Run
if errorlevel 1 echo AYAT launch blocked. Run Install-AYAT-Voice.cmd and review the error.
pause
