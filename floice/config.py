"""Settings and data paths. Everything lives in %APPDATA%\\Floice on Windows and in
~/Library/Application Support/Floice on macOS."""

from __future__ import annotations

import copy
import json
import logging
import os

from .platforms import DEFAULT_HOTKEY, system

log = logging.getLogger(__name__)

APP_NAME = "Floice"
APP_DIR = system.app_dir(APP_NAME)
CONFIG_PATH = APP_DIR / "config.json"
HISTORY_PATH = APP_DIR / "history.txt"
LOG_PATH = APP_DIR / "floice.log"

DEFAULTS: dict = {
    # Global shortcut. One key on its own: rctrl, ralt, rshift, lctrl... (Right Option is ralt on a Mac),
    # f1-f24 or capslock. Or a combination: ctrl, alt (Option), shift, win (cmd) plus a key, like ctrl+alt+d.
    "hotkey": DEFAULT_HOTKEY,
    # How the shortcut works:
    #   "toggle": press to start, press again to stop
    #   "hold":   hold it down while you talk, let go to stop
    #   "both":   a quick tap toggles, a longer hold stops when you let go
    "trigger_mode": "hold",
    # In "both" mode, a press longer than this counts as a hold.
    "hold_threshold_seconds": 0.5,
    # Paste the text for you (presses Ctrl+V, or Cmd+V on a Mac, in the active window). The text is still
    # copied to the clipboard too. Turn off to only copy and paste yourself.
    "auto_paste": True,
    # Press Enter after pasting, for example to send a chat message. Off by default.
    # Only happens when the paste itself worked.
    "auto_enter": False,
    # Look of Floice: "dark", "light" or "system" (match Windows or macOS).
    "theme": "dark",
    # Short beeps when recording starts and stops, and on errors.
    "sounds": True,
    # Look for a new Floice version on GitHub when Floice starts.
    "check_updates": True,
    # The version whose "What's new" was last shown (Floice fills this in).
    "last_seen_version": "",
    # Your Groq API key. The GROQ_API_KEY environment variable wins if it is set.
    "api_key": "",
    # whisper-large-v3-turbo (fast, default) or whisper-large-v3 (slower, sometimes more accurate).
    "model": "whisper-large-v3-turbo",
    # "en" for English only. Empty means auto detect (needed for Hinglish), "hi" forces Hindi.
    "language": "en",
    # Example sentence that shows Whisper the writing style you want.
    # For Hinglish, use something like: "Haan, toh is React component mein useEffect add karna hai."
    "prompt_style": None,  # filled in below
    # Words Whisper should spell correctly. Trimmed automatically to fit Whisper's prompt limit.
    "vocabulary": [
        "React", "TypeScript", "JavaScript", "Node.js", "Next.js", "PostgreSQL",
        "Supabase", "Redis", "Docker", "Kubernetes", "JSON", "API", "REST", "GraphQL",
        "GitHub", "VS Code", "Claude", "Claude Code", "ChatGPT", "Python", "npm", "useState",
        "useEffect", "FastAPI", "Tailwind", "MongoDB",
    ],
    # If Whisper writes Hindi words in Devanagari, convert them to romanized Hinglish.
    "romanize_devanagari": True,
    "romanize_model": "openai/gpt-oss-20b",
    # Fix common mishearings of tech words (clod -> Claude, git hub -> GitHub, ...).
    "builtin_fixes": True,
    # Your own fixes for words Whisper keeps getting wrong. Case-insensitive, whole words only.
    "replacements": {
        "super base": "Supabase",
        "post gres": "Postgres",
        "type script": "TypeScript",
    },
    # Remove filler sounds like "um" and "uh" from the text.
    "remove_fillers": True,
    "filler_words": ["um", "umm", "uh", "uhh", "uhm", "erm", "er", "hmm", "mm", "ah"],
    # Cut silence at the start and end, and shorten long pauses before sending (faster upload,
    # fewer made-up words in silent gaps). Pauses longer than max_pause_seconds are shortened.
    "trim_silence": True,
    "max_pause_seconds": 0.6,
    # Remove "stop listening" if you say it at the end.
    "strip_stop_phrase": True,
    # Microphone: null for the system default, or part of the device name, or its number.
    "input_device": None,
    # Recording stops by itself after this many seconds (Groq accepts up to 25 MB).
    "max_recording_seconds": 600,
    # Stop automatically after this many seconds of silence. 0 turns it off.
    "silence_autostop_seconds": 0,
    # Recordings shorter than this are ignored.
    "min_recording_seconds": 0.4,
    # Mic level (0 to 32767) that counts as speech. Raise it if background noise counts as voice.
    "voice_threshold": 300,
    # How long the preview stays on screen, in seconds.
    "preview_seconds": 2.5,
    # Seconds to wait for Groq before giving up.
    "request_timeout": 30,
}


ENGLISH_STYLE = (
    "So I was saying we should add a useEffect hook to this React component, "
    "and optimize the PostgreSQL query. The API response should come back as JSON."
)
HINGLISH_STYLE = (
    "Haan, toh main keh raha tha ki is React component mein useEffect hook add karna hai, "
    "aur PostgreSQL query ko optimize karna padega. API response JSON mein aana chahiye."
)
DEFAULTS["prompt_style"] = ENGLISH_STYLE
TRIGGER_MODES = ("toggle", "hold", "both")


def load_config() -> dict:
    """Read config.json, fill in any missing options and write them back so they are visible."""
    APP_DIR.mkdir(parents=True, exist_ok=True)
    user: dict = {}
    if CONFIG_PATH.is_file():
        try:
            user = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
            if not isinstance(user, dict):
                raise ValueError("top level is not an object")
        except (OSError, ValueError) as exc:
            bad = CONFIG_PATH.with_name("config.invalid.json")
            log.error("config.json could not be read (%s). Moved it to %s and using defaults.", exc, bad)
            try:
                CONFIG_PATH.replace(bad)
            except OSError:
                pass
            user = {}

    # Older versions had an on/off "hold_to_talk" option instead of "trigger_mode".
    changed = False
    if "hold_to_talk" in user:
        if "trigger_mode" not in user:
            user["trigger_mode"] = "both" if user["hold_to_talk"] else "toggle"
        del user["hold_to_talk"]
        changed = True
    if user.get("trigger_mode") not in (None, *TRIGGER_MODES):
        user["trigger_mode"] = "hold"
        changed = True

    # Before 0.3.0 the preview stayed 4 seconds by default; it is 2.5 now. Settings from
    # before 0.3.0 (no "auto_enter" yet) that still have the old default get the new one.
    if "auto_enter" not in user and user.get("preview_seconds") == 4:
        user["preview_seconds"] = 2.5
        changed = True

    cfg = copy.deepcopy(DEFAULTS)
    cfg.update(user)
    if changed or any(k not in user for k in DEFAULTS):
        save_config(cfg)
    return cfg


def save_config(cfg: dict) -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(CONFIG_PATH)


def get_api_key(cfg: dict) -> str:
    return (os.environ.get("GROQ_API_KEY") or cfg.get("api_key") or "").strip()
