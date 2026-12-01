@echo off
rem Starts Floice in the background (no console window). Look for the mic icon near the clock.
cd /d "%~dp0.."
if not exist ".venv\Scripts\pythonw.exe" (
    echo .venv not found. Run scripts\setup.bat first.
    pause
    exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" "%~dp0run.pyw"
