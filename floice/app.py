"""Floice controller: a small state machine driven by events from a queue.

Threads (hotkey, transcription, later the tray) never touch the UI. They only
put events into `events`; the main thread handles them in `handle()` and calls
`tick()` regularly for timers and the level meter.
"""

from __future__ import annotations

import logging
import queue
import sys
import threading
import re
import time
from collections import deque
from datetime import datetime
from logging.handlers import RotatingFileHandler

import pyperclip

from . import config
from .hotkey import HotkeyError, HotkeyListener
from .platforms import IS_MAC, PASTE_KEYS, SETTINGS_HOW, THIS_COMPUTER, TRAY_PLACE, pretty_hotkey, system
from .recorder import Recorder, RecorderError, Recording, default_mic_name, short_mic_name
from .sounds import Sounds
from .transcriber import TranscribeError, Transcriber

log = logging.getLogger("floice")

IDLE, RECORDING, TRANSCRIBING = "idle", "recording", "transcribing"
RECENT_COUNT = 5


# ---------------------------------------------------------------- clipboard and history

class ClipboardError(Exception):
    pass


def clipboard_read() -> str | None:
    """Current clipboard text ('' if empty or not text), or None if it could not be read."""
    for attempt in range(5):
        try:
            text = pyperclip.paste()
            return text if text is not None else ""  # macOS gives None when the clipboard is empty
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


_HISTORY_LINE = re.compile(r"^\[[^\]]+\] (.+)$")


def load_recent(count: int = RECENT_COUNT) -> list[str]:
    """Last `count` transcripts from history.txt, newest first."""
    try:
        with open(config.HISTORY_PATH, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 64_000))
            lines = f.read().decode("utf-8", errors="ignore").splitlines()
    except OSError:
        return []
    texts = [m.group(1) for m in map(_HISTORY_LINE.match, lines) if m]
    return texts[::-1][:count]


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

    def show_listening(self, mic: str = "") -> None:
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

    def show_preview(self, text: str, pasted: bool = False) -> None:
        self._line("Pasted (also on the clipboard):" if pasted else f"Copied. {PASTE_KEYS} to paste:")
        print("  " + text)

    def show_notice(self, text: str) -> None:
        self._line(text)

    def show_error(self, text: str, can_retry: bool) -> None:
        self._line("Error: " + text + ("  (audio kept for retry)" if can_retry else ""))

    def hide(self) -> None:
        pass


