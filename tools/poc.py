"""Floice proof of concept: compare Groq Whisper settings on the same audio.

Usage (from the project folder, after scripts/setup.bat):
    .venv\\Scripts\\python tools\\poc.py                 record from the mic until Enter
    .venv\\Scripts\\python tools\\poc.py --file x.wav    reuse an existing recording

The recording is saved as tools/last_recording.wav so you can rerun it with
--file tools\\last_recording.wav without speaking again.

The API key comes from the GROQ_API_KEY environment variable, then from
%APPDATA%\\Floice\\config.json, otherwise you are asked for it (not saved).
"""

from __future__ import annotations

import argparse
import getpass
import io
import json
import os
import re
import sys
import time
import wave
from pathlib import Path

SAMPLE_RATE = 16000
HERE = Path(__file__).resolve().parent
DEFAULT_WAV = HERE / "last_recording.wav"

VOCAB = [
    "React", "TypeScript", "JavaScript", "Node.js", "Next.js", "PostgreSQL",
    "Supabase", "Redis", "Docker", "Kubernetes", "JSON", "API", "REST",
    "GraphQL", "GitHub", "VS Code", "Claude", "ChatGPT", "Python", "npm",
    "useState", "useEffect", "frontend", "backend", "deploy", "commit",
]

TECH_PROMPT = "Technical notes about software development. Vocabulary: " + ", ".join(VOCAB) + "."

# Writing the prompt itself in romanized Hinglish nudges Whisper to answer in
# the same style (Latin script) instead of switching to Devanagari or translating.
HINGLISH_PROMPT = (
    "Haan, toh main keh raha tha ki is React component mein useEffect hook add karna hai, "
    "aur PostgreSQL query ko optimize karna padega. API response JSON mein aana chahiye. "
    "Theek hai? Vocabulary: " + ", ".join(VOCAB) + "."
)

DEVANAGARI = re.compile("[\u0900-\u097F]")
ROMANIZE_MODEL = "openai/gpt-oss-20b"
ROMANIZE_INSTRUCTION = (
    "You transliterate text. The user text is a speech transcript in Hinglish "
    "(Hindi mixed with English). Rewrite ONLY the words written in Devanagari "
    "script into romanized Hinglish (Latin letters, the way Indians type Hindi "
    "in chats, for example 'kya', 'hai', 'karna'). Keep all English words, "
    "technical terms, numbers and punctuation exactly as they are. Do not "
    "translate, do not summarise, do not add anything. Output only the text."
)


def clip_prompt(text: str, max_chars: int = 600) -> str:
    """Rough guard for Whisper's 224 token prompt limit (about 3 to 4 chars per token)."""
    if len(text) <= max_chars:
        return text
    cut = text[:max_chars]
    return cut[: cut.rfind(",")] + "." if "," in cut else cut


def get_api_key() -> str:
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if key:
        return key
    cfg = Path(os.environ.get("APPDATA", "")) / "Floice" / "config.json"
    if cfg.is_file():
        try:
            key = json.loads(cfg.read_text(encoding="utf-8")).get("api_key", "").strip()
        except (OSError, ValueError):
            key = ""
        if key:
            return key
    key = getpass.getpass("Groq API key (input hidden, not saved): ").strip()
    if not key:
        sys.exit("No API key given.")
    return key


def record_until_enter() -> bytes:
    import numpy as np
    import sounddevice as sd

    chunks: list = []

    def callback(indata, frames, time_info, status):  # noqa: ARG001
        chunks.append(indata.copy())

    print("Recording... speak now, then press Enter to stop.")
    start = time.perf_counter()
    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16", callback=callback):
        input()
    duration = time.perf_counter() - start
    if not chunks:
        sys.exit("No audio captured. Check your microphone.")
    audio = np.concatenate(chunks)
    peak = int(np.abs(audio).max())
    print(f"Recorded {duration:.1f} s, peak level {peak} of 32767.")
    if peak < 300:
        print("Warning: the recording is very quiet. Is the right mic selected?")
    return to_wav(audio.tobytes())


