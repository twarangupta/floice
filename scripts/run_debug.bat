@echo off
rem Starts Floice with a console window so you can see messages and errors.
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
    echo .venv not found. Run scripts\setup.bat first.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m floice
pause
