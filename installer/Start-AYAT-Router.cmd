@echo off
setlocal
cd /d "%~dp0"
echo Launch the bundled official OmniRoute Windows application separately.
echo Configure only authorized zero-cost online providers, restrict the server to loopback,
echo and disable paid fallback, tunnels, remote access, automatic updates and offline models.
echo AYAT cannot verify OmniRoute's own privacy or billing settings.
choice /C YN /N /M "Open OmniRoute? [Y/N] "
if errorlevel 2 exit /b 0
if errorlevel 1 goto launch
exit /b 1
:launch
"%~dp0runtime\node\node.exe" "%~dp0app\installer\portable.mjs" router
if errorlevel 1 pause
