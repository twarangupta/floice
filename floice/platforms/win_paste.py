"""Windows auto paste: press Ctrl+V in the active window with SendInput.

Enter is only pressed by press_enter(), which Floice calls when Auto Enter is on."""

from __future__ import annotations

import ctypes
import logging
import os
import time
from ctypes import wintypes

log = logging.getLogger(__name__)

user32 = ctypes.WinDLL("user32", use_last_error=True)

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
VK_CONTROL, VK_V, VK_RETURN = 0x11, 0x56, 0x0D
WATCHED_MODIFIERS = (0x10, 0x11, 0x12, 0x5B, 0x5C)  # Shift, Ctrl, Alt, left and right Win

ULONG_PTR = ctypes.c_size_t


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]


def _key(vk: int, up: bool) -> INPUT:
    item = INPUT(type=INPUT_KEYBOARD)
    item.ki = KEYBDINPUT(wVk=vk, wScan=0, dwFlags=KEYEVENTF_KEYUP if up else 0, time=0, dwExtraInfo=0)
    return item


def _modifiers_down() -> bool:
    return any(user32.GetAsyncKeyState(vk) & 0x8000 for vk in WATCHED_MODIFIERS)


def _foreground_is_ours() -> bool:
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return True  # nothing to paste into
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value == os.getpid()


def paste_now(wait_for_release: float = 1.5) -> bool:
    """Press Ctrl+V in the active window. Returns True if the keys were sent.

    Waits until Shift, Ctrl, Alt and Win are released first, otherwise the paste would
    become something like Ctrl+Alt+V. Never presses Enter (see press_enter).
    """
    deadline = time.monotonic() + wait_for_release
    while _modifiers_down():
        if time.monotonic() > deadline:
            log.info("Auto-paste skipped: modifier keys still held")
            return False
        time.sleep(0.02)
    if _foreground_is_ours():
        log.info("Auto-paste skipped: no other app is active")
        return False
    time.sleep(0.03)  # let the clipboard settle
    keys = (INPUT * 4)(_key(VK_CONTROL, False), _key(VK_V, False), _key(VK_V, True), _key(VK_CONTROL, True))
    sent = user32.SendInput(4, keys, ctypes.sizeof(INPUT))
    if sent != 4:
        log.warning("Auto-paste: SendInput sent %d of 4 keys (error %d)", sent, ctypes.get_last_error())
        return False
    return True


def press_enter() -> bool:
    """Press Enter in the active window (Auto Enter, after a successful paste)."""
    if _foreground_is_ours():
        return False
    keys = (INPUT * 2)(_key(VK_RETURN, False), _key(VK_RETURN, True))
    return user32.SendInput(2, keys, ctypes.sizeof(INPUT)) == 2
