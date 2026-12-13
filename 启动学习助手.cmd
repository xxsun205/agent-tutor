@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Please run scripts\setup.ps1 first. See README.md.
    pause
    exit /b 1
)
echo Starting Agent Tutor... Keep this window open. Press Ctrl+C to stop.
".venv\Scripts\python.exe" -m agent_tutor web
if errorlevel 1 pause
