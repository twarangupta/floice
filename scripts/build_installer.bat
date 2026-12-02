@echo off
rem Builds the installer dist\FloiceSetup-<version>.exe (free tools only: PyInstaller + Inno Setup 6).
rem Install Inno Setup once with:  winget install JRSoftware.InnoSetup
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
    echo .venv not found. Run scripts\setup.bat first.
    pause
    exit /b 1
)

set "ISCC="
for %%P in ("%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" "%ProgramFiles%\Inno Setup 6\ISCC.exe" "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe") do (
    if exist %%P set "ISCC=%%~P"
)
if not defined ISCC (
    echo Inno Setup 6 was not found. Install it with:  winget install JRSoftware.InnoSetup
    pause
    exit /b 1
)

set "VERSION="
for /f "usebackq delims=" %%V in (`.venv\Scripts\python.exe -c "import floice; print(floice.__version__)"`) do set "VERSION=%%V"
if not defined VERSION set "VERSION=0.1.0"
echo Version %VERSION%

".venv\Scripts\python.exe" -m pip install --upgrade pyinstaller || (echo Could not install PyInstaller & pause & exit /b 1)
".venv\Scripts\python.exe" tools\make_icon.py build\floice.ico || (echo Could not create the icon & pause & exit /b 1)

rem Folder build (starts faster than the single-file exe).
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onedir --windowed ^
    --name Floice ^
    --add-data "CHANGELOG.md;." ^
    --icon build\floice.ico ^
    --hidden-import pystray._win32 ^
    --collect-data sv_ttk ^
    --distpath dist ^
    --paths . ^
    scripts\run.pyw || (echo Build failed & pause & exit /b 1)

"%ISCC%" /DAppVersion=%VERSION% installer\floice.iss || (echo Installer build failed & pause & exit /b 1)

echo.
echo Done: dist\FloiceSetup-%VERSION%.exe
