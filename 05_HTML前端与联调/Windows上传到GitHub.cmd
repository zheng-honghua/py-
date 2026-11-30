@echo off
setlocal
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0upload-to-github.ps1"
set "UPLOAD_EXIT=%ERRORLEVEL%"
echo(
pause
exit /b %UPLOAD_EXIT%
