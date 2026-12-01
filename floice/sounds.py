"""Short start, stop and error tones, played without blocking."""

from __future__ import annotations

import logging
import math
import struct
import winsound

from . import config
from .recorder import to_wav

log = logging.getLogger(__name__)

RATE = 22050
VERSION = 1  # bump to regenerate the files after changing the tones
TONES = {
    "start": (660, 880),   # rising: listening
    "stop": (880, 660),    # falling: got it
    "error": (330, 262),   # low: something went wrong
}


def make_tone(freqs: tuple[int, ...], note_s: float = 0.07, volume: float = 0.22) -> bytes:
    samples: list[int] = []
    n = int(RATE * note_s)
    attack, release = RATE * 0.005, RATE * 0.025
    for f in freqs:
        for i in range(n):
            env = min(1.0, i / attack, (n - i) / release)
            samples.append(int(32767 * volume * env * math.sin(2 * math.pi * f * i / RATE)))
    return to_wav(struct.pack(f"<{len(samples)}h", *samples), sample_rate=RATE)


class Sounds:
    def __init__(self, enabled: bool = True):
        self.enabled = enabled
        self.paths = {name: config.APP_DIR / "sounds" / f"{name}_v{VERSION}.wav" for name in TONES}
        if enabled:
            self._write_files()

    def _write_files(self) -> None:
        # winsound cannot play from memory without blocking, so the tones live in small files.
        try:
            for name, path in self.paths.items():
                if not path.is_file():
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(make_tone(TONES[name]))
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
