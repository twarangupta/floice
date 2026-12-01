# Floice

Voice typing for Windows. Press a shortcut, speak, press it again, and your words are pasted where your cursor is. They are also on the clipboard, so you can paste them again anywhere.

Floice works in any app: ChatGPT, Claude, VS Code, Notepad, your browser, chat apps. It understands technical words like React, TypeScript, PostgreSQL and Docker.

Floice never presses Enter or sends anything. It only pastes the text into the box you are typing in. If you prefer to paste yourself, turn off "Paste automatically" in Settings and Floice will only copy the text.


## How it works

1. Click into any text box.
2. Press Ctrl+Alt+D and speak. You hear a soft rising chime, and a small pill with a red mic and moving voice bars appears at the bottom of your screen.
3. Press Ctrl+Alt+D again to stop. You hear a falling chime and the pill says "Transcribing".
4. After a second or two the text is pasted where your cursor is, and the pill shows a preview.

The pill never takes focus, so your cursor stays where you were typing. While it is on screen:

- Listening: the X cancels the recording.
- Preview: it stays for about 4 seconds, longer while your mouse is over it. The X undoes the copy and puts back what was on your clipboard before.
- Error: click "Try again" to retry with the same recording, or the X to close it.

Paste automatically (on by default): Floice presses Ctrl+V for you as soon as the text is ready. It pastes into whichever window is active at that moment, so stay in the text box until it appears. The text is still copied to the clipboard as well. Floice never presses Enter, so nothing is sent. Some apps, such as ones running as administrator, ignore pasted keys; then the pill says "Copied" and you press Ctrl+V yourself. To turn auto-paste off, use Settings, General tab.

How the shortcut works is up to you (Settings, General tab):

- Press to start, press again to stop.
- Hold while you talk, let go to stop.
- Both (the default): a quick tap starts and stops, a longer hold stops when you let go.

Tray icon: Floice lives in a microphone icon next to the clock (you may need to click the small arrow to see it). The icon turns red while you are recording. Right-click it to:

- open Settings (or double-click the icon)
- copy one of your last 5 transcripts again (Recent)
- open your history
- turn Start with Windows on or off
- quit Floice

Filler sounds like "um" and "uh" are removed, long pauses are cut out, and if you end with "stop listening" those words are dropped.

Every transcript is also saved to a history file, so nothing is ever lost.


## Get a free Groq API key

Floice uses Groq to turn speech into text. Each user brings their own free key.

1. Go to https://console.groq.com/keys and sign in.
2. Click "Create API Key".
3. Copy the key. It starts with gsk_.

The free plan is plenty for personal use: about 2,000 dictations per day and 20 per minute.


## Install

You need Windows 10 or 11 and a microphone. Floice is free and needs no admin rights.

### Option 1: installer (recommended)

1. Download FloiceSetup.exe from the Releases page of this project on GitHub.
2. Double-click it and follow the steps. You can choose to start Floice with Windows and to add a desktop shortcut.
3. Floice starts when the installer finishes. Later you can open it from the Start menu.

To uninstall, go to Windows Settings, Apps, Installed apps, find Floice and click Uninstall. Your settings and history in %APPDATA%\Floice are kept, so a reinstall picks them up. Delete that folder too if you want everything gone.

### Option 2: portable Floice.exe

If you prefer not to install anything, download Floice.exe from the Releases page, put it anywhere (for example a Floice folder in Documents) and double-click it. It starts a little slower than the installed version.

### "Windows protected your PC"

Windows may show this blue box the first time you run the installer or Floice.exe. It appears because Floice is a free app that is not signed with a paid certificate. Click "More info", then "Run anyway". You only need to do this once.

### Option 3: run from the source code

1. Install Python 3.11 or newer from https://www.python.org/downloads/ (tick "Add python.exe to PATH" during install).
2. Download this project (green "Code" button, then "Download ZIP") and unzip it, or clone it with git.
3. Double-click setup.bat. It creates a private Python environment in a .venv folder and installs what Floice needs. This takes a minute or two the first time.
4. Double-click run.bat to start Floice.

