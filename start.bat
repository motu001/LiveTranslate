@echo off
cd /d "%~dp0"
rem Legacy entrypoint. Prefer double-clicking LiveTranslate.exe: no console window.
rem GUI launcher verifies .venv\.livetranslate-ready and reports setup is incomplete.
if not exist "%~dp0LiveTranslate.exe" (
    powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "%~dp0build_launcher.ps1"
    if errorlevel 1 exit /b 1
)
start "" "%~dp0LiveTranslate.exe"
