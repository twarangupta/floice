"""Floice controller: a small state machine driven by events from a queue.

Threads (hotkey, transcription, later the tray) never touch the UI. They only
put events into `events`; the main thread handles them in `handle()` and calls
`tick()` regularly for timers and the level meter.
"""

from __future__ import annotations

import getpass
import logging
import queue
import sys
import threading
import time
from datetime import datetime
from logging.handlers import RotatingFileHandler

import pyperclip

from . import config
from .hotkey import HotkeyError, HotkeyListener
from .recorder import Recorder, RecorderError, Recording
from .transcriber import TranscribeError, Transcriber

log = logging.getLogger("floice")

IDLE, RECORDING, TRANSCRIBING = "idle", "recording", "transcribing"


# ---------------------------------------------------------------- clipboard and history

class ClipboardError(Exception):
    pass


def clipboard_read() -> str | None:
    """Current clipboard text ('' if empty or not text), or None if it could not be read."""
    for attempt in range(5):
        try:
            return pyperclip.paste()
        except pyperclip.PyperclipException:
            time.sleep(0.05 * (attempt + 1))
    log.warning("Could not read the clipboard")
    return None


def clipboard_write(text: str) -> None:
    for attempt in range(5):
        try:
            pyperclip.copy(text)
            return
        except pyperclip.PyperclipException:
            time.sleep(0.05 * (attempt + 1))
    raise ClipboardError("The clipboard is busy. Try again.")


def append_history(text: str) -> None:
    try:
        config.APP_DIR.mkdir(parents=True, exist_ok=True)
        with open(config.HISTORY_PATH, "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {text}\n")
    except OSError:
        log.exception("Could not write history")


# ---------------------------------------------------------------- UI interface

class ConsoleUI:
    """Stand-in for the overlay: prints what the overlay will show."""

    def __init__(self):
        self._last_meter = 0.0

    def _line(self, text: str) -> None:
        sys.stdout.write("\r" + text.ljust(70) + "\n")
        sys.stdout.flush()

    def show_listening(self) -> None:
        self._line("Listening... (press the hotkey again to stop)")

    def update_listening(self, elapsed: float, level: float) -> None:
        now = time.monotonic()
        if now - self._last_meter < 0.1:
            return
        self._last_meter = now
        bar = "#" * int(level * 30)
        sys.stdout.write(f"\r  {int(elapsed) // 60}:{int(elapsed) % 60:02d}  [{bar:<30}]")
        sys.stdout.flush()

    def show_transcribing(self) -> None:
        self._line("Transcribing...")

    def show_preview(self, text: str) -> None:
        self._line("Copied. Ctrl+V to paste:")
        print("  " + text)

    def show_notice(self, text: str) -> None:
        self._line(text)

    def show_error(self, text: str, can_retry: bool) -> None:
        self._line("Error: " + text + ("  (audio kept for retry)" if can_retry else ""))

    def hide(self) -> None:
        pass


# ---------------------------------------------------------------- controller

