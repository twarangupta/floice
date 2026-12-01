"""Settings and data paths. Everything lives in %APPDATA%\\Floice."""

from __future__ import annotations

import copy
import json
import logging
import os
from pathlib import Path

log = logging.getLogger(__name__)

APP_NAME = "Floice"
APP_DIR = Path(os.environ.get("APPDATA") or Path.home()) / APP_NAME
CONFIG_PATH = APP_DIR / "config.json"
HISTORY_PATH = APP_DIR / "history.txt"
LOG_PATH = APP_DIR / "floice.log"

DEFAULTS: dict = {
    # Global shortcut. Modifiers: ctrl, alt, shift, win. Key: a-z, 0-9, f1-f24, space, etc.
    "hotkey": "ctrl+alt+space",
    # Tap the hotkey to start and again to stop. With hold_to_talk on, you can also hold it
    # down while speaking and let go to stop (a hold counts after hold_threshold_seconds).
    "hold_to_talk": True,
    "hold_threshold_seconds": 0.5,
    # Short beeps when recording starts and stops, and on errors.
    "sounds": True,
    # Your Groq API key. The GROQ_API_KEY environment variable wins if it is set.
    "api_key": "",
    # whisper-large-v3-turbo (fast, default) or whisper-large-v3 (slower, sometimes more accurate).
    "model": "whisper-large-v3-turbo",
    # "en" for English only. Empty means auto detect (needed for Hinglish), "hi" forces Hindi.
    "language": "en",
    # Example sentence that shows Whisper the writing style you want.
    # For Hinglish, use something like: "Haan, toh is React component mein useEffect add karna hai."
    "prompt_style": (
        "So I was saying we should add a useEffect hook to this React component, "
        "and optimize the PostgreSQL query. The API response should come back as JSON."
    ),
    # Words Whisper should spell correctly. Trimmed automatically to fit Whisper's prompt limit.
    "vocabulary": [
        "React", "TypeScript", "JavaScript", "Node.js", "Next.js", "PostgreSQL",
        "Supabase", "Redis", "Docker", "Kubernetes", "JSON", "API", "REST", "GraphQL",
        "GitHub", "VS Code", "Claude", "ChatGPT", "Python", "npm", "useState", "useEffect",
    ],
    # If Whisper writes Hindi words in Devanagari, convert them to romanized Hinglish.
    "romanize_devanagari": True,
    "romanize_model": "openai/gpt-oss-20b",
    # Fix words Whisper keeps getting wrong. Case-insensitive, whole words only.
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
    # Microphone: null for the Windows default, or part of the device name, or its number.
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
    "preview_seconds": 4,
    # Seconds to wait for Groq before giving up.
    "request_timeout": 30,
}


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

    cfg = copy.deepcopy(DEFAULTS)
    cfg.update(user)
    if any(k not in user for k in DEFAULTS):
        save_config(cfg)
    return cfg


def save_config(cfg: dict) -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(CONFIG_PATH)


def get_api_key(cfg: dict) -> str:
    return (os.environ.get("GROQ_API_KEY") or cfg.get("api_key") or "").strip()