class MultiUI:
    """Sends every UI call to several UIs (the overlay and the console)."""

    def __init__(self, *uis):
        self.uis = uis

    def __getattr__(self, name):
        def call(*args, **kwargs):
            for ui in self.uis:
                getattr(ui, name)(*args, **kwargs)
        return call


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
        self._last_mic = ""
        self._watcher = None
        self._job = 0
        self.last_audio: Recording | None = None   # kept for retry after an error
        self.previous_clipboard: str | None = None  # for undo
        self.last_text: str | None = None
        self.sounds = Sounds(bool(cfg.get("sounds", True)))
        self.recent: deque[str] = deque(load_recent(), maxlen=RECENT_COUNT)
        self.tray = None            # set by main() once the tray icon exists
        self.quit_requested = False
        self._press_started = False  # this hotkey press started the recording (hold-to-talk)

    # ---- called from other threads
    def post(self, *event) -> None:
        self.events.put(event)

    # ---- main thread
    def handle(self, event: tuple) -> None:
        kind = event[0]
        if kind == "hotkey":
            self.on_press()
        elif kind == "hotkey_interrupt":
            # Another key was pressed while recording (or a one-key shortcut was used in a
            # combination like Alt+Tab): drop the recording quietly, nothing is pasted.
            if self.state == RECORDING:
                log.info("Another key pressed, recording cancelled")
                self.cancel()
        elif kind == "hotkey_release":
            self._watch_keys(False)  # other keys only cancel while the shortcut is held
            self.on_release(event[1])
        elif kind == "paste_failed":
            if self.last_text == event[1]:
                from .paste import skip_reason
                if skip_reason() == "permission":
                    self.ui.show_error(
                        f"Copied. Press {PASTE_KEYS} to paste. To paste automatically, turn on "
                        "Floice in System Settings, Privacy & Security, Accessibility, then reopen Floice.",
                        can_retry=False)
                else:
                    self.ui.show_preview(event[1])  # fall back to "Copied. Ctrl+V to paste"
        elif kind == "copy_recent":
            self.copy_recent(event[1])
        elif kind == "quit":
            self.quit_requested = True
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

    @property
    def trigger_mode(self) -> str:
        mode = self.cfg.get("trigger_mode", "hold")
        return mode if mode in config.TRIGGER_MODES else "hold"

    def on_press(self) -> None:
        """A press starts recording; in toggle and both modes a press while recording stops it."""
        self._press_started = False
        if self.state == IDLE:
            self.start_recording()
            self._press_started = self.state == RECORDING
        elif self.state == RECORDING:
            self.stop_and_transcribe()
        else:
            log.info("Hotkey ignored while transcribing")

    def on_release(self, held: float) -> None:
        """Letting go of the shortcut: stops in hold mode, and in both mode after a long press."""
        started, self._press_started = self._press_started, False
        if not started or self.state != RECORDING:
            return
        mode = self.trigger_mode
        threshold = float(self.cfg.get("hold_threshold_seconds") or 0.5)
        if mode == "hold" or (mode == "both" and held >= threshold):
            log.info("Hotkey released after %.1f s, stopping", held)
            self.stop_and_transcribe()

    def _set_tray_recording(self, recording: bool) -> None:
        if self.tray is not None:
            self.tray.set_recording(recording)

    def start_recording(self) -> None:
        self.sounds.play("start")
        try:
            # Skip the first 0.25 s so the start beep is not in the recording.
            self.recorder.start(skip_seconds=0.25 if self.sounds.enabled else 0.0)
        except RecorderError as exc:
            self.sounds.play("error")
            self.ui.show_error(str(exc), can_retry=False)
            return
        self.state = RECORDING
        self._set_tray_recording(True)
        self._watch_keys(True)
        try:
            from .paste import remember_target
            remember_target()  # before our pill appears
        except Exception:
            log.debug("Could not remember the paste target", exc_info=True)
        mic = short_mic_name(getattr(self.recorder, "device_name", ""))
        if mic and self._last_mic and mic != self._last_mic:
            log.info("Microphone changed to %s", mic)
        self._last_mic = mic
        self.ui.show_listening(mic)
        if self.tray is not None:
            self.tray.set_mic(mic)

    def _watch_keys(self, on: bool) -> None:
        """While the shortcut is held, any other key (not a modifier, not the shortcut)
        cancels the recording. Starts with the recording, stops when the shortcut is let go."""
        watcher, self._watcher = self._watcher, None
        if watcher is not None:
            try:
                watcher.stop()
            except Exception:
                log.debug("Could not stop the key watch", exc_info=True)
        if on:
            try:
                from .hotkey import KeyWatcher
                self._watcher = KeyWatcher(self.cfg["hotkey"], lambda: self.post("hotkey_interrupt"))
                self._watcher.start()
            except Exception:
                log.debug("Could not watch keys while recording", exc_info=True)
                self._watcher = None

    def cancel(self) -> None:
        self._watch_keys(False)
        if self.state == RECORDING:
            self.recorder.abort()
            self.state = IDLE
            self._set_tray_recording(False)
            self.ui.hide()

    def stop_and_transcribe(self) -> None:
        self._watch_keys(False)
        rec = self.recorder.stop()
        self.state = IDLE
        self._set_tray_recording(False)
        if rec is None:
            return
        self.sounds.play("stop")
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
        self.recent.appendleft(text)
        if self.tray is not None:
            self.tray.refresh()
        if self.cfg.get("auto_paste", True):
            self.ui.show_preview(text, pasted=True)
            threading.Thread(target=self._paste_worker, args=(text,), name="paste", daemon=True).start()
        else:
            self.ui.show_preview(text)

    def _paste_worker(self, text: str) -> None:
        from .paste import paste_now, press_enter
        ok = paste_now()
        if not ok:
            self.post("paste_failed", text)
        elif self.cfg.get("auto_enter", False):
            time.sleep(0.12)  # let the app take in the pasted text first
            if press_enter():
                log.info("Auto Enter pressed")

    def _on_failed(self, job: int, message: str) -> None:
        if job != self._job:
            return
        self.state = IDLE
        self.sounds.play("error")
        self.ui.show_error(message, can_retry=self.last_audio is not None)

    def copy_recent(self, text: str) -> None:
        previous = clipboard_read()
        try:
            clipboard_write(text)
        except ClipboardError as exc:
            self.ui.show_error(str(exc), can_retry=False)
            return
        self.previous_clipboard = previous
        self.ui.show_notice(f"Copied from recent. {PASTE_KEYS} to paste.")

    def undo(self) -> None:
        """Put back what was on the clipboard before the last transcript."""
        if self.previous_clipboard is None:
            log.info("Nothing to undo")
            return
        try:
            clipboard_write(self.previous_clipboard)
            log.info("Clipboard restored")
            self.ui.show_notice("Undone. Your previous clipboard is back.")
        except ClipboardError:
            log.warning("Undo failed: clipboard busy")
            self.ui.show_error("Could not undo: the clipboard is busy.", can_retry=False)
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


