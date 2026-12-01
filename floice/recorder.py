"""Microphone recording: 16 kHz mono int16, encoded to WAV in memory."""

from __future__ import annotations

import io
import logging
import math
import threading
import wave
from dataclasses import dataclass

import numpy as np
import sounddevice as sd

log = logging.getLogger(__name__)

SAMPLE_RATE = 16000
BLOCK = 1600  # 100 ms per callback


class RecorderError(Exception):
    pass


@dataclass
class Recording:
    wav: bytes
    duration: float
    heard_voice: bool


def to_wav(pcm: bytes, sample_rate: int = SAMPLE_RATE) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(pcm)
    return buf.getvalue()


class Recorder:
    def __init__(self, voice_threshold: int = 300, device=None):
        self.voice_threshold = voice_threshold
        self.device = device if device not in ("", None) else None
        self._stream: sd.InputStream | None = None
        self._lock = threading.Lock()
        self._chunks: list[np.ndarray] = []
        self._frames = 0
        self._last_voice_frame = 0
        self.level = 0.0          # 0..1 for the level bar
        self.heard_voice = False

    @property
    def active(self) -> bool:
        return self._stream is not None

    @property
    def elapsed(self) -> float:
        """Seconds of audio captured so far."""
        return self._frames / SAMPLE_RATE

    @property
    def silence_seconds(self) -> float:
        """Seconds since the last block that sounded like speech."""
        return (self._frames - self._last_voice_frame) / SAMPLE_RATE

    def start(self) -> None:
        if self._stream is not None:
            return
        self._chunks = []
        self._frames = 0
        self._last_voice_frame = 0
        self.level = 0.0
        self.heard_voice = False
        try:
            stream = sd.InputStream(
                samplerate=SAMPLE_RATE, channels=1, dtype="int16",
                blocksize=BLOCK, device=self.device, callback=self._callback,
            )
            stream.start()
        except Exception as exc:
            log.exception("Could not open microphone")
            raise RecorderError(
                "Could not open the microphone. Check that one is connected and that "
                "apps are allowed to use it (Windows Settings > Privacy > Microphone)."
            ) from exc
        self._stream = stream
        log.info("Recording started")

    def _callback(self, indata, frames, time_info, status) -> None:  # noqa: ARG002
        if status:
            log.debug("Audio status: %s", status)
        block = indata[:, 0].copy()
        with self._lock:
            self._chunks.append(block)
            self._frames += frames
        if frames:
            rms = float(np.sqrt(np.mean(block.astype(np.float32) ** 2)))
            # Map roughly -60 dBFS..0 dBFS to 0..1 for a lively level bar.
            db = 20 * math.log10(max(rms, 1.0) / 32768.0)
            self.level = min(1.0, max(0.0, (db + 60) / 60))
            if rms >= self.voice_threshold:
                self.heard_voice = True
                self._last_voice_frame = self._frames

    def _close(self) -> None:
        stream, self._stream = self._stream, None
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                log.exception("Error closing audio stream")

    def stop(self) -> Recording | None:
        if self._stream is None:
            return None
        self._close()
        with self._lock:
            chunks, self._chunks = self._chunks, []
        if not chunks:
            return Recording(wav=b"", duration=0.0, heard_voice=False)
        pcm = np.concatenate(chunks).astype(np.int16)
        duration = len(pcm) / SAMPLE_RATE
        log.info("Recording stopped: %.1f s, voice=%s", duration, self.heard_voice)
        return Recording(wav=to_wav(pcm.tobytes()), duration=duration, heard_voice=self.heard_voice)

    def abort(self) -> None:
        if self._stream is None:
            return
        self._close()
        with self._lock:
            self._chunks = []
        log.info("Recording cancelled")
