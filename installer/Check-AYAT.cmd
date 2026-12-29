@echo off
setlocal
cd /d "%~dp0"
"%~dp0runtime\node\node.exe" "%~dp0app\installer\portable.mjs" check
set "AYAT_CHECK_RESULT=%ERRORLEVEL%"
pause
exit /b %AYAT_CHECK_RESULT%
