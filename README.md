# Floice

Voice typing for Windows. Press a shortcut, speak, press it again, and your words are on the clipboard, ready to paste anywhere with Ctrl+V.

Floice works in any app: ChatGPT, Claude, VS Code, Notepad, your browser, chat apps. It understands technical words like React, TypeScript, PostgreSQL and Docker.

Floice never types or pastes for you. It only copies the text. You decide where and when to paste.

> Status: early version. Everything below works today. A settings window for the API key, start with Windows and a one-click .exe are coming next.


## How it works

1. Click into any text box.
2. Press Ctrl+Alt+D and speak. You hear a soft rising chime, and a small pill with a red mic and moving voice bars appears at the bottom of your screen.
3. Press Ctrl+Alt+D again to stop. You hear a falling chime and the pill says "Transcribing".
4. After a second or two the text is copied and the pill shows a preview. Press Ctrl+V to paste it.

The pill never takes focus, so your cursor stays where you were typing. While it is on screen:

- Listening: the X cancels the recording.
- Preview: it stays for about 4 seconds, longer while your mouse is over it. The X undoes the copy and puts back what was on your clipboard before.
- Error: click "Click here to try again" to retry with the same recording, or the X to close it.

Hold to talk: you can also hold Ctrl+Alt+D down while you speak and let go when you are done. A quick tap starts and stops, a hold stops when you let go. Holding the shortcut does not type a space into your app, because Windows keeps registered shortcuts for Floice.

Tray icon: Floice shows a microphone icon next to the clock (you may need to click the small arrow to see it). Right-click it to:

- copy one of your last 5 transcripts again (Recent)
- open your history or settings
- quit Floice

Filler sounds like "um" and "uh" are removed, long pauses are cut out, and if you end with "stop listening" those words are dropped.

Every transcript is also saved to a history file, so nothing is ever lost.


## What you need

- Windows 10 or 11
- A microphone
- Python 3.11 or newer, from https://www.python.org/downloads/ (tick "Add python.exe to PATH" during install)
- A free Groq API key (see below)


## Get a free Groq API key

Floice uses Groq to turn speech into text. Each user uses their own free key.

1. Go to https://console.groq.com/keys and sign in.
2. Click "Create API Key".
3. Copy the key. It starts with gsk_.

The free plan is plenty for personal use: about 2,000 dictations per day and 20 per minute.


## Install

1. Download this project (green "Code" button, then "Download ZIP") and unzip it, or clone it with git.
2. Double-click setup.bat. It creates a private Python environment in a .venv folder and installs what Floice needs. This takes a minute or two the first time.


## Start Floice

Double-click run.bat. Floice starts in the background with no window. Look for the mic icon near the clock (you may need to click the small arrow to see it).

The first time, a small window asks for your Groq API key. Paste it and click Save. Floice checks the key and saves it, so it will not ask again.

Then press Ctrl+Alt+D anywhere to start dictating.

To quit, right-click the mic icon near the clock and choose Quit.

Only one copy of Floice runs at a time. If you start it again while it is running, it tells you so.

If something is not working, use run_debug.bat instead. It does the same thing but keeps a console window open so you can see messages and errors.


## Settings

Settings are in this file:

    %APPDATA%\Floice\config.json

To open it, press Win+R, paste %APPDATA%\Floice and press Enter. Open config.json in Notepad, change what you want, save, and restart Floice.

All options are listed in the file the first time Floice runs:

| Option | What it does | Default |
|---|---|---|
| hotkey | The shortcut. Use ctrl, alt, shift, win plus a key, for example "ctrl+alt+f9" | ctrl+alt+d |
| hold_to_talk | Also allow holding the shortcut while you speak, and letting go to stop | true |
| hold_threshold_seconds | How long a press must be to count as a hold | 0.5 |
| sounds | Chimes when recording starts, stops and on errors | true |
| preview_seconds | How long the preview stays on screen | 4 |
| api_key | Your Groq key. The GROQ_API_KEY environment variable is used instead if it is set | empty |
| model | whisper-large-v3-turbo (fast) or whisper-large-v3 (slower, sometimes more accurate) | whisper-large-v3-turbo |
| language | "en" for English. Empty means auto detect | en |
| prompt_style | An example sentence showing the style of text you want | an English tech sentence |
| vocabulary | Words you want spelled correctly, like product or library names | common tech terms |
| replacements | Fix words that keep coming out wrong, for example "super base": "Supabase" | a few examples |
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

To remove Floice completely, delete the project folder and that folder.


## Privacy

Your recording is sent to Groq's servers to be turned into text. If Hindi needs converting, the text is also sent to Groq. Nothing is sent anywhere else, and Floice has no accounts, tracking or servers of its own. Audio is never saved to disk. See Groq's privacy policy at https://groq.com/privacy-policy for how they handle data.

Your API key is stored in plain text in config.json on your computer. Do not share that file.


## Troubleshooting

"The hotkey is already used by another app"
Another program uses your shortcut (for example the Claude desktop app uses Ctrl+Alt+Space). Change "hotkey" in config.json, for example to "ctrl+alt+f9", and restart Floice.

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

- floice/app.py: the controller and state machine
- floice/hotkey.py: global shortcut using the Windows RegisterHotKey API
- floice/recorder.py: microphone recording and silence trimming
- floice/transcriber.py: Groq calls and text cleanup
- floice/config.py: settings and file paths
- floice/tray.py: tray icon and menu
- floice/sounds.py: start, stop and error chimes
- floice/overlay.py: the floating pill (tkinter, never takes focus)
- tools/poc.py: compares Whisper settings on one recording

Run from source with a console:

    .venv\Scripts\python -m floice

Run without a console (what run.bat does):

    .venv\Scripts\pythonw run.pyw


## License

MIT. See LICENSE.