def to_wav(pcm: bytes) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(pcm)
    return buf.getvalue()


def wav_seconds(data: bytes) -> float:
    with wave.open(io.BytesIO(data), "rb") as w:
        return w.getnframes() / float(w.getframerate())


def romanize(client, text: str) -> str:
    resp = client.chat.completions.create(
        model=ROMANIZE_MODEL,
        messages=[
            {"role": "system", "content": ROMANIZE_INSTRUCTION},
            {"role": "user", "content": text},
        ],
        temperature=0,
        reasoning_effort="low",
        max_completion_tokens=2048,
    )
    return (resp.choices[0].message.content or "").strip()


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare Groq Whisper settings on one clip.")
    parser.add_argument("--file", help="Use an existing WAV/MP3/M4A file instead of recording.")
    parser.add_argument("--no-romanize", action="store_true",
                        help="Skip the Devanagari to Hinglish romanization check.")
    args = parser.parse_args()

    try:
        from groq import Groq
    except ImportError:
        sys.exit("The groq package is missing. Run scripts/setup.bat first.")

    api_key = get_api_key()

    if args.file:
        path = Path(args.file)
        audio = path.read_bytes()
        filename = path.name
    else:
        audio = record_until_enter()
        DEFAULT_WAV.write_bytes(audio)
        filename = DEFAULT_WAV.name
        print(f"Saved {DEFAULT_WAV}")

    if filename.lower().endswith(".wav"):
        try:
            print(f"Audio length: {wav_seconds(audio):.1f} s")
        except wave.Error:
            pass
    print(f"File size: {len(audio) / 1024:.0f} KB\n")

    client = Groq(api_key=api_key)

    runs = [
        ("1. turbo + tech prompt", "transcribe",
         dict(model="whisper-large-v3-turbo", prompt=clip_prompt(TECH_PROMPT))),
        ("2. turbo + Hinglish prompt", "transcribe",
         dict(model="whisper-large-v3-turbo", prompt=clip_prompt(HINGLISH_PROMPT))),
        ("3. large-v3 language=hi", "transcribe",
         dict(model="whisper-large-v3", language="hi", prompt=clip_prompt(HINGLISH_PROMPT))),
        ("4. large-v3 language=en + Hinglish prompt", "transcribe",
         dict(model="whisper-large-v3", language="en", prompt=clip_prompt(HINGLISH_PROMPT))),
        ("5. large-v3 translate to English", "translate",
         dict(model="whisper-large-v3", prompt=clip_prompt(TECH_PROMPT))),
    ]

    for label, kind, params in runs:
        print("=" * 72)
        print(label)
        print("-" * 72)
        endpoint = client.audio.transcriptions if kind == "transcribe" else client.audio.translations
        t0 = time.perf_counter()
        try:
            result = endpoint.create(
                file=(filename, audio),
                temperature=0,
                response_format="json",
                **params,
            )
        except Exception as exc:  # show the error and continue with the next setting
            print(f"ERROR after {time.perf_counter() - t0:.2f} s: {exc}\n")
            continue
        elapsed = time.perf_counter() - t0
        text = (result.text or "").strip()
        print(text if text else "(empty)")
        print(f"\n[{elapsed:.2f} s]")

        if DEVANAGARI.search(text):
            print("[contains Devanagari]")
            if not args.no_romanize:
                t1 = time.perf_counter()
                try:
                    roman = romanize(client, text)
                    print(f"Romanized ({ROMANIZE_MODEL}, {time.perf_counter() - t1:.2f} s):")
                    print(roman)
                except Exception as exc:
                    print(f"Romanize failed: {exc}")
        print()

    print("Done. Paste everything above back into the chat.")


if __name__ == "__main__":
    main()
