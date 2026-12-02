# Floice

[![Build](https://github.com/twarangupta/floice/actions/workflows/build.yml/badge.svg)](https://github.com/twarangupta/floice/actions/workflows/build.yml) [![Latest release](https://img.shields.io/github/v/release/twarangupta/floice)](https://github.com/twarangupta/floice/releases/latest)

**Download:** [Windows](https://github.com/twarangupta/floice/releases/latest/download/Floice-Windows-Setup.exe) · [Mac](https://github.com/twarangupta/floice/releases/latest/download/Floice-Mac.dmg) · Mac with Homebrew: `brew install --cask twarangupta/floice/floice` · [install steps](#download)

Voice typing for Windows and Mac. Hold the Left Alt key (Right Option on a Mac), speak, let go, and your words are pasted where your cursor is.

Works in any app (ChatGPT, Claude, VS Code, Notepad, browsers, chat apps) and gets technical words like React, TypeScript, PostgreSQL and Docker right. Free and open source; you bring your own free Groq key.


## Download

| Your computer | Download |
| --- | --- |
| Windows 10 or 11 | [Download for Windows](https://github.com/twarangupta/floice/releases/latest/download/Floice-Windows-Setup.exe) |
| Mac with an Apple chip (M1 or newer) | [Download for Mac](https://github.com/twarangupta/floice/releases/latest/download/Floice-Mac.dmg) |
| Mac, with Homebrew | `brew install --cask twarangupta/floice/floice` |

Then follow the 3 or 4 steps for your computer below. It takes about two minutes.


## Install on Windows

1. Open the file you downloaded. If Windows says "Windows protected your PC", click "More info", then "Run anyway".
2. Floice asks for a Groq key. Get one free at https://console.groq.com/keys (sign in, click "Create API Key", copy it) and paste it in.
3. Done. Click into any text box, hold Left Alt, speak, and let go.

If your browser warns that the file "isn't commonly downloaded", choose Keep (in Edge: Downloads, the ... next to the file, Keep, Show more, Keep anyway). Floice is new and not signed with a paid certificate, so these warnings are expected.

No install wanted? Use the [portable version](https://github.com/twarangupta/floice/releases/latest/download/Floice-Windows-Portable.exe) instead. Older versions are on the [Releases page](https://github.com/twarangupta/floice/releases).


## Install on Mac

Needs a Mac with an Apple chip (M1 or newer) and macOS 11 or newer.

1. Open the file you downloaded and drag Floice into Applications. (With Homebrew, `brew install --cask twarangupta/floice/floice` does this step for you.)
2. Open Floice from Applications. macOS says "Floice" Not Opened, because Floice is not signed with a paid Apple account. Click Done, then open System Settings, Privacy & Security, scroll down and click "Open Anyway" next to Floice. Enter your Mac password and click Open Anyway again. You only do this the first time.
3. When asked, allow Accessibility: System Settings, Privacy & Security, Accessibility, turn on Floice. Then quit Floice from the mic icon in the menu bar and open it again.
4. Floice asks for a Groq key. Get one free at https://console.groq.com/keys and paste it in. Allow the microphone the first time you speak.

Done. Click into any text box, hold Right Option, speak, and let go.


## Use

1. Click into any text box.
2. Hold down Left Alt (Right Option on a Mac) and speak. A small pill with a red mic appears at the bottom of the screen. It also shows which microphone is used.
3. Let go. Your text is pasted into the text box, and also copied to the clipboard.

Changed your mind while speaking? Press any other key (Esc, a letter, anything but Shift, Ctrl, Alt or Win) while still holding the shortcut, or click the X on the pill. Nothing is sent or pasted.

Floice does not press Enter, so you can check the text before you send it. If you want chat messages sent right away, turn on "Press Enter after pasting" in Settings.

Left Alt is just the default. Using it in a normal combination, like Alt+Tab, still works and does not start dictation. To use a different shortcut, open Settings, click Change next to the shortcut, and press one key (like F8), a combination (like Ctrl+Alt+D), or the middle or a side mouse button, so you can dictate without touching the keyboard. A mouse button used as the shortcut no longer does its normal job (like Back in a browser). If you prefer to tap once to start and tap again to stop, change "How it works" in Settings.

Floice removes "um" and "uh", shortens long pauses, and fixes common tech word mistakes (for example "clod" becomes Claude). Every transcript is saved to a history file.

The mic icon near the clock (in the menu bar on a Mac) is the menu: Settings, recent transcripts, history, What's new, Start with Windows (Open at login on a Mac) and Quit.


## Settings

Right-click the mic icon (click it on a Mac) and choose Settings. On a Mac you can also open Floice again from Applications while it runs. You can change:

- the shortcut (default Left Alt, or Right Option on a Mac) and how it works: hold to talk (default), tap to start and stop, or both
- auto paste, pressing Enter after pasting (off by default), how long the text stays on screen (2.5 seconds by default), sounds, start at login, and the theme (dark, light or match the system)
- microphone (Automatic switches to headphones or earbuds when you connect them), language (English, or auto detect for Hinglish), and fast or most accurate model
- your own words that Floice should always spell correctly
- your Groq API key

A few extra options, like word replacements, are in config.json (Settings, Account, Open config file). Restart Floice after editing it by hand.


## Updates

When a new version is out, Floice tells you when it starts, lists what changed, and offers "Update now". One click downloads it, installs it and opens Floice again. Your key, settings and history are kept. You can also check from the mic icon menu, "Check for updates". After updating, Floice shows a short "What's new" once; the full list is under "What's new" in the menu and in [CHANGELOG.md](CHANGELOG.md).

On a Mac, macOS may ask you to allow Accessibility again after an update, because Floice is not signed with a paid Apple account. Floice opens the right settings page and starts the shortcut by itself once it is on.


## Privacy

Your recording is sent to Groq to be turned into text, and nowhere else. Audio is never saved to disk. Your key, settings and history stay on your computer, in `%APPDATA%\Floice` on Windows and `~/Library/Application Support/Floice` on a Mac. The key is stored in plain text there, so do not share that folder.


## Troubleshooting

- "Hotkey is already used by another app": pick another shortcut in Settings (the Claude desktop app uses Ctrl+Alt+Space, for example).
- "No speech detected": check which microphone the recording pill shows. Pick another one in Settings, Speech, or set it to Automatic.
- Wrong microphone after connecting earbuds: set Microphone to Automatic in Settings, Speech. A mic picked by hand always wins.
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
