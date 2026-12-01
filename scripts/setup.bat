@echo off
rem Creates .venv with Python 3.11 or newer and installs the requirements.
setlocal enabledelayedexpansion
cd /d "%~dp0.."

set "PY="
set "CHECK=import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)"

rem 1. Use FLOICE_PYTHON if you want a specific interpreter.
if defined FLOICE_PYTHON (
    "%FLOICE_PYTHON%" -c "%CHECK%" >nul 2>&1 && set "PY="%FLOICE_PYTHON%""
)

rem 2. Try the py launcher with common versions.
if not defined PY (
    for %%V in (3.13 3.12 3.11) do (
        if not defined PY (
            py -%%V -c "%CHECK%" >nul 2>&1 && set "PY=py -%%V"
        )
    )
)

rem 3. Try any 3.11+ the py launcher knows about (for example uv / Astral installs).
if not defined PY (
    for /f "tokens=1" %%T in ('py -0 2^>nul') do (
        if not defined PY (
            set "TAG=%%T"
            if "!TAG:~0,3!"=="-V:" (
                py !TAG! -c "%CHECK%" >nul 2>&1 && set "PY=py !TAG!"
            )
        )
    )
)

rem 4. Fall back to python on PATH.
if not defined PY (
    python -c "%CHECK%" >nul 2>&1 && set "PY=python"
)

if not defined PY (
    echo Could not find Python 3.11 or newer.
    echo Install it from https://www.python.org/downloads/ and run scripts\setup.bat again.
    pause
    exit /b 1
)

echo Using: %PY%
%PY% --version

if not exist ".venv\Scripts\python.exe" (
    %PY% -m venv .venv || (echo Failed to create .venv & pause & exit /b 1)
)

".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt || (echo pip install failed & pause & exit /b 1)

echo.
echo Setup complete.
endlocal
