# Floice

[![Build](https://github.com/twarangupta/floice/actions/workflows/build.yml/badge.svg)](https://github.com/twarangupta/floice/actions/workflows/build.yml) [![Latest release](https://img.shields.io/github/v/release/twarangupta/floice)](https://github.com/twarangupta/floice/releases/latest)

Voice typing for Windows. Hold Ctrl+Alt+D, speak, let go, and your words are pasted where your cursor is.

Works in any app (ChatGPT, Claude, VS Code, Notepad, browsers, chat apps) and gets technical words like React, TypeScript, PostgreSQL and Docker right. Free and open source; you bring your own free Groq key.


## Install

1. Get a free Groq API key at https://console.groq.com/keys (sign in, click "Create API Key", copy it).
2. Download FloiceSetup.exe from the [Releases page](https://github.com/twarangupta/floice/releases) and run it. No admin rights needed.
3. Paste your key when Floice asks for it. Done.

Floice is new and not signed with a paid certificate, so you may see two warnings. Both are safe to get past:

- Your browser says the file "isn't commonly downloaded". In Edge, open Downloads, click the ... next to the file, then Keep, then Show more and Keep anyway. In Chrome, click Keep.
- Windows says "Windows protected your PC". Click "More info", then "Run anyway".

Prefer no install? Download the portable Floice.exe from the same page and run it from anywhere.


## Use

1. Click into any text box.
2. Hold down Ctrl+Alt+D and speak. A small pill with a red mic appears at the bottom of the screen.
3. Let go. Your text is pasted into the text box, and also copied to the clipboard.

Floice never presses Enter, so you can check the text before you send it.

Ctrl+Alt+D is just the default. To use a different shortcut, open Settings, click Change next to the shortcut, and press the keys you want. If you prefer to tap once to start and tap again to stop, change "How it works" in Settings.

Floice removes "um" and "uh", shortens long pauses, and fixes common tech word mistakes (for example "clod" becomes Claude). Every transcript is saved to a history file.

The mic icon near the clock is the menu: Settings, recent transcripts, history, Start with Windows and Quit.


## Settings

Right-click the mic icon and choose Settings. You can change:

- the shortcut (default Ctrl+Alt+D) and how it works: hold to talk (default), tap to start and stop, or both
- auto paste, sounds, Start with Windows, and the theme (dark, light or match Windows)
- microphone, language (English, or auto detect for Hinglish), and fast or most accurate model
- your own words that Floice should always spell correctly
- your Groq API key

A few extra options, like word replacements, are in `%APPDATA%\Floice\config.json` (Settings, Account, Open config file). Restart Floice after editing it by hand.


## Privacy

Your recording is sent to Groq to be turned into text, and nowhere else. Audio is never saved to disk. Your key, settings and history stay on your PC in `%APPDATA%\Floice`. The key is stored in plain text there, so do not share that folder.


## Troubleshooting

- "Hotkey is already used by another app": pick another shortcut in Settings (the Claude desktop app uses Ctrl+Alt+Space, for example).
- "No speech detected": check the microphone in Settings, Speech, or speak a little closer to it.
- "Could not open the microphone": Windows Settings, Privacy and security, Microphone, allow desktop apps.
- "Groq rate limit reached": the free plan allows about 20 dictations a minute. Wait a moment.
- Text not pasted in some app: apps running as administrator ignore pasted keys. Press Ctrl+V yourself.
- Undo (the X on the preview) only restores text that was on your clipboard before, not images or files.

To uninstall, use Windows Settings, Apps, Installed apps. Delete `%APPDATA%\Floice` too if you want your settings and history gone.


## Run from source

Needs Python 3.11 or newer. The helper scripts are in the scripts folder:

    scripts\setup.bat            creates .venv and installs requirements
    scripts\run.bat              starts Floice in the background
    scripts\run_debug.bat        starts Floice with a console for errors
    scripts\build.bat            builds dist\Floice.exe (portable)
    scripts\build_installer.bat  builds dist\FloiceSetup-<version>.exe (needs Inno Setup 6: winget install JRSoftware.InnoSetup)

Built with Python, tkinter, Pillow, pystray, sounddevice and the Groq API. The code is in the floice folder: app.py runs the show, hotkey.py, recorder.py and transcriber.py do the work, overlay.py and settings.py are the UI.


## Contributing

Bug reports, ideas and pull requests are welcome. Open an [issue](https://github.com/twarangupta/floice/issues) or read [CONTRIBUTING.md](.github/CONTRIBUTING.md) to get set up. Tests run with `python -m pytest`, and every pull request is built automatically.


## License

MIT. See LICENSE.