# ---------------------------------------------------------------- startup helpers

HAS_CONSOLE = sys.stdout is not None  # False when started with pythonw (scripts/run.bat)


def say(text: str) -> None:
    if HAS_CONSOLE:
        print(text)


def show_message(title: str, text: str, error: bool = False) -> None:
    """A native message box, so problems are visible even without a console."""
    say(text)
    system.show_message(title, text, error)


def already_running() -> bool:
    return system.already_running()


def ask_api_key(root, cfg: dict) -> str | None:
    """Small window asking for the Groq key. Checks it with Groq and saves it. None if cancelled."""
    import tkinter as tk
    import webbrowser

    from .transcriber import check_key_in_background

    result: dict = {"key": None}
    win = tk.Toplevel(root)
    win.title("Floice: Groq API key")
    win.resizable(False, False)
    win.attributes("-topmost", True)
    pad = {"padx": 16}
    size = round(10 * system.UI_FONT_SCALE)
    font = (system.UI_FONT_FALLBACK, size)

    tk.Label(win, text="Floice needs a free Groq API key to turn speech into text.",
             font=(system.UI_FONT_FALLBACK, size, "bold") if "strong" in system.UI_BOLD
             else (system.UI_FONTS["strong"][-1], size)).pack(anchor="w", pady=(16, 4), **pad)
    link = tk.Label(win, text="Get one at console.groq.com/keys", fg="#2563eb", cursor="hand2", font=font)
    link.pack(anchor="w", **pad)
    link.bind("<Button-1>", lambda _e: webbrowser.open("https://console.groq.com/keys"))
    tk.Label(win, text=f"Paste it here (it is saved on {THIS_COMPUTER} only):", font=font).pack(anchor="w", pady=(12, 4), **pad)
    entry = tk.Entry(win, show="\u2022", width=52, font=font)
    entry.pack(anchor="w", **pad)
    status = tk.Label(win, text="", fg="#b91c1c", font=font)
    status.pack(anchor="w", pady=(6, 0), **pad)
    buttons = tk.Frame(win)
    buttons.pack(anchor="e", pady=(8, 16), padx=16)

    def save(_event=None):
        key = entry.get().strip()
        if not key:
            status.config(text="Please paste your key first.")
            return
        if str(save_button["state"]) == "disabled":
            return  # a check is already running
        status.config(text="Checking the key with Groq...", fg="#555555")
        save_button.config(state="disabled")

        def checked(ok, msg):
            if not ok:
                save_button.config(state="normal")
                status.config(text=f"That key did not work: {msg}", fg="#b91c1c")
                return
            cfg["api_key"] = key
            config.save_config(cfg)
            result["key"] = key
            win.destroy()

        check_key_in_background(win, key, checked)

    tk.Button(buttons, text="Cancel", width=10, command=win.destroy).pack(side="right", padx=(8, 0))
    save_button = tk.Button(buttons, text="Save", width=10, command=save, default="active")
    save_button.pack(side="right")
    entry.bind("<Return>", save)
    win.protocol("WM_DELETE_WINDOW", win.destroy)
    win.update_idletasks()
    x = (win.winfo_screenwidth() - win.winfo_width()) // 2
    y = (win.winfo_screenheight() - win.winfo_height()) // 3
    win.geometry(f"+{x}+{y}")
    system.activate_app()
    win.focus_force()
    entry.focus_set()
    root.wait_window(win)
    system.release_front()
    return result["key"]


