"""Windows global hotkey.

A combination (ctrl+alt+d) uses the RegisterHotKey API. One key on its own (Right Ctrl,
F8) needs a low-level keyboard hook, because RegisterHotKey cannot watch a modifier
alone. The hook only looks at whether keys go down or up; it never stores or sends what
you type. Either way it runs in its own thread with a GetMessage loop and calls the
callback on each press. The callback must be quick (it should only push an event
into a queue).
"""

from __future__ import annotations

import ctypes
import logging
import threading
import time
from ctypes import wintypes
from typing import Callable

from . import MOUSE_BUTTONS, HotkeyError, parse_combo, solo_key
from .solo import SoloKey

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


SIDE_VK = {"lctrl": 0xA2, "rctrl": 0xA3, "lshift": 0xA0, "rshift": 0xA1,
           "lalt": 0xA4, "ralt": 0xA5, "lwin": 0x5B, "rwin": 0x5C}

WH_KEYBOARD_LL = 13
WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x0100, 0x0101, 0x0104, 0x0105
LLKHF_INJECTED = 0x10

# Mouse buttons as the shortcut, watched with a low-level mouse hook.
WH_MOUSE_LL = 14
WM_MOUSEMOVE = 0x0200
WM_MBUTTONDOWN, WM_MBUTTONUP, WM_XBUTTONDOWN, WM_XBUTTONUP = 0x0207, 0x0208, 0x020B, 0x020C
LLMHF_INJECTED = 0x01
MOUSE_CODES = {"mouse3": 3, "mouse4": 4, "mouse5": 5}
MOUSE_NAMES = {code: name for name, code in MOUSE_CODES.items()}


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("pt", wintypes.POINT), ("mouseData", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


def mouse_event(wparam: int, lparam: int) -> tuple[int, bool] | None:
    """(button 3/4/5, is_down) for a middle or side button event, else None."""
    if wparam in (WM_MBUTTONDOWN, WM_MBUTTONUP):
        return 3, wparam == WM_MBUTTONDOWN
    if wparam in (WM_XBUTTONDOWN, WM_XBUTTONUP):
        info = ctypes.cast(lparam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
        if info.flags & LLMHF_INJECTED:
            return None
        xbutton = (info.mouseData >> 16) & 0xFFFF  # 1 = Back, 2 = Forward
        return (3 + xbutton if xbutton in (1, 2) else 0), wparam == WM_XBUTTONDOWN
    return None
VK_MENU_MASK = 0xE8  # an unassigned key code, pressed so a lone Alt does not open the menu bar
ALT_VKS = {0xA4: False, 0xA5: True}  # left Alt, right Alt (an "extended" key)


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("ki", _KEYBDINPUT), ("pad", ctypes.c_byte * 32)]
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT


def _release_alt_quietly(vk: int) -> None:
    """Let go of Alt without the active app opening its menu bar (it does that when Alt is
    pressed and released alone). Press an unused key first, then release Alt."""
    extended = 0x0001 if ALT_VKS.get(vk) else 0
    keys = (_INPUT * 3)()
    for item, (code, flags) in zip(keys, ((VK_MENU_MASK, 0), (VK_MENU_MASK, 0x0002), (vk, 0x0002 | extended))):
        item.type = 1  # INPUT_KEYBOARD
        item.ki = _KEYBDINPUT(wVk=code, wScan=0, dwFlags=flags, time=0, dwExtraInfo=0)
    user32.SendInput(3, keys, ctypes.sizeof(_INPUT))
LRESULT = ctypes.c_ssize_t
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
user32.SetWindowsHookExW.restype = ctypes.c_void_p
user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
user32.CallNextHookEx.restype = LRESULT
user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
user32.UnhookWindowsHookEx.restype = wintypes.BOOL
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE


def parse_hotkey(text: str) -> tuple[int, int]:
    """'ctrl+alt+space' -> (modifier flags, virtual key code). One key on its own,
    like 'rctrl' or 'f8', gives (0, its key code)."""
    solo = solo_key(text)
    if solo in MOUSE_BUTTONS:
        return 0, MOUSE_CODES[solo]
    if solo is not None:
        return 0, SIDE_VK.get(solo) or KEYS[solo]
    return parse_combo(text, MODIFIERS, KEYS, "ctrl, alt, shift or win")


class HotkeyListener:
    def __init__(self, hotkey: str, callback: Callable[[], None],
                 on_release: Callable[[float], None] | None = None,
                 on_interrupt: Callable[[], None] | None = None):
        """`callback` runs on each press. If `on_release` is given, the thread waits until the
        key is let go and calls it with how long it was held (for hold-to-talk).
        `on_interrupt` (one-key shortcuts only) runs when another key is pressed while the
        shortcut is held, so dictation can be cancelled."""
        self.hotkey = hotkey
        self.mods, self.vk = parse_hotkey(hotkey)
        self.solo = solo_key(hotkey)
        self.on_interrupt = on_interrupt
        self._hook = None
        self._proc = None
        self.callback = callback
        self.on_release = on_release
        self.error: str | None = None
        self._ready = threading.Event()
        self._thread: threading.Thread | None = None
        self._thread_id = 0

    def start(self) -> None:
        """Register the hotkey. Raises HotkeyError if Windows refuses it."""
        target = (self._run_mouse_hook if self.solo in MOUSE_BUTTONS
                  else self._run_hook if self.solo else self._run)
        self._thread = threading.Thread(target=target, name="hotkey", daemon=True)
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

    def _run_hook(self) -> None:
        """One key on its own: watch key downs and ups with a low-level keyboard hook."""
        self._thread_id = kernel32.GetCurrentThreadId()
        solo = SoloKey(self.callback, self.on_release, self.on_interrupt)
        # A key that has no other use (F8, Caps Lock) is kept from the active app;
        # a modifier (Right Ctrl) still works normally in combinations.
        swallow = self.solo not in SIDE_VK
        target = self.vk

        def proc(code, wparam, lparam):
            try:
                if code == 0:
                    kb = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                    if not kb.flags & LLKHF_INJECTED:  # ignore keys Floice itself sends
                        down = wparam in (WM_KEYDOWN, WM_SYSKEYDOWN)
                        if kb.vkCode == target:
                            solo.down() if down else solo.up()
                            if swallow:
                                return 1
                            if not down and target in ALT_VKS:
                                _release_alt_quietly(target)  # instead of this Alt release
                                return 1
                        elif down:
                            solo.other_key()
            except Exception:
                log.exception("Shortcut hook failed")
            return user32.CallNextHookEx(None, code, wparam, lparam)

        self._proc = HOOKPROC(proc)  # keep a reference for as long as the hook lives
        self._hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._proc, kernel32.GetModuleHandleW(None), 0)
        if not self._hook:
            self.error = f'Could not watch the "{self.hotkey}" key (Windows error {ctypes.get_last_error()}).'
            self._ready.set()
            return
        log.info("Hotkey registered: %s (one key)", self.hotkey)
        self._ready.set()
        msg = wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) not in (0, -1):
                pass
        finally:
            user32.UnhookWindowsHookEx(self._hook)
            self._hook = None
            log.info("Hotkey unregistered")

    def _run_mouse_hook(self) -> None:
        """A middle or side mouse button as the shortcut. Its normal action (like Back in a
        browser) is blocked. Mouse moves leave right away, so the cursor is not slowed."""
        self._thread_id = kernel32.GetCurrentThreadId()
        solo = SoloKey(self.callback, self.on_release, self.on_interrupt, delay=0.0)
        target = self.vk

        def proc(code, wparam, lparam):
            if code == 0 and wparam != WM_MOUSEMOVE:
                try:
                    event = mouse_event(wparam, lparam)
                    if event is not None and event[0] == target:
                        solo.down() if event[1] else solo.up()
                        return 1  # keep the button from the app
                except Exception:
                    log.exception("Mouse shortcut hook failed")
            return user32.CallNextHookEx(None, code, wparam, lparam)

        self._proc = HOOKPROC(proc)
        self._hook = user32.SetWindowsHookExW(WH_MOUSE_LL, self._proc, kernel32.GetModuleHandleW(None), 0)
        if not self._hook:
            self.error = f'Could not watch the mouse button (Windows error {ctypes.get_last_error()}).'
            self._ready.set()
            return
        log.info("Hotkey registered: %s (mouse)", self.hotkey)
        self._ready.set()
        msg = wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) not in (0, -1):
                pass
        finally:
            user32.UnhookWindowsHookEx(self._hook)
            self._hook = None
            log.info("Hotkey unregistered")