If something is not working, use run_debug.bat instead of run.bat. It does the same thing but keeps a console window open so you can see messages and errors.


## First start

The first time, a small window asks for your Groq API key. Paste it and click Save. Floice checks the key and saves it, so it will not ask again.

Each time Floice starts, a card appears in the middle of the screen saying "Floice is running", then it shrinks into the tray. After that Floice runs quietly in the background with no window.

Press Ctrl+Alt+D anywhere to start dictating. To quit, right-click the mic icon near the clock and choose Quit.

To have Floice start automatically when you log in, right-click the mic icon and tick "Start with Windows".

Only one copy of Floice runs at a time. If you start it again while it is running, it tells you so.


## Settings

Right-click the mic icon near the clock and choose Settings (or double-click the icon). The settings window has three tabs:

- General: your shortcut (click Change and press the new keys), how the shortcut works, appearance (dark, light or match Windows), paste automatically, sounds, Start with Windows, and how long the preview stays.
- Speech: which microphone to use, language (English, or Hinglish with auto detect), fast or most accurate model, filler word and pause clean up, and your own words that Floice should spell correctly.
- Account: your Groq API key, and buttons to open your history and the config file.

Changes apply as soon as you click Save. No restart needed.

Advanced: every option is also stored in this file, which has a few extra ones like word replacements:

    %APPDATA%\Floice\config.json

If you edit the file by hand, restart Floice afterwards (Quit from the tray, then start it again).

All options are listed in the file the first time Floice runs:

| Option | What it does | Default |
|---|---|---|
| hotkey | The shortcut. Use ctrl, alt, shift, win plus a key, for example "ctrl+alt+f9" | ctrl+alt+d |
| trigger_mode | "toggle" (press to start and stop), "hold" (hold while you talk) or "both" | both |
| hold_threshold_seconds | In "both" mode, how long a press must be to count as a hold | 0.5 |
| auto_paste | Paste the text for you (presses Ctrl+V in the active window). The text is still copied too | true |
| theme | Look of the pill, settings and tray menu: "dark", "light" or "system" (match Windows) | dark |
| sounds | Chimes when recording starts, stops and on errors | true |
| preview_seconds | How long the preview stays on screen | 4 |
| api_key | Your Groq key. The GROQ_API_KEY environment variable is used instead if it is set | empty |
| model | whisper-large-v3-turbo (fast) or whisper-large-v3 (slower, sometimes more accurate) | whisper-large-v3-turbo |
| language | "en" for English. Empty means auto detect | en |
| prompt_style | An example sentence showing the style of text you want | an English tech sentence |
| vocabulary | Words you want spelled correctly, like product or library names | common tech terms |
| builtin_fixes | Fix common mishearings of tech words, like "clod" to Claude or "git hub" to GitHub | true |
| replacements | Your own fixes for words that keep coming out wrong, for example "super base": "Supabase" | a few examples |
| remove_fillers | Remove "um", "uh" and similar sounds | true |
| filler_words | The list of filler sounds to remove | um, uh, hmm and more |
| trim_silence | Cut silence at the start and end and shorten long pauses | true |
| max_pause_seconds | Pauses longer than this are shortened to this length | 0.6 |
| strip_stop_phrase | Remove "stop listening" if you say it at the end | true |
| input_device | Which microphone to use. null means the Windows default. You can also put part of the mic name | null |
| max_recording_seconds | Recording stops on its own after this long | 600 (10 minutes) |
| silence_autostop_seconds | Stop on its own after this many seconds of silence. 0 means off | 0 |
| min_recording_seconds | Shorter recordings are ignored | 0.4 |
| voice_threshold | How loud a sound must be to count as speech. Raise it in a noisy room | 300 |
| romanize_devanagari | If Hindi words come out in Devanagari, convert them to Latin letters | true |
| romanize_model | The Groq model used for that conversion | openai/gpt-oss-20b |
| request_timeout | Seconds to wait for Groq | 30 |

Tip: if a word keeps coming out wrong, add the correct spelling to vocabulary first. If that is not enough, add a replacement.

