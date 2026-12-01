# Contributing to Floice

Thanks for helping. Bug reports, ideas and pull requests are all welcome.


## Report a bug or ask for a feature

Open an issue at https://github.com/twarangupta/floice/issues and pick "Bug report" or "Feature idea". The form asks for the few things we need.

For bugs, the log helps a lot: press Win+R, type %APPDATA%\Floice and press Enter, then open floice.log. Never paste your API key (it starts with gsk_) into an issue.

Security problems: please do not open a public issue. See SECURITY.md.


## Set up the code

You need Windows 10 or 11 and Python 3.11 or newer.

    git clone https://github.com/twarangupta/floice.git
    cd floice
    scripts\setup.bat
    .venv\Scripts\python -m pip install -r requirements-dev.txt

Run it with a console so you see errors:

    scripts\run_debug.bat

Run the tests (no microphone or API key needed):

    .venv\Scripts\python -m pytest -q

Build locally if you want to try the exe or the installer:

    scripts\build.bat              dist\Floice.exe
    scripts\build_installer.bat    dist\FloiceSetup-<version>.exe (needs Inno Setup 6)


## Where things are

    floice/app.py          controller, state machine and startup
    floice/hotkey.py       global shortcut (Windows RegisterHotKey, no keyboard hooks)
    floice/recorder.py     microphone recording and silence trimming
    floice/transcriber.py  Groq calls and text clean-up (fillers, tech word fixes)
    floice/paste.py        auto paste (Ctrl+V via SendInput)
    floice/overlay.py      the floating pill (tkinter + Pillow, never takes focus)
    floice/settings.py     settings window
    floice/theme.py        colours for dark and light
    floice/tray.py         tray icon and menu
    floice/config.py       settings file and defaults
    tests/                 pytest tests
    scripts/               setup, run and build scripts
    installer/floice.iss   Inno Setup script
    tools/poc.py           compares Whisper settings on one recording
    .github/               this guide, security policy, issue forms and the build workflow


## Pull requests

1. Fork the repo and create a branch from dev.
2. Keep the change focused on one thing.
3. Add or update a test in tests/ when you change behaviour that can be tested without hardware (text clean-up, settings, hotkey parsing).
4. Run the tests, and try the change with scripts\run_debug.bat if it touches the mic, hotkey or UI.
5. Open the pull request against dev. GitHub Actions runs the tests and builds the installer for every pull request.

Changes are merged into dev first, then into main after they have been tried on a real machine.


## Guidelines

- Keep Floice light: no accounts, servers, databases, Electron or Qt.
- Floice must never press Enter or submit anything for the user. Auto paste only presses Ctrl+V.
- The overlay must never take keyboard focus.
- Never log or store API keys anywhere except config.json.
- User-facing text and docs: plain, simple language, sentence case.


## Releases

Releases are automatic. When the version in floice/__init__.py is raised and that change reaches main, GitHub Actions builds the installer and the portable exe and publishes a release. Every other push to main still builds both files, and you can download them from the run's Artifacts.
