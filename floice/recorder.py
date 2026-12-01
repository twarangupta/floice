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

from .platforms import MIC_PRIVACY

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


def compress_silence(blocks: list, rms: list, threshold: float,
                     max_pause: float = 0.6, pad: float = 0.3) -> np.ndarray:
    """Drop silence at the start and end, and shorten long pauses to `max_pause` seconds.

    Works on the 100 ms blocks from the recorder. Blocks within `pad` seconds of speech
    are always kept so soft word starts and endings are not clipped. Shorter audio means
    a faster upload and fewer made-up words in long silent gaps.
    """
    n = len(blocks)
    if n == 0:
        return np.zeros(0, dtype=np.int16)
    block_s = max(len(blocks[0]), 1) / SAMPLE_RATE
    pad_n = max(1, round(pad / block_s))
    pause_n = max(1, round(max_pause / block_s))
    soft = threshold * 0.6  # a bit below the voice level, to keep quiet syllables
    voiced = [r >= soft for r in rms]
    if not any(voiced):
        return np.concatenate(blocks).astype(np.int16)

    keep = [False] * n
    for i, v in enumerate(voiced):
        if v:
            for j in range(max(0, i - pad_n), min(n, i + pad_n + 1)):
                keep[j] = True

    out, gap = [], 0
    first = keep.index(True)
    last = n - 1 - keep[::-1].index(True)
    for i in range(first, last + 1):
        if keep[i]:
            gap = 0
            out.append(blocks[i])
        else:
            gap += 1
            if gap <= pause_n:  # keep a short natural pause so Whisper still punctuates
                out.append(blocks[i])
    return np.concatenate(out).astype(np.int16)


def to_wav(pcm: bytes, sample_rate: int = SAMPLE_RATE) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(pcm)
    return buf.getvalue()


def refresh_devices() -> None:
    """Re-read the list of microphones, so one plugged in after Floice started is found."""
    try:
        sd._terminate()
        sd._initialize()
    except Exception:
        log.debug("Could not refresh the microphone list", exc_info=True)


def resolve_device(name: str | None) -> int | None:
    """The device number for a microphone saved by name, or None for the system default.

    Windows lists every mic once per audio system (MME, DirectSound, WASAPI, WDM-KS),
    all with the same name, so the name alone is ambiguous. Pick the entry from the
    same audio system as the default mic (the one Settings lists)."""
    if not name:
        return None
    try:
        devices = sd.query_devices()
        default_api = sd.query_devices(kind="input")["hostapi"]
    except Exception:
        log.debug("Could not list microphones", exc_info=True)
        return None
    inputs = [(i, d) for i, d in enumerate(devices) if d["max_input_channels"] > 0]
    for match in (lambda d: d["name"] == name and d["hostapi"] == default_api,
                  lambda d: d["name"] == name,
                  lambda d: name.lower() in d["name"].lower() and d["hostapi"] == default_api):
        for i, d in inputs:
            if match(d):
                return i
    log.warning("Microphone %r not found, using the default one", name)
    return None


class Recorder:
    def __init__(self, voice_threshold: int = 300, device=None,
                 trim_silence: bool = True, max_pause_seconds: float = 0.6):
        self.voice_threshold = voice_threshold
        self.trim_silence = trim_silence
        self.max_pause_seconds = max_pause_seconds
        self.device = device if device not in ("", None) else None
        self._stream: sd.InputStream | None = None
        self._lock = threading.Lock()
        self._chunks: list[np.ndarray] = []
        self._rms: list[float] = []
        self._frames = 0
        self._skip_frames = 0
        self._last_voice_frame = 0
        self.level = 0.0          # 0..1 for the level bar
        self.heard_voice = False
        self.device_name = ""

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

    def start(self, skip_seconds: float = 0.0) -> None:
        """Start recording. `skip_seconds` of audio at the start are thrown away
        (used so the start beep is not recorded)."""
        if self._stream is not None:
            return
        self._skip_frames = int(skip_seconds * SAMPLE_RATE)
        self._chunks = []
        self._rms = []
        self._frames = 0
        self._last_voice_frame = 0
        self.level = 0.0
        self.heard_voice = False
        refresh_devices()
        device = resolve_device(self.device)
        try:
            try:
                stream = self._open(device)
            except Exception:
                if device is None:
                    raise
                log.exception("Could not open %r, trying the default microphone", self.device)
                device = None
                stream = self._open(None)
        except Exception as exc:
            log.exception("Could not open microphone")
            raise RecorderError(
                "Could not open the microphone. Check that one is connected and that "
                f"apps are allowed to use it ({MIC_PRIVACY})."
            ) from exc
        self._stream = stream
        try:
            self.device_name = sd.query_devices(device if device is not None else sd.default.device[0])["name"]
        except Exception:
            self.device_name = ""
        log.info("Recording started (%s)", self.device_name or "default microphone")

    def _open(self, device):
        stream = sd.InputStream(
            samplerate=SAMPLE_RATE, channels=1, dtype="int16",
            blocksize=BLOCK, device=device, callback=self._callback,
        )
        try:
            stream.start()
        except Exception:
            stream.close()
            raise
        return stream

    def _callback(self, indata, frames, time_info, status) -> None:  # noqa: ARG002
        if status:
            log.debug("Audio status: %s", status)
        if self._skip_frames > 0:
            self._skip_frames -= frames
            return
        block = indata[:, 0].copy()
        rms = float(np.sqrt(np.mean(block.astype(np.float32) ** 2))) if frames else 0.0
        with self._lock:
            self._chunks.append(block)
            self._rms.append(rms)
            self._frames += frames
        if frames:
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
            rms, self._rms = self._rms, []
        if not chunks:
            return Recording(wav=b"", duration=0.0, heard_voice=False)
        duration = sum(len(c) for c in chunks) / SAMPLE_RATE
        if self.trim_silence and self.heard_voice:
            pcm = compress_silence(chunks, rms, self.voice_threshold, self.max_pause_seconds)
        else:
            pcm = np.concatenate(chunks).astype(np.int16)
        log.info("Recording stopped: %.1f s (%.1f s sent), voice=%s",
                 duration, len(pcm) / SAMPLE_RATE, self.heard_voice)
        return Recording(wav=to_wav(pcm.tobytes()), duration=duration, heard_voice=self.heard_voice)

    def abort(self) -> None:
        if self._stream is None:
            return
        self._close()
        with self._lock:
            self._chunks = []
            self._rms = []
        log.info("Recording cancelled")