class Controller:
    def __init__(self, cfg: dict, api_key: str, ui):
        self.cfg = cfg
        self.api_key = api_key
        self.ui = ui
        self.events: queue.Queue = queue.Queue()
        self.state = IDLE
        self.recorder = Recorder(
            voice_threshold=int(cfg.get("voice_threshold") or 300),
            device=cfg.get("input_device"),
            trim_silence=bool(cfg.get("trim_silence", True)),
            max_pause_seconds=float(cfg.get("max_pause_seconds") or 0.6),
        )
        self._transcriber: Transcriber | None = None
        self._job = 0
        self.last_audio: Recording | None = None   # kept for retry after an error
        self.previous_clipboard: str | None = None  # for undo
        self.last_text: str | None = None

    # ---- called from other threads
    def post(self, *event) -> None:
        self.events.put(event)

    # ---- main thread
    def handle(self, event: tuple) -> None:
        kind = event[0]
        if kind == "hotkey":
            self.toggle()
        elif kind == "cancel":
            self.cancel()
        elif kind == "retry":
            self.retry()
        elif kind == "undo":
            self.undo()
        elif kind == "done":
            self._on_done(*event[1:])
        elif kind == "failed":
            self._on_failed(*event[1:])

    def tick(self) -> None:
        if self.state != RECORDING:
            return
        rec = self.recorder
        self.ui.update_listening(rec.elapsed, rec.level)
        max_s = float(self.cfg.get("max_recording_seconds") or 600)
        silence_s = float(self.cfg.get("silence_autostop_seconds") or 0)
        if rec.elapsed >= max_s:
            log.info("Max recording length reached, stopping")
            self.stop_and_transcribe()
        elif silence_s > 0 and rec.heard_voice and rec.silence_seconds >= silence_s:
            log.info("Silence detected, stopping")
            self.stop_and_transcribe()

    def toggle(self) -> None:
        if self.state == IDLE:
            self.start_recording()
        elif self.state == RECORDING:
            self.stop_and_transcribe()
        else:
            log.info("Hotkey ignored while transcribing")

    def start_recording(self) -> None:
        try:
            self.recorder.start()
        except RecorderError as exc:
            self.ui.show_error(str(exc), can_retry=False)
            return
        self.state = RECORDING
        self.ui.show_listening()

    def cancel(self) -> None:
        if self.state == RECORDING:
            self.recorder.abort()
            self.state = IDLE
            self.ui.hide()

    def stop_and_transcribe(self) -> None:
        rec = self.recorder.stop()
        self.state = IDLE
        if rec is None:
            return
        min_s = float(self.cfg.get("min_recording_seconds") or 0.4)
        if rec.duration < min_s or not rec.heard_voice:
            log.info("Skipped: %.2f s, voice=%s", rec.duration, rec.heard_voice)
            self.ui.show_notice("No speech detected")
            return
        self.last_audio = rec
        self._transcribe(rec)

    def retry(self) -> None:
        if self.state == IDLE and self.last_audio is not None:
            self._transcribe(self.last_audio)

    def _transcribe(self, rec: Recording) -> None:
        if self._transcriber is None:
            self._transcriber = Transcriber(self.cfg, self.api_key)
        self._job += 1
        job = self._job
        self.state = TRANSCRIBING
        self.ui.show_transcribing()
        threading.Thread(target=self._worker, args=(job, rec.wav), name="transcribe", daemon=True).start()

    def _worker(self, job: int, wav: bytes) -> None:
        start = time.perf_counter()
        try:
            text = self._transcriber.process(wav)
        except TranscribeError as exc:
            self.post("failed", job, str(exc))
            return
        except Exception:
            log.exception("Unexpected transcription error")
            self.post("failed", job, "Transcription failed. See floice.log for details.")
            return
        log.info("Transcribed in %.2f s", time.perf_counter() - start)
        self.post("done", job, text)

    def _on_done(self, job: int, text: str) -> None:
        if job != self._job:
            return
        self.state = IDLE
        if not text:
            self.last_audio = None
            self.ui.show_notice("No speech detected")
            return
        append_history(text)
        previous = clipboard_read()
        try:
            clipboard_write(text)
        except ClipboardError as exc:
            self.ui.show_error(f"{exc} The text is saved in history.txt.", can_retry=True)
            return
        self.previous_clipboard = previous
        self.last_text = text
        self.last_audio = None
        self.ui.show_preview(text)

    def _on_failed(self, job: int, message: str) -> None:
        if job != self._job:
            return
        self.state = IDLE
        self.ui.show_error(message, can_retry=self.last_audio is not None)

    def undo(self) -> None:
        """Put back what was on the clipboard before the last transcript."""
        if self.previous_clipboard is None:
            log.info("Nothing to undo")
            return
        try:
            clipboard_write(self.previous_clipboard)
            log.info("Clipboard restored")
        except ClipboardError:
            log.warning("Undo failed: clipboard busy")
        self.previous_clipboard = None


# ---------------------------------------------------------------- startup

def setup_logging(console: bool) -> None:
    config.APP_DIR.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    fh = RotatingFileHandler(config.LOG_PATH, maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    fh.setFormatter(fmt)
    root.addHandler(fh)
    if console and sys.stderr is not None:
        sh = logging.StreamHandler()
        sh.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
        sh.setLevel(logging.WARNING)
        root.addHandler(sh)
    logging.getLogger("httpx").setLevel(logging.WARNING)

    def excepthook(exc_type, exc, tb):
        logging.getLogger("floice").critical("Unhandled error", exc_info=(exc_type, exc, tb))
    sys.excepthook = excepthook


def console_api_key(cfg: dict) -> str:
    key = config.get_api_key(cfg)
    if key:
        return key
    from .transcriber import validate_key
    print("No Groq API key found. Get a free one at https://console.groq.com/keys")
    while True:
        key = getpass.getpass("Paste your Groq API key (hidden) and press Enter: ").strip()
        if not key:
            sys.exit("No key given.")
        ok, msg = validate_key(key)
        if ok:
            cfg["api_key"] = key
            config.save_config(cfg)
            print(f"Key saved to {config.CONFIG_PATH}")
            return key
        print(f"That key did not work: {msg}")


def main() -> None:
    """Step 2 console mode: hotkey, record, transcribe, clipboard, history."""
    setup_logging(console=True)
    cfg = config.load_config()
    api_key = console_api_key(cfg)

    ui = ConsoleUI()
    controller = Controller(cfg, api_key, ui)
    try:
        hotkey = HotkeyListener(cfg["hotkey"], lambda: controller.post("hotkey"))
        hotkey.start()
    except HotkeyError as exc:
        sys.exit(str(exc))

    print(f"Floice is running. Press {cfg['hotkey']} to start and stop dictation. Ctrl+C to quit.")
    print(f"Settings: {config.CONFIG_PATH}")
    try:
        while True:
            try:
                event = controller.events.get(timeout=0.05)
            except queue.Empty:
                event = None
            if event is not None:
                controller.handle(event)
            controller.tick()
    except KeyboardInterrupt:
        print("\nQuitting.")
    finally:
        controller.recorder.abort()
        hotkey.stop()
