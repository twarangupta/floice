"""macOS global shortcut, using a Quartz event tap on its own thread.

The tap sees key presses in every app. When the shortcut is pressed it calls the
callback and swallows the key, so the active app does not also get it. Letting go of
the key calls `on_release` (hold to talk). Needs the Accessibility permission.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Callable

from . import MOUSE_BUTTONS, HotkeyError, parse_combo, solo_key
from .solo import SoloKey

log = logging.getLogger(__name__)

# Modifier flags in Quartz key events.
SHIFT, CONTROL, OPTION, COMMAND = 0x20000, 0x40000, 0x80000, 0x100000
MOD_MASK = SHIFT | CONTROL | OPTION | COMMAND

MODIFIERS = {
    "ctrl": CONTROL, "control": CONTROL,
    "alt": OPTION, "option": OPTION, "opt": OPTION,
    "shift": SHIFT,
    "cmd": COMMAND, "command": COMMAND, "win": COMMAND, "super": COMMAND,
}
MODIFIER_BITS = (("ctrl", CONTROL), ("alt", OPTION), ("shift", SHIFT), ("cmd", COMMAND))

# Virtual key codes (US layout positions).
KEYS = {
    "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9,
    "b": 11, "q": 12, "w": 13, "e": 14, "r": 15, "y": 16, "t": 17,
    "1": 18, "2": 19, "3": 20, "4": 21, "6": 22, "5": 23, "=": 24, "9": 25, "7": 26,
    "-": 27, "8": 28, "0": 29, "]": 30, "o": 31, "u": 32, "[": 33, "i": 34, "p": 35,
    "enter": 36, "l": 37, "j": 38, "'": 39, "k": 40, ";": 41, "\\": 42, ",": 43, "/": 44,
    "n": 45, "m": 46, ".": 47, "tab": 48, "space": 49, "`": 50, "backspace": 51,
    "esc": 53,
    "f1": 122, "f2": 120, "f3": 99, "f4": 118, "f5": 96, "f6": 97, "f7": 98, "f8": 100,
    "f9": 101, "f10": 109, "f11": 103, "f12": 111, "f13": 105, "f14": 107, "f15": 113,
    "f16": 106, "f17": 64, "f18": 79, "f19": 80, "f20": 90,
    "home": 115, "pageup": 116, "delete": 117, "end": 119, "pagedown": 121,
    "left": 123, "right": 124, "down": 125, "up": 126,
    "num0": 82, "num1": 83, "num2": 84, "num3": 85, "num4": 86, "num5": 87,
    "num6": 88, "num7": 89, "num8": 91, "num9": 92,
}
KEY_NAMES = {code: name for name, code in KEYS.items()}  # one name per code
KEYS.update({"return": 36, "escape": 53, "del": 117, "pgup": 116, "pgdn": 121})
ESCAPE = 53

# One side of a modifier on its own: (key code, its bit in the event flags, the general flag).
SIDES = {
    "lctrl": (59, 0x1, CONTROL), "rctrl": (62, 0x2000, CONTROL),
    "lshift": (56, 0x2, SHIFT), "rshift": (60, 0x4, SHIFT),
    "lalt": (58, 0x20, OPTION), "ralt": (61, 0x40, OPTION),
    "lcmd": (55, 0x8, COMMAND), "rcmd": (54, 0x10, COMMAND),
}
SIDE_BY_CODE = {code: name for name, (code, _bit, _mod) in SIDES.items()}

# Mouse buttons as the shortcut. macOS numbers them 0 left, 1 right, 2 middle, 3 Back, 4 Forward;
# Floice calls them mouse3, mouse4, mouse5 like on Windows.
MOUSE_CODES = {"mouse3": 2, "mouse4": 3, "mouse5": 4}
MOUSE_NAMES = {code: name for name, code in MOUSE_CODES.items()}


def parse_hotkey(text: str) -> tuple[int, int]:
    """'ctrl+alt+d' -> (modifier flags, virtual key code). alt is the Option key.
    One key on its own, like 'ralt' (Right Option) or 'f8', gives (0, its key code)."""
    solo = solo_key(text)
    if solo in MOUSE_BUTTONS:
        return 0, MOUSE_CODES[solo]
    if solo is not None:
        return 0, SIDES[solo][0] if solo in SIDES else KEYS[solo]
    return parse_combo(text, MODIFIERS, KEYS, "ctrl, alt (Option), shift or cmd")


def _permission_error() -> str:
    from .mac import ACCESSIBILITY_HELP
    return ACCESSIBILITY_HELP


class _Tap:
    """A keyboard event tap running in its own thread with its own run loop.

    `handler(kind, keycode, flags, repeat)` is called for every key down ("down"),
    key up ("up"), modifier change ("flags") and extra mouse button ("mdown"/"mup", with
    the button number as keycode) in any app; it returns True to swallow the event
    (modifier changes are never swallowed)."""

    def __init__(self, handler: Callable[[str, int, int, bool], bool]):
        self.handler = handler
        self.error: str | None = None
        self._ready = threading.Event()
        self._running = False
        self._thread: threading.Thread | None = None
        self._tap = None
        self._callback = None

    def start(self) -> str | None:
        """Start listening. Returns an error message, or None when it works."""
        self._running = True
        self._thread = threading.Thread(target=self._run, name="hotkey", daemon=True)
        self._thread.start()
        if not self._ready.wait(5):
            self._running = False
            return "The shortcut listener did not start."
        return self.error

    def stop(self) -> None:
        self._running = False
        if self._thread is not None:
            self._thread.join(2)

    def _run(self) -> None:
        try:
            import Quartz
        except ImportError:
            self.error = "PyObjC (Quartz) is missing, so Floice cannot watch the shortcut."
            self._ready.set()
            return

        key_down, key_up = Quartz.kCGEventKeyDown, Quartz.kCGEventKeyUp
        flags_changed = Quartz.kCGEventFlagsChanged
        mouse_down, mouse_up = Quartz.kCGEventOtherMouseDown, Quartz.kCGEventOtherMouseUp
        disabled = (Quartz.kCGEventTapDisabledByTimeout, Quartz.kCGEventTapDisabledByUserInput)

        def callback(proxy, event_type, event, refcon):  # noqa: ARG001
            try:
                if event_type in disabled:  # macOS turns slow taps off; turn it back on
                    if self._tap is not None:
                        Quartz.CGEventTapEnable(self._tap, True)
                    return event
                if event_type == flags_changed:
                    keycode = int(Quartz.CGEventGetIntegerValueField(event, Quartz.kCGKeyboardEventKeycode))
                    self.handler("flags", keycode, int(Quartz.CGEventGetFlags(event)), False)
                    return event
                if event_type in (mouse_down, mouse_up):
                    button = int(Quartz.CGEventGetIntegerValueField(event, Quartz.kCGMouseEventButtonNumber))
                    if self.handler("mdown" if event_type == mouse_down else "mup", button, 0, False):
                        return None
                    return event
                if event_type not in (key_down, key_up):
                    return event
                keycode = int(Quartz.CGEventGetIntegerValueField(event, Quartz.kCGKeyboardEventKeycode))
                repeat = bool(Quartz.CGEventGetIntegerValueField(event, Quartz.kCGKeyboardEventAutorepeat))
                flags = int(Quartz.CGEventGetFlags(event))
                if self.handler("down" if event_type == key_down else "up", keycode, flags, repeat):
                    return None
            except Exception:
                log.exception("Shortcut handler failed")
            return event

        self._callback = callback  # keep a reference for as long as the tap lives
        mask = (Quartz.CGEventMaskBit(key_down) | Quartz.CGEventMaskBit(key_up)
                | Quartz.CGEventMaskBit(flags_changed)
                | Quartz.CGEventMaskBit(mouse_down) | Quartz.CGEventMaskBit(mouse_up))
        tap = Quartz.CGEventTapCreate(Quartz.kCGSessionEventTap, Quartz.kCGHeadInsertEventTap,
                                      Quartz.kCGEventTapOptionDefault, mask, callback, None)
        if tap is None:
            self.error = _permission_error()
            self._ready.set()
            return
        self._tap = tap
        source = Quartz.CFMachPortCreateRunLoopSource(None, tap, 0)
        loop = Quartz.CFRunLoopGetCurrent()
        mode = Quartz.kCFRunLoopDefaultMode
        Quartz.CFRunLoopAddSource(loop, source, mode)
        Quartz.CGEventTapEnable(tap, True)
        self._ready.set()
        try:
            while self._running:
                Quartz.CFRunLoopRunInMode(mode, 0.25, False)
        finally:
            Quartz.CGEventTapEnable(tap, False)
            Quartz.CFRunLoopRemoveSource(loop, source, mode)
            Quartz.CFMachPortInvalidate(tap)
            self._tap = None


class HotkeyListener:
    def __init__(self, hotkey: str, callback: Callable[[], None],
                 on_release: Callable[[float], None] | None = None,
                 on_interrupt: Callable[[], None] | None = None):
        """`callback` runs on each press. If `on_release` is given, it is called with how
        long the key was held when it is let go (for hold to talk). `on_interrupt` runs
        when a one-modifier shortcut (Right Option) is used together with another key."""
        self.hotkey = hotkey
        self.mods, self.keycode = parse_hotkey(hotkey)
        side = SIDES.get(solo_key(hotkey) or "")
        self._side_bit = side[1] if side else 0
        self._mouse = solo_key(hotkey) in MOUSE_BUTTONS
        self._solo = (SoloKey(callback, on_release, on_interrupt, delay=0.0) if self._mouse
                      else SoloKey(callback, on_release, on_interrupt) if side else None)
        self.callback = callback
        self.on_release = on_release
        self._tap: _Tap | None = None
        self._down = False
        self._pressed = 0.0

    def start(self) -> None:
        """Start watching the shortcut. Raises HotkeyError if macOS does not allow it."""
        tap = _Tap(self._on_key)
        error = tap.start()
        if error:
            tap.stop()
            raise HotkeyError(error)
        self._tap = tap
        log.info("Hotkey registered: %s", self.hotkey)

    def stop(self) -> None:
        if self._tap is not None:
            self._tap.stop()
            self._tap = None
            log.info("Hotkey unregistered")

    def _on_key(self, kind: str, keycode: int, flags: int, repeat: bool) -> bool:
        if self._mouse:
            if kind in ("mdown", "mup") and keycode == self.keycode:
                self._solo.down() if kind == "mdown" else self._solo.up()
                return True  # keep the button's normal action (Back) from the app
            return False
        if self._solo is not None:
            return self._on_side_key(kind, keycode, flags, repeat)
        if kind not in ("down", "up") or keycode != self.keycode:
            return False
        if kind == "down":
            if self._down:
                return True  # key repeat while held
            if repeat or (flags & MOD_MASK) != self.mods:
                return False
            self._down = True
            self._pressed = time.monotonic()
            try:
                self.callback()
            except Exception:
                log.exception("Hotkey callback failed")
            return True
        if self._down:  # key up
            self._down = False
            if self.on_release is not None:
                try:
                    self.on_release(time.monotonic() - self._pressed)
                except Exception:
                    log.exception("Hotkey release callback failed")
            return True
        return False


    def _on_side_key(self, kind: str, keycode: int, flags: int, repeat: bool) -> bool:
        """One side of a modifier on its own, like Right Option. Never swallows keys,
        so Right Option still works in combinations."""
        solo = self._solo
        if kind == "flags":
            if keycode == self.keycode:
                solo.down() if flags & self._side_bit else solo.up()
            elif solo.is_down:
                solo.other_key()  # another modifier joined in
        elif kind == "down" and not repeat and solo.is_down:
            solo.other_key()
        return False


class KeyRecorder:
    """Records the next shortcut pressed anywhere, for the Change button in Settings.

    Tk on macOS reports Option+D as the character it types (∂), so the settings window
    asks the keyboard directly instead. Poll `result`: None while waiting, then
    ("ok", "ctrl+alt+d"), ("cancel", None) or ("error", message)."""

    def __init__(self):
        self.result: tuple[str, str | None] | None = None
        self._tap: _Tap | None = None
        self._side: str | None = None  # a modifier pressed on its own so far

    def start(self) -> str | None:
        tap = _Tap(self._on_key)
        error = tap.start()
        if error:
            tap.stop()
            return error
        self._tap = tap
        return None

    def stop(self) -> None:
        if self._tap is not None:
            self._tap.stop()
            self._tap = None

    def _on_key(self, kind: str, keycode: int, flags: int, repeat: bool) -> bool:  # noqa: ARG002
        if kind in ("mdown", "mup"):
            name = MOUSE_NAMES.get(keycode)
            if name is None:
                return False
            if kind == "mdown" and self.result is None:
                self.result = ("ok", name)
            return True  # do not go Back while recording it
        if self.result is not None:
            return kind == "up"  # swallow the key up of the recorded key
        if kind == "flags":
            # Pressing and letting go of one modifier alone records it (Right Option).
            side = SIDE_BY_CODE.get(keycode)
            if side is None:
                return False
            _code, bit, general = SIDES[side]
            if flags & bit:
                self._side = side if (flags & MOD_MASK) == general else None
            elif self._side == side:
                self.result = ("ok", side)
            return False
        if kind != "down":
            return False
        self._side = None
        mods = [name for name, bit in MODIFIER_BITS if flags & bit]
        if keycode == ESCAPE and not mods:
            self.result = ("cancel", None)
            return True
        name = KEY_NAMES.get(keycode)
        if name is None:
            self.result = ("error", "That key cannot be used. Try a letter, number or F-key.")
        else:
            self.result = ("ok", "+".join(mods + [name]))
        return True


class KeyWatcher:
    """While Floice records: calls `on_other_key` once when any key that is not part of
    the shortcut is pressed (modifiers alone never count), so typing cancels the recording."""

    def __init__(self, hotkey: str, on_other_key: Callable[[], None]):
        _mods, self.keycode = parse_hotkey(hotkey)
        self.on_other_key = on_other_key
        self._tap: _Tap | None = None
        self._fired = False

    def start(self) -> None:
        tap = _Tap(self._on_key)
        if tap.start():
            tap.stop()
            return
        self._tap = tap

    def stop(self) -> None:
        if self._tap is not None:
            self._tap.stop()
            self._tap = None

    def _on_key(self, kind: str, keycode: int, flags: int, repeat: bool) -> bool:  # noqa: ARG002
        if kind == "down" and not repeat and not self._fired and keycode != self.keycode:
            self._fired = True
            self.on_other_key()
        return False
