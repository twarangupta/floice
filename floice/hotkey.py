"""Global hotkey using the Windows RegisterHotKey API (no keyboard hooks).

The hotkey is registered in its own thread, which runs a GetMessage loop and
calls the callback on each press. The callback must be quick (it should only
push an event into a queue).
"""

from __future__ import annotations

import ctypes
import logging
import threading
import time
from ctypes import wintypes
from typing import Callable

log = logging.getLogger(__name__)

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.RegisterHotKey.restype = wintypes.BOOL
user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
user32.UnregisterHotKey.restype = wintypes.BOOL
user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = ctypes.c_int
user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.PostThreadMessageW.restype = wintypes.BOOL
kernel32.GetCurrentThreadId.restype = wintypes.DWORD
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
ERROR_HOTKEY_ALREADY_REGISTERED = 1409
HOTKEY_ID = 0xF10C

MODIFIERS = {
    "ctrl": MOD_CONTROL, "control": MOD_CONTROL,
    "alt": MOD_ALT,
    "shift": MOD_SHIFT,
    "win": MOD_WIN, "windows": MOD_WIN, "super": MOD_WIN,
}

KEYS = {
    "space": 0x20, "enter": 0x0D, "return": 0x0D, "tab": 0x09, "esc": 0x1B, "escape": 0x1B,
    "backspace": 0x08, "insert": 0x2D, "ins": 0x2D, "delete": 0x2E, "del": 0x2E,
    "home": 0x24, "end": 0x23, "pageup": 0x21, "pgup": 0x21, "pagedown": 0x22, "pgdn": 0x22,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27, "pause": 0x13,
    "capslock": 0x14, "scrolllock": 0x91, "printscreen": 0x2C,
    ";": 0xBA, "=": 0xBB, ",": 0xBC, "-": 0xBD, ".": 0xBE, "/": 0xBF, "`": 0xC0,
    "[": 0xDB, "\\": 0xDC, "]": 0xDD, "'": 0xDE,
}
KEYS.update({f"f{i}": 0x6F + i for i in range(1, 25)})
KEYS.update({f"num{i}": 0x60 + i for i in range(10)})
KEYS.update({chr(c).lower(): c for c in range(ord("A"), ord("Z") + 1)})
KEYS.update({str(d): ord(str(d)) for d in range(10)})


class HotkeyError(Exception):
    pass


def parse_hotkey(text: str) -> tuple[int, int]:
    """'ctrl+alt+space' -> (modifier flags, virtual key code)."""
    parts = [p.strip().lower() for p in text.replace(" ", "").split("+")]
    # Allow "+" as the key itself, e.g. "ctrl++".
    if text.strip().endswith("++"):
        parts = [p for p in parts if p] + ["="]  # VK for the =/+ key
    parts = [p for p in parts if p]
    if not parts:
        raise HotkeyError("The hotkey is empty.")
    mods = 0
    for p in parts[:-1]:
        if p not in MODIFIERS:
            raise HotkeyError(f'Unknown modifier "{p}" in hotkey "{text}". Use ctrl, alt, shift or win.')
        mods |= MODIFIERS[p]
    key = parts[-1]
    if key in MODIFIERS:
        raise HotkeyError(f'The hotkey "{text}" needs a normal key at the end, for example ctrl+alt+space.')
    if key not in KEYS:
        raise HotkeyError(f'Unknown key "{key}" in hotkey "{text}".')
    if mods == 0:
        raise HotkeyError(f'The hotkey "{text}" needs at least one modifier (ctrl, alt, shift or win).')
    return mods, KEYS[key]


class HotkeyListener:
    def __init__(self, hotkey: str, callback: Callable[[], None],
                 on_release: Callable[[float], None] | None = None):
        """`callback` runs on each press. If `on_release` is given, the thread waits until the
        key is let go and calls it with how long it was held (for hold-to-talk)."""
        self.hotkey = hotkey
        self.mods, self.vk = parse_hotkey(hotkey)
        self.callback = callback
        self.on_release = on_release
        self.error: str | None = None
        self._ready = threading.Event()
        self._thread: threading.Thread | None = None
        self._thread_id = 0

    def start(self) -> None:
        """Register the hotkey. Raises HotkeyError if Windows refuses it."""
        self._thread = threading.Thread(target=self._run, name="hotkey", daemon=True)
        self._thread.start()
        if not self._ready.wait(5):
            raise HotkeyError("The hotkey thread did not start.")
        if self.error:
            raise HotkeyError(self.error)

    def stop(self) -> None:
        if self._thread_id:
            user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        if self._thread:
            self._thread.join(2)

    def _wait_for_release(self, pressed: float) -> None:
        # The main key of the combo (for example Space) is what the user holds down.
        limit = pressed + 15 * 60
        while user32.GetAsyncKeyState(self.vk) & 0x8000 and time.monotonic() < limit:
            time.sleep(0.02)
        try:
            self.on_release(time.monotonic() - pressed)
        except Exception:
            log.exception("Hotkey release callback failed")

    def _run(self) -> None:
        self._thread_id = kernel32.GetCurrentThreadId()
        if not user32.RegisterHotKey(None, HOTKEY_ID, self.mods | MOD_NOREPEAT, self.vk):
            code = ctypes.get_last_error()
            if code == ERROR_HOTKEY_ALREADY_REGISTERED:
                self.error = (
                    f'The hotkey "{self.hotkey}" is already used by another app. '
                    'Change "hotkey" in config.json (for example "ctrl+alt+f9") and start Floice again.'
                )
            else:
                self.error = (
                    f'Could not register the hotkey "{self.hotkey}" (Windows error {code}). '
                    'Change "hotkey" in config.json and start Floice again.'
                )
            self._ready.set()
            return

        log.info("Hotkey registered: %s", self.hotkey)
        self._ready.set()
        msg = wintypes.MSG()
        try:
            while True:
                result = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if result in (0, -1):  # WM_QUIT or error
                    break
                if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                    pressed = time.monotonic()
                    try:
                        self.callback()
                    except Exception:
                        log.exception("Hotkey callback failed")
                    if self.on_release is not None:
                        self._wait_for_release(pressed)
        finally:
            user32.UnregisterHotKey(None, HOTKEY_ID)
            log.info("Hotkey unregistered")