def show_update_window(root, release: dict, runtime: "Runtime") -> None:
    """'Floice X is available' with one Update button."""
    import tkinter as tk

    from . import __version__, updater

    if getattr(show_update_window, "_open", None) is not None:
        try:
            show_update_window._open.lift()
            return
        except tk.TclError:
            pass
    win = tk.Toplevel(root)
    show_update_window._open = win
    win.title("Floice update")
    win.resizable(False, False)
    win.attributes("-topmost", True)
    size = round(10 * system.UI_FONT_SCALE)
    font = (system.UI_FONT_FALLBACK, size)
    bold = (system.UI_FONT_FALLBACK, size, "bold")
    tk.Label(win, text=f"Floice {release['version']} is available", font=bold).pack(anchor="w", padx=16, pady=(16, 2))
    notes = release.get("notes") or []
    if notes:
        from .whatsnew import as_text
        lines = as_text(notes, with_headings=len(notes) > 1).splitlines()
        if len(lines) > 12:
            lines = lines[:11] + ["… and more (see What's new after the update)"]
        tk.Label(win, text="\n".join(lines), font=font, justify="left", wraplength=460).pack(
            anchor="w", padx=16, pady=(6, 6))
    tk.Label(win, text=f"You have {__version__}. Your settings, key and history are kept.",
             font=font).pack(anchor="w", padx=16)
    if IS_MAC:
        tk.Label(win, text="After the update, macOS may ask you to allow Accessibility again.",
                 font=font).pack(anchor="w", padx=16, pady=(4, 0))
    status = tk.Label(win, text="", font=font, fg="#555555")
    status.pack(anchor="w", padx=16, pady=(6, 0))
    buttons = tk.Frame(win)
    buttons.pack(anchor="e", padx=16, pady=(8, 16))
    progress = {"value": None, "result": None, "error": None}

    def close():
        show_update_window._open = None
        win.destroy()
        system.release_front()

    def later():
        runtime.cfg["update_dismissed"] = release["version"]
        config.save_config(runtime.cfg)
        close()

    def work():
        try:
            progress["result"] = updater.start_install(release, lambda f: progress.__setitem__("value", f))
        except Exception as exc:
            log.exception("Update failed")
            progress["error"] = exc

    def poll():
        if progress["error"] is not None:
            status.config(text="The update could not be downloaded. Try again later.", fg="#b91c1c")
            update_button.config(state="normal")
            return
        if progress["result"] == "quit":
            status.config(text="Installing. Floice will open again in a moment.")
            log.info("Quitting to install the update")
            win.after(400, lambda: runtime.controller.post("quit"))
            return
        if progress["result"] == "page":
            close()
            return
        if progress["value"] is not None:
            status.config(text=f"Downloading... {int(progress['value'] * 100)}%")
        win.after(150, poll)

    def update():
        update_button.config(state="disabled")
        later_button.config(state="disabled")
        status.config(text="Downloading...", fg="#555555")
        threading.Thread(target=work, name="update", daemon=True).start()
        win.after(150, poll)

    later_button = tk.Button(buttons, text="Later", width=10, command=later)
    later_button.pack(side="right", padx=(8, 0))
    update_button = tk.Button(buttons, text="Update now", width=12, command=update, default="active")
    update_button.pack(side="right")
    win.protocol("WM_DELETE_WINDOW", close)
    win.update_idletasks()
    x = (win.winfo_screenwidth() - win.winfo_width()) // 2
    y = (win.winfo_screenheight() - win.winfo_height()) // 3
    win.geometry(f"+{x}+{y}")
    system.activate_app()
    win.focus_force()


