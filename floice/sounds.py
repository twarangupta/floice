"""Soft start, stop and error chimes, played without blocking."""

from __future__ import annotations

import logging
import math
import struct
import winsound

from . import config
from .recorder import to_wav

log = logging.getLogger(__name__)

RATE = 44100
VERSION = 2  # bump to regenerate the files after changing the sounds

# Each sound is a list of (start time s, frequency Hz, loudness) notes.
SOUNDS = {
    "start": [(0.00, 659.3, 0.8), (0.07, 987.8, 1.0)],   # E5 then B5: rising, "listening"
    "stop": [(0.00, 987.8, 0.9), (0.07, 659.3, 0.8)],    # B5 then E5: falling, "got it"
    "error": [(0.00, 392.0, 0.9), (0.12, 311.1, 0.9)],   # G4 then Eb4: low, "something went wrong"
}
LENGTH = {"start": 0.26, "stop": 0.30, "error": 0.42}


def make_chime(notes: list[tuple[float, float, float]], length: float, volume: float = 0.20) -> bytes:
    """Bell-like notes: a sine with two soft overtones and a quick fade, like a light tap on glass."""
    n = int(RATE * length)
    buf = [0.0] * n
    for start, freq, loud in notes:
        first = int(start * RATE)
        for i in range(first, n):
            t = (i - first) / RATE
            attack = min(1.0, t / 0.004)
            body = math.exp(-t / 0.075)
            tone = (math.sin(2 * math.pi * freq * t)
                    + 0.28 * math.exp(-t / 0.03) * math.sin(2 * math.pi * freq * 2.0 * t)
                    + 0.10 * math.exp(-t / 0.02) * math.sin(2 * math.pi * freq * 3.01 * t))
            buf[i] += loud * attack * body * tone
    peak = max(abs(x) for x in buf) or 1.0
    fade = int(RATE * 0.01)
    samples = []
    for i, x in enumerate(buf):
        tail = min(1.0, (n - i) / fade)
        samples.append(int(32767 * volume * tail * x / peak))
    return to_wav(struct.pack(f"<{len(samples)}h", *samples), sample_rate=RATE)


class Sounds:
    def __init__(self, enabled: bool = True):
        self.enabled = enabled
        self.paths = {name: config.APP_DIR / "sounds" / f"{name}_v{VERSION}.wav" for name in SOUNDS}
        if enabled:
            self._write_files()

    def _write_files(self) -> None:
        # winsound cannot play from memory without blocking, so the sounds live in small files.
        try:
            for name, path in self.paths.items():
                if not path.is_file():
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(make_chime(SOUNDS[name], LENGTH[name]))
        except OSError:
            log.exception("Could not write sound files, sounds are off")
            self.enabled = False

    def play(self, name: str) -> None:
        if not self.enabled:
            return
        try:
            winsound.PlaySound(
                str(self.paths[name]),
                winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT,
            )
        except Exception:
            log.debug("Could not play sound %s", name, exc_info=True)