Floice also fixes common mishearings of tech words on its own, for example "clod" to Claude, "git hub" to GitHub, "type script" to TypeScript, "post gres sequel" to PostgreSQL and "chat GPT" to ChatGPT. It only fixes words that are not normal English, so "cloud" stays "cloud". Mixed-case words from your vocabulary also get their exact spelling back, for example POSTgreSQL becomes PostgreSQL.


## Hinglish

Floice is set to English by default. To dictate in Hinglish (Hindi mixed with English):

1. Set "language" to "" (empty) so the language is detected automatically.
2. Change "prompt_style" to a Hinglish sentence written in Latin letters, for example:
   "Haan, toh is React component mein useEffect add karna hai, aur API ko fix karna padega."

Whisper sometimes writes Hindi words in Devanagari script. When "romanize_devanagari" is on, Floice sends that text to a small Groq language model that rewrites only the Hindi words in Latin letters. English words and technical terms are kept as they are. If that step fails, you get the original text.


## Your files

Everything Floice stores is in %APPDATA%\Floice:

- config.json: your settings and API key
- history.txt: every transcript with date and time
- floice.log: a log for troubleshooting
- sounds: the chime sound files

To remove Floice completely: untick "Start with Windows" in the tray menu, quit Floice, then delete Floice.exe (or the project folder) and the %APPDATA%\Floice folder.


## Privacy

Your recording is sent to Groq's servers to be turned into text. If Hindi needs converting, the text is also sent to Groq. Nothing is sent anywhere else, and Floice has no accounts, tracking or servers of its own. Audio is never saved to disk. See Groq's privacy policy at https://groq.com/privacy-policy for how they handle data.

Your API key is stored in plain text in config.json on your computer. Do not share that file.


## Troubleshooting

"The hotkey is already used by another app"
Another program uses your shortcut (for example the Claude desktop app uses Ctrl+Alt+Space). Floice opens Settings so you can pick another one: click Change, press the new keys, then Save.

"No speech detected"
The recording was too short or too quiet. Check that the right microphone is the Windows default, or set "input_device". In a quiet setup you can lower "voice_threshold" to around 150.

"Could not open the microphone"
Go to Windows Settings, Privacy and security, Microphone, and turn on microphone access for desktop apps.

"Groq rejected the API key"
Create a new key at https://console.groq.com/keys and put it in config.json (or delete the api_key value and Floice will ask again).

"Groq rate limit reached"
You hit the free plan limit. Wait a minute and try again.

Undo only works with text. If you had an image or file on the clipboard before dictating, it cannot be brought back.


## For developers

Project layout:

- floice/app.py: the controller and state machine, startup
- floice/hotkey.py: global shortcut using the Windows RegisterHotKey API
- floice/recorder.py: microphone recording and silence trimming
- floice/transcriber.py: Groq calls and text cleanup
- floice/config.py: settings and file paths
- floice/overlay.py: the floating pill and startup card (tkinter + Pillow, never takes focus)
- floice/tray.py: tray icon and menu
- floice/settings.py: the settings window (tkinter with the Sun Valley theme)
- floice/startup.py: Start with Windows (HKCU Run key)
- floice/paste.py: optional auto-paste (SendInput Ctrl+V)
- floice/sounds.py: start, stop and error chimes
- tools/poc.py: compares Whisper settings on one recording
- tools/make_icon.py: draws the app icon for the build

Run from source with a console:

    .venv\Scripts\python -m floice

Run without a console (what run.bat does):

    .venv\Scripts\pythonw run.pyw

Build the portable Floice.exe (needs setup.bat first):

    build.bat

The result is dist\Floice.exe.

Build the installer (also needs Inno Setup 6, free: winget install JRSoftware.InnoSetup):

    build_installer.bat

The result is dist\FloiceSetup-<version>.exe. The installer script is installer\floice.iss. To check that a build works, run it with a self-test that writes a report:

    dist\Floice.exe --selftest selftest.json


## License

MIT. See LICENSE.