def selftest(out_path: str) -> None:
    """Used to check a build: import and touch every dependency, write the results to a file."""
    import json
    results: dict = {}

    def check(name, fn):
        try:
            results[name] = fn() or "ok"
        except Exception as exc:  # report, do not crash
            results[name] = f"FAILED: {exc!r}"

    def audio():
        import sounddevice as sd
        dev = sd.query_devices(kind="input")["name"]
        rec = Recorder()
        rec.start()
        time.sleep(0.3)
        rec.stop()
        return f"ok ({dev})"

    def tk_check():
        import tkinter as tk
        r = tk.Tk()
        r.withdraw()
        r.destroy()

    def tray_backend():
        import pystray
        return pystray.Icon.__module__

    check("groq", lambda: __import__("groq").__version__)

    def groq_network():
        # A made-up key: Groq must answer "rejected". "Can't reach Groq" means the
        # built app cannot make HTTPS calls (certificates, network).
        from .transcriber import validate_key
        start = time.monotonic()
        ok, msg = validate_key("gsk_selftest_not_a_real_key", timeout=15)
        if "rejected" not in msg:
            raise RuntimeError(msg)
        return f"ok ({time.monotonic() - start:.1f} s)"

    check("groq_network", groq_network)
    check("audio", audio)
    check("tkinter", tk_check)
    check("pystray", tray_backend)
    check("pillow", lambda: __import__("floice.tray", fromlist=["make_icon"]).make_icon().size and "ok")
    check("pyperclip", lambda: type(clipboard_read()).__name__)
    check("sounds", lambda: Sounds(True).enabled and "ok")
    def theme():
        import tkinter as tk
        import sv_ttk
        r = tk.Tk()
        r.withdraw()
        sv_ttk.set_theme("dark", r)
        r.destroy()

    check("settings_theme", theme)

    def overlay():
        import gc
        import tkinter as tk
        from .overlay import Overlay
        r = tk.Tk()
        r.withdraw()
        o = Overlay(r, on_cancel=lambda: None, on_undo=lambda: None, on_retry=lambda: None)
        o.show_listening()
        o.update_listening(1.0, 0.5)
        o.step()
        o.show_preview("Hello from the self-test", pasted=True)
        o.step()
        o.hide()
        o.close()
        r.destroy()
        result = f"ok ({o.fps} fps, rgba={o.window.rgba})"
        del o, r
        gc.collect()  # free Tk objects here, not later on another thread
        return result

    def hotkey_backend():
        from .hotkey import HotkeyListener, parse_hotkey
        parse_hotkey("ctrl+alt+d")
        return HotkeyListener.__module__

    def tray():
        from .tray import Tray

        class Stub:
            recent = ["Hello"]

            def post(self, *event):
                pass

        t = Tray(Stub(), "ctrl+alt+d")
        t.start()
        t.set_recording(True)
        t.set_recording(False)
        t.refresh()
        t.stop()

    def hotkey_events():
        """macOS: press Control+Option+F19 with synthetic key events and check that the
        shortcut sees the press and the release (hold to talk)."""
        import Quartz
        from .hotkey import HotkeyListener
        from .platforms.mac_hotkey import CONTROL, OPTION
        got: list = []
        listener = HotkeyListener("ctrl+alt+f19", lambda: got.append("press"),
                                  on_release=lambda held: got.append("release"))
        listener.start()
        try:
            source = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStateHIDSystemState)
            for down in (True, False):
                event = Quartz.CGEventCreateKeyboardEvent(source, 80, down)  # F19
                Quartz.CGEventSetFlags(event, CONTROL | OPTION)
                Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
                time.sleep(0.3)
            deadline = time.monotonic() + 3
            while len(got) < 2 and time.monotonic() < deadline:
                time.sleep(0.05)
        finally:
            listener.stop()
        if got != ["press", "release"]:
            return f"FAILED: saw {got}"

    check("overlay", overlay)
    check("hotkey_backend", hotkey_backend)
    check("paste_backend", lambda: __import__("floice.paste", fromlist=["x"]).paste_now.__module__)
    if IS_MAC:
        check("quartz", lambda: __import__("Quartz").CGEventTapCreate and "ok")
        check("appkit", lambda: __import__("AppKit").NSWorkspace and "ok")
        check("accessibility_api", lambda: f"ok (trusted={system.is_trusted()})")
        check("tray", tray)  # menu bar icon shown from the main thread
        check("hotkey_events", hotkey_events)
    check("startup_command", lambda: __import__("floice.startup", fromlist=["x"]).startup_command())

    def whats_new():
        # The changelog must be bundled and have notes for this version.
        from . import __version__, whatsnew
        versions = [v for v, _d, _p in whatsnew.load()]
        if __version__ not in versions:
            raise RuntimeError(f"no notes for {__version__} in {whatsnew.changelog_path()}")
        return f"ok ({len(versions)} releases)"

    check("whats_new", whats_new)
    results["frozen"] = bool(getattr(sys, "frozen", False))
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)


