# Floice

[![Build](https://github.com/twarangupta/floice/actions/workflows/build.yml/badge.svg)](https://github.com/twarangupta/floice/actions/workflows/build.yml) [![Latest release](https://img.shields.io/github/v/release/twarangupta/floice)](https://github.com/twarangupta/floice/releases/latest)

Voice typing for Windows and Mac. Hold Ctrl+Alt+D (Control+Option+D on a Mac), speak, let go, and your words are pasted where your cursor is.

Works in any app (ChatGPT, Claude, VS Code, Notepad, browsers, chat apps) and gets technical words like React, TypeScript, PostgreSQL and Docker right. Free and open source; you bring your own free Groq key.


## Download

| Your computer | Download |
| --- | --- |
| Windows 10 or 11 | [Download for Windows](https://github.com/twarangupta/floice/releases/latest/download/Floice-Windows-Setup.exe) (installer) |
| Mac with an Apple chip (M1 or newer) | [Download for Mac](https://github.com/twarangupta/floice/releases/latest/download/Floice-Mac.dmg) (.dmg) |

No install on Windows? Get the [portable version](https://github.com/twarangupta/floice/releases/latest/download/Floice-Windows-Portable.exe). Older versions are on the [Releases page](https://github.com/twarangupta/floice/releases).


## Install

First get a free Groq API key at https://console.groq.com/keys (sign in, click "Create API Key", copy it).

### Windows

1. Download Floice-Windows-Setup.exe (link above) and run it. No admin rights needed.
2. Paste your key when Floice asks for it. Done.

Floice is new and not signed with a paid certificate, so you may see two warnings. Both are safe to get past:

- Your browser says the file "isn't commonly downloaded". In Edge, open Downloads, click the ... next to the file, then Keep, then Show more and Keep anyway. In Chrome, click Keep.
- Windows says "Windows protected your PC". Click "More info", then "Run anyway".

Prefer no install? Download Floice-Windows-Portable.exe and run it from anywhere.

### Mac

The Mac version is new. It needs a Mac with an Apple chip (M1 or newer) and macOS 11 or newer.

1. Download Floice-Mac.dmg (link above), open it and drag Floice into Applications.
2. Open Floice from Applications. macOS blocks it the first time because it is not signed with a paid Apple account. Right-click Floice and choose Open, then Open again. If there is no Open button, go to System Settings, Privacy & Security, scroll down and click "Open Anyway" next to Floice.
3. Allow Accessibility when macOS asks (System Settings, Privacy & Security, Accessibility, turn on Floice). Floice needs it to notice the shortcut and to paste. Then quit Floice from the mic icon in the menu bar and open it again.
4. Paste your key when Floice asks for it. The first time you dictate, allow the microphone.


## Use

1. Click into any text box.
2. Hold down Ctrl+Alt+D (Control+Option+D on a Mac) and speak. A small pill with a red mic appears at the bottom of the screen.
3. Let go. Your text is pasted into the text box, and also copied to the clipboard.

Floice never presses Enter, so you can check the text before you send it.

Ctrl+Alt+D is just the default. To use a different shortcut, open Settings, click Change next to the shortcut, and press the keys you want. If you prefer to tap once to start and tap again to stop, change "How it works" in Settings.

Floice removes "um" and "uh", shortens long pauses, and fixes common tech word mistakes (for example "clod" becomes Claude). Every transcript is saved to a history file.

The mic icon near the clock (in the menu bar on a Mac) is the menu: Settings, recent transcripts, history, Start with Windows (Open at login on a Mac) and Quit.


## Settings

Right-click the mic icon (click it on a Mac) and choose Settings. You can change:

- the shortcut (default Ctrl+Alt+D, or Control+Option+D on a Mac) and how it works: hold to talk (default), tap to start and stop, or both
- auto paste, sounds, start at login, and the theme (dark, light or match the system)
- microphone, language (English, or auto detect for Hinglish), and fast or most accurate model
- your own words that Floice should always spell correctly
- your Groq API key

A few extra options, like word replacements, are in config.json (Settings, Account, Open config file). Restart Floice after editing it by hand.


## Privacy

Your recording is sent to Groq to be turned into text, and nowhere else. Audio is never saved to disk. Your key, settings and history stay on your computer, in `%APPDATA%\Floice` on Windows and `~/Library/Application Support/Floice` on a Mac. The key is stored in plain text there, so do not share that folder.


## Troubleshooting

- "Hotkey is already used by another app": pick another shortcut in Settings (the Claude desktop app uses Ctrl+Alt+Space, for example).
- "No speech detected": check the microphone in Settings, Speech, or speak a little closer to it.
- "Could not open the microphone": Windows Settings, Privacy and security, Microphone, allow desktop apps.
- "Groq rate limit reached": the free plan allows about 20 dictations a minute. Wait a moment.
- Text not pasted in some app: apps running as administrator ignore pasted keys. Press Ctrl+V yourself.
- Undo (the X on the preview) only restores text that was on your clipboard before, not images or files.
- Mac, the shortcut or paste does nothing: check System Settings, Privacy & Security, Accessibility. Floice must be on. After updating Floice, turn it off and on again there, then reopen Floice.
- Mac, "Could not open the microphone": System Settings, Privacy & Security, Microphone, turn on Floice.

To uninstall on Windows, use Windows Settings, Apps, Installed apps. On a Mac, turn off Open at login in Settings, quit Floice and drag it from Applications to the Trash. Delete the Floice folder named under Privacy too if you want your settings and history gone.


## Run from source

Needs Python 3.11 or newer. The helper scripts are in the scripts folder.

Windows:

    scripts\setup.bat            creates .venv and installs requirements
    scripts\run.bat              starts Floice in the background
    scripts\run_debug.bat        starts Floice with a console for errors
    scripts\build.bat            builds dist\Floice.exe (portable)
    scripts\build_installer.bat  builds dist\FloiceSetup-<version>.exe (needs Inno Setup 6: winget install JRSoftware.InnoSetup)

Mac:

    scripts/setup.sh             creates .venv and installs requirements
    scripts/run.sh               starts Floice with its messages in Terminal
    scripts/build_mac.sh         builds dist/Floice.app and dist/Floice-<version>-mac.dmg

Built with Python, tkinter, Pillow, pystray, sounddevice and the Groq API. The code is in the floice folder: app.py runs the show, hotkey.py, recorder.py and transcriber.py do the work, overlay.py and settings.py are the UI. Everything that differs between Windows and Mac is in floice/platforms.


## Contributing

Bug reports, ideas and pull requests are welcome. Open an [issue](https://github.com/twarangupta/floice/issues) or read [CONTRIBUTING.md](.github/CONTRIBUTING.md) to get set up. Tests run with `python -m pytest`, and every pull request is built automatically.


## License

MIT. See LICENSE.