class MouseRecorder:
    """For the Change button in Settings: records the next middle or side mouse button.
    Poll `result`: None while waiting, then the button name ("mouse4")."""

    def __init__(self):
        self.result: str | None = None
        self._thread_id = 0
        self._proc = None
        self._ready = threading.Event()

    def start(self) -> None:
        threading.Thread(target=self._run, name="mouse-record", daemon=True).start()
        self._ready.wait(1)

    def stop(self) -> None:
        if self._thread_id:
            user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)

    def _run(self) -> None:
        self._thread_id = kernel32.GetCurrentThreadId()

        def proc(code, wparam, lparam):
            if code == 0 and wparam != WM_MOUSEMOVE:
                try:
                    event = mouse_event(wparam, lparam)
                    if event is not None and event[0] in MOUSE_NAMES:
                        if event[1] and self.result is None:
                            self.result = MOUSE_NAMES[event[0]]
                        return 1  # do not go Back while recording it
                except Exception:
                    log.exception("Mouse record hook failed")
            return user32.CallNextHookEx(None, code, wparam, lparam)

        self._proc = HOOKPROC(proc)
        hook = user32.SetWindowsHookExW(WH_MOUSE_LL, self._proc, kernel32.GetModuleHandleW(None), 0)
        self._ready.set()
        if not hook:
            return
        msg = wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) not in (0, -1):
                pass
        finally:
            user32.UnhookWindowsHookEx(hook)