class Runtime:
    """Holds the running pieces so the settings window can change them while Floice runs."""

    def __init__(self, root, cfg: dict, controller: "Controller", overlay):
        self.root = root
        self.cfg = cfg
        self.controller = controller
        self.overlay = overlay
        self.tray = None
        self.hotkey: HotkeyListener | None = None

    def _listener(self, combo: str) -> HotkeyListener:
        return HotkeyListener(
            combo,
            lambda: self.controller.post("hotkey"),
            on_release=lambda held: self.controller.post("hotkey_release", held),
            on_interrupt=lambda: self.controller.post("hotkey_interrupt"),
        )

    def start_hotkey(self, combo: str) -> None:
        """Register `combo`. Raises HotkeyError and keeps the old one if Windows refuses."""
        new = self._listener(combo)
        old, self.hotkey = self.hotkey, None
        if old is not None:
            old.stop()
        try:
            new.start()
        except HotkeyError:
            if old is not None:  # put the previous shortcut back
                try:
                    self.hotkey = self._listener(old.hotkey)
                    self.hotkey.start()
                except HotkeyError:
                    self.hotkey = None
            raise
        self.hotkey = new

    def pause_hotkey(self) -> None:
        if self.hotkey is not None:
            self.hotkey.stop()
            self.hotkey = None

    def resume_hotkey(self) -> None:
        if self.hotkey is None:
            try:
                self.start_hotkey(self.cfg["hotkey"])
            except HotkeyError as exc:
                log.error("%s", exc)

    def open_settings(self) -> None:
        from .settings import SettingsWindow
        SettingsWindow.show(self.root, self)

    def apply_settings(self, new: dict, autostart: bool) -> str | None:
        """Apply and save new settings. Returns an error message, or None on success."""
        if new["hotkey"] != self.cfg["hotkey"] or self.hotkey is None:
            try:
                self.start_hotkey(new["hotkey"])
            except HotkeyError as exc:
                return str(exc)
        c = self.controller
        self.cfg.update(new)  # the controller shares this dict
        c.api_key = new["api_key"]
        c._transcriber = None  # rebuilt with the new model, language and words on next use
        c.sounds = Sounds(bool(new.get("sounds", True)))
        rec = c.recorder
        rec.device = new.get("input_device") or None
        rec.voice_threshold = int(new.get("voice_threshold") or 300)
        rec.trim_silence = bool(new.get("trim_silence", True))
        rec.max_pause_seconds = float(new.get("max_pause_seconds") or 0.6)
        self.overlay.preview_seconds = float(new.get("preview_seconds") or 2.5)
        self.apply_theme(new.get("theme", "dark"))
        if self.tray is not None:
            self.tray.set_hotkey(new["hotkey"])
        from . import startup
        if autostart != startup.is_enabled():
            startup.set_enabled(autostart)
        config.save_config(self.cfg)
        log.info("Settings saved")
        return None

    def apply_theme(self, mode: str) -> None:
        from . import theme
        theme.apply_menus(mode)
        self.overlay.set_theme(mode)

    def check_for_update(self, manual: bool = False) -> None:
        """Ask GitHub for a newer version in the background. `manual` also reports "up to date"."""
        from . import updater
        updater.check_in_background(lambda release: self.controller.post("update_result", release, manual))

    def on_update_result(self, release: dict | None, manual: bool) -> None:
        if release is None:
            if manual:
                from . import __version__
                self.overlay.show_notice(f"Floice {__version__} is the latest version")
            return
        if self.tray is not None:
            self.tray.set_update(release["version"], lambda: self.controller.post("update_show", release))
        if manual or release["version"] != self.cfg.get("update_dismissed"):
            show_update_window(self.root, release, self)

    def on_settings_saved(self) -> None:
        self.overlay.show_notice("Settings saved")


