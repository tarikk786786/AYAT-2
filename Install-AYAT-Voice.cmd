@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -File "%~dp0Setup-AYAT-Voice.ps1" -Action Install
if errorlevel 1 echo Setup failed or Windows execution policy blocked the script. Review the error; do not disable security policy.
pause