# Shift, Ctrl, Alt and Win (both sides and the general codes): pressing these alone
# never cancels a recording.
MODIFIER_VKS = frozenset({0x10, 0x11, 0x12, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0x5B, 0x5C, 0x14})


class KeyWatcher:
    """While Floice records: calls `on_other_key` once when any key that is not part of
    the shortcut and not a modifier is pressed (so typing cancels the recording)."""

    def __init__(self, hotkey: str, on_other_key: Callable[[], None]):
        _mods, vk = parse_hotkey(hotkey)
        self.ignore = {vk}
        self.on_other_key = on_other_key
        self._thread: threading.Thread | None = None
        self._thread_id = 0
        self._ready = threading.Event()
        self._proc = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="key-watch", daemon=True)
        self._thread.start()
        self._ready.wait(1)

    def stop(self) -> None:
        if self._thread_id:
            user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)

    def _run(self) -> None:
        self._thread_id = kernel32.GetCurrentThreadId()
        fired = False

        def proc(code, wparam, lparam):
            nonlocal fired
            try:
                if code == 0 and not fired and wparam in (WM_KEYDOWN, WM_SYSKEYDOWN):
                    kb = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                    if (not kb.flags & LLKHF_INJECTED and kb.vkCode not in self.ignore
                            and kb.vkCode not in MODIFIER_VKS):
                        fired = True
                        self.on_other_key()
            except Exception:
                log.exception("Key watch failed")
            return user32.CallNextHookEx(None, code, wparam, lparam)

        self._proc = HOOKPROC(proc)
        hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._proc, kernel32.GetModuleHandleW(None), 0)
        self._ready.set()
        if not hook:
            log.warning("Could not watch keys while recording (error %d)", ctypes.get_last_error())
            return
        msg = wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) not in (0, -1):
                pass
        finally:
            user32.UnhookWindowsHookEx(hook)