def main() -> None:
    if len(sys.argv) >= 3 and sys.argv[1] == "--selftest":
        selftest(sys.argv[2])
        return
    setup_logging(console=HAS_CONSOLE)
    if already_running():
        show_message("Floice", f"Floice is already running. Look for the mic icon {TRAY_PLACE}.")
        return
    system.request_permissions()  # macOS asks for Accessibility once (shortcut and paste)

    from .overlay import Overlay, enable_dpi_awareness
    enable_dpi_awareness()  # before Tk is created
    cfg = config.load_config()

    import tkinter as tk
    root = tk.Tk()
    root.title("Floice")
    root.withdraw()

    existing_user = bool(config.get_api_key(cfg))  # had Floice before this start
    api_key = config.get_api_key(cfg) or ask_api_key(root, cfg)
    if not api_key:
        say("No API key, quitting.")
        root.destroy()
        return

    controller = Controller(cfg, api_key, ui=None)
    overlay = Overlay(
        root,
        on_cancel=lambda: controller.post("cancel"),
        on_undo=lambda: controller.post("undo"),
        on_retry=lambda: controller.post("retry"),
        preview_seconds=float(cfg.get("preview_seconds") or 2.5),
    )
    controller.ui = MultiUI(overlay, ConsoleUI()) if HAS_CONSOLE else overlay
    runtime = Runtime(root, cfg, controller, overlay)
    runtime.apply_theme(cfg.get("theme", "dark"))

    say(f"Settings file: {config.CONFIG_PATH}")
    say(f"Shortcut from settings: {cfg['hotkey']}")
    log.info("Starting with hotkey %s, settings %s", cfg["hotkey"], config.CONFIG_PATH)
    waiting_for_permission = False
    try:
        runtime.start_hotkey(cfg["hotkey"])
    except HotkeyError as exc:
        log.error("%s", exc)
        if IS_MAC and not system.is_trusted():
            # No blocking dialog: open the right settings page, explain in the pill,
            # and start the shortcut as soon as the permission is on.
            system.open_accessibility_settings()
            waiting_for_permission = True
        else:
            show_message("Floice", f"{exc}\n\nYou can pick another shortcut in Settings ({SETTINGS_HOW}).",
                         error=True)

    from .tray import Tray
    tray = Tray(controller, cfg["hotkey"])
    tray.start()
    controller.tray = tray
    runtime.tray = tray
    if IS_MAC:
        # Opening Floice again (Applications, Spotlight, Dock) while it runs: show Settings.
        # This works even when the menu bar icon is hidden, for example behind the notch.
        def reopen(*_args):
            log.info("Floice opened again, showing Settings")
            controller.post("settings")
        root.createcommand("::tk::mac::ReopenApplication", reopen)
        root.createcommand("::tk::mac::ShowPreferences", reopen)
    if waiting_for_permission:
        overlay.show_error(system.ACCESSIBILITY_HELP, can_retry=False)

        def wait_for_permission(tries: int = 0) -> None:
            if runtime.hotkey is not None:
                return
            if system.is_trusted():
                try:
                    runtime.start_hotkey(cfg["hotkey"])
                    log.info("Accessibility is on, shortcut started")
                    overlay.show_notice(f"Ready. Hold {pretty_hotkey(cfg['hotkey'])} to dictate")
                    return
                except HotkeyError as exc:
                    log.info("Shortcut not ready yet: %s", exc)
            elif tries % 20 == 19:  # every 30 s, remind
                overlay.show_error(system.ACCESSIBILITY_HELP, can_retry=False)
            root.after(1500, lambda: wait_for_permission(tries + 1))

        root.after(1500, wait_for_permission)
    else:
        start_mic = short_mic_name(cfg.get("input_device") or default_mic_name())
        overlay.show_startup(cfg["hotkey"], start_mic)
        tray.set_mic(start_mic)
        if runtime.hotkey is None:
            runtime.open_settings()
    # After an update: show what's new once.
    from . import __version__, whatsnew
    seen = cfg.get("last_seen_version") or ""
    if seen != __version__:
        if existing_user:
            notes = whatsnew.between(whatsnew.load(), seen or "0.3.0", __version__)
            if notes:
                root.after(2500, lambda: whatsnew.show(root, notes, f"What's new in Floice {__version__}"))
        cfg["last_seen_version"] = __version__
        config.save_config(cfg)
    if cfg.get("check_updates", True):
        root.after(3000, runtime.check_for_update)

    def report_callback_exception(exc_type, exc, tb):
        if issubclass(exc_type, KeyboardInterrupt):
            controller.quit_requested = True
            return
        log.error("Error in UI loop", exc_info=(exc_type, exc, tb))

    root.report_callback_exception = report_callback_exception

    def pump() -> None:
        try:
            while True:
                try:
                    event = controller.events.get_nowait()
                except queue.Empty:
                    break
                if event[0] == "settings":
                    runtime.open_settings()
                elif event[0] == "update_check":
                    runtime.check_for_update(manual=True)
                elif event[0] == "update_result":
                    runtime.on_update_result(event[1], event[2])
                elif event[0] == "whats_new":
                    from . import whatsnew
                    whatsnew.show(root, whatsnew.load(), "What's new in Floice")
                elif event[0] == "update_show":
                    show_update_window(root, event[1], runtime)
                else:
                    controller.handle(event)
            controller.tick()
        finally:
            if controller.quit_requested:
                root.quit()
            else:
                root.after(30, pump)

    say(f"Floice is running. Press {cfg['hotkey']} to dictate. Change it in Settings from the mic icon "
        f"{TRAY_PLACE}.")
    say("Quit with Ctrl+C here or from the tray icon.")
    root.after(30, pump)
    try:
        root.mainloop()
    except KeyboardInterrupt:
        pass
    finally:
        say("Quitting.")
        log.info("Quitting")
        controller.recorder.abort()
        runtime.pause_hotkey()
        tray.stop()
        overlay.close()
        try:
            root.destroy()
        except tk.TclError:
            pass
