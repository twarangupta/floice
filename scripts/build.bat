@echo off
rem Builds dist\Floice.exe, a single file that runs without Python installed.
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
    echo .venv not found. Run scripts\setup.bat first.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -m pip install --upgrade pyinstaller || (echo Could not install PyInstaller & pause & exit /b 1)
".venv\Scripts\python.exe" tools\make_icon.py build\floice.ico || (echo Could not create the icon & pause & exit /b 1)

".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onefile --windowed ^
    --name Floice ^
    --add-data "CHANGELOG.md;." ^
    --icon build\floice.ico ^
    --hidden-import pystray._win32 ^
    --collect-data sv_ttk ^
    --paths . ^
    scripts\run.pyw || (echo Build failed & pause & exit /b 1)

echo.
echo Done: dist\Floice.exe
