# Contributing to Floice

Thanks for helping. Bug reports, ideas and pull requests are all welcome.


## Report a bug or ask for a feature

Open an issue at https://github.com/twarangupta/floice/issues and pick "Bug report" or "Feature idea". The form asks for the few things we need.

For bugs, the log helps a lot: press Win+R, type %APPDATA%\Floice and press Enter, then open floice.log. Never paste your API key (it starts with gsk_) into an issue.

Security problems: please do not open a public issue. See SECURITY.md.


## Set up the code

You need Windows 10 or 11, or a Mac with an Apple chip, and Python 3.11 or newer.

    git clone https://github.com/twarangupta/floice.git
    cd floice
    scripts\setup.bat
    .venv\Scripts\python -m pip install -r requirements-dev.txt

Run it with a console so you see errors:

    scripts\run_debug.bat

On a Mac, use scripts/setup.sh, then .venv/bin/python -m pip install -r requirements-dev.txt, and start Floice with scripts/run.sh. macOS asks Terminal for the microphone and Accessibility permissions while you run from source.

Run the tests (no microphone or API key needed):

    .venv\Scripts\python -m pytest -q

Build locally if you want to try the exe or the installer:

    scripts\build.bat              dist\Floice.exe
    scripts\build_installer.bat    dist\FloiceSetup-<version>.exe (needs Inno Setup 6)
    scripts/build_mac.sh           dist/Floice-<version>-mac.dmg (on a Mac)


## Where things are

    floice/app.py          controller, state machine and startup
    floice/hotkey.py       global shortcut (picks the Windows or Mac version)
    floice/recorder.py     microphone recording and silence trimming
    floice/transcriber.py  Groq calls and text clean-up (fillers, tech word fixes)
    floice/paste.py        auto paste (Ctrl+V on Windows, Cmd+V on a Mac)
    floice/overlay.py      the floating pill (tkinter + Pillow, never takes focus)
    floice/settings.py     settings window
    floice/theme.py        colours for dark and light
    floice/tray.py         tray icon and menu
    floice/config.py       settings file and defaults
    floice/platforms/      everything that differs between Windows and Mac:
                           windows.py and mac.py (messages, start at login, sounds,
                           overlay window), win_ and mac_ hotkey and paste
    tests/                 pytest tests
    scripts/               setup, run and build scripts
    installer/floice.iss   Inno Setup script
    tools/poc.py           compares Whisper settings on one recording
    .github/               this guide, security policy, issue forms and the build workflow


## Pull requests

1. Fork the repo and create a branch from dev.
2. Keep the change focused on one thing.
3. Add or update a test in tests/ when you change behaviour that can be tested without hardware (text clean-up, settings, hotkey parsing).
4. Run the tests, and try the change with scripts\run_debug.bat (scripts/run.sh on a Mac) if it touches the mic, hotkey or UI. Keep platform code in floice/platforms.
5. Open the pull request against dev. GitHub Actions runs the tests and builds the installer for every pull request.

Changes are merged into dev first, then into main after they have been tried on a real machine.


## Guidelines

- Keep Floice light: no accounts, servers, databases, Electron or Qt.
- Floice must never press Enter or submit anything unless the user turned on "Press Enter after pasting" (off by default). Auto paste only presses Ctrl+V (Cmd+V on a Mac).
- The overlay must never take keyboard focus.
- Never log or store API keys anywhere except config.json.
- User-facing text and docs: plain, simple language, sentence case.


## Releases

Releases are automatic. Add a few short lines for the new version at the top of CHANGELOG.md (Floice shows them as "What's new", and the tests fail without them). When the version in floice/__init__.py is raised and that change reaches main, GitHub Actions builds the Windows installer, the portable exe and the Mac .dmg and publishes a release. Every other push to main still builds all three, and you can download them from the run's Artifacts.
