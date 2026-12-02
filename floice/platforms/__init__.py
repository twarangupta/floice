"""Everything that differs between Windows and macOS lives in this package.

    windows.py / mac.py            message box, single instance, open a file, sounds,
                                   start at login, light or dark mode, overlay window
    win_hotkey.py / mac_hotkey.py  the global shortcut
    win_paste.py / mac_paste.py    auto paste (Ctrl+V / Cmd+V)

The rest of Floice imports `system` from here and never checks the platform itself,
except for a few words shown to the user (the names below).
"""

from __future__ import annotations

import sys

IS_MAC = sys.platform == "darwin"
IS_WINDOWS = sys.platform == "win32"


class HotkeyError(Exception):
    pass


if IS_MAC:
    from . import mac as system  # noqa: E402
else:
    from . import windows as system  # noqa: E402,F401

# Words that depend on the platform, used in the UI and messages.
OS_NAME = "macOS" if IS_MAC else "Windows"
PASTE_KEYS = "Cmd+V" if IS_MAC else "Ctrl+V"
STARTUP_LABEL = "Open at login" if IS_MAC else "Start with Windows"
MATCH_SYSTEM_LABEL = "Match macOS" if IS_MAC else "Match Windows"
DEFAULT_MIC_LABEL = "Automatic (new headset, else default)"
THIS_COMPUTER = "this Mac" if IS_MAC else "this PC"
TRAY_PLACE = "in the menu bar at the top of the screen" if IS_MAC else "near the clock"
SETTINGS_HOW = ("click the mic icon in the menu bar, or open Floice again from Applications" if IS_MAC
                else "right-click the mic icon near the clock")
MIC_PRIVACY = ("System Settings > Privacy & Security > Microphone" if IS_MAC
               else "Windows Settings > Privacy > Microphone")

# How each modifier is written on screen.
_MOD_LABELS = (
    {"ctrl": "Control", "alt": "Option", "shift": "Shift", "cmd": "Command"} if IS_MAC
    else {"ctrl": "Ctrl", "alt": "Alt", "shift": "Shift", "win": "Win"}
)
MODIFIER_ORDER = ("ctrl", "alt", "shift", "cmd") if IS_MAC else ("ctrl", "alt", "shift", "win")

# One key on its own as the shortcut: one side of a modifier (hold Right Ctrl and talk),
# or a key nobody types with (F-keys, Caps Lock).
SIDE_KEYS = (("lctrl", "rctrl", "lalt", "ralt", "lshift", "rshift", "lcmd", "rcmd") if IS_MAC
             else ("lctrl", "rctrl", "lalt", "ralt", "lshift", "rshift", "lwin", "rwin"))
BARE_KEYS = frozenset({f"f{i}" for i in range(1, 21)} if IS_MAC
                      else {f"f{i}" for i in range(1, 25)} | {"capslock", "scrolllock", "pause", "insert"})
_SOLO_LABELS = (
    {"lctrl": "Left Control", "rctrl": "Right Control", "lalt": "Left Option", "ralt": "Right Option",
     "lshift": "Left Shift", "rshift": "Right Shift", "lcmd": "Left Command", "rcmd": "Right Command"}
    if IS_MAC else
    {"lctrl": "Left Ctrl", "rctrl": "Right Ctrl", "lalt": "Left Alt", "ralt": "Right Alt",
     "lshift": "Left Shift", "rshift": "Right Shift", "lwin": "Left Win", "rwin": "Right Win",
     "capslock": "Caps Lock", "scrolllock": "Scroll Lock"}
)
# Extra mouse buttons that can be the shortcut (never the left or right button).
MOUSE_BUTTONS = ("mouse3", "mouse4", "mouse5")  # middle (wheel click), side Back, side Forward
_SOLO_LABELS.update({"mouse3": "Middle mouse button", "mouse4": "Mouse Back button",
                     "mouse5": "Mouse Forward button"})
DEFAULT_HOTKEY = "ralt" if IS_MAC else "lalt"  # Right Option on a Mac, Left Alt on Windows


def solo_key(hotkey: str) -> str | None:
    """The key name if the shortcut is one key on its own ('rctrl', 'f8'), else None."""
    t = (hotkey or "").strip().lower().replace(" ", "")
    if t and "+" not in t and (t in SIDE_KEYS or t in BARE_KEYS or t in MOUSE_BUTTONS):
        return t
    return None


def is_mouse(hotkey: str) -> bool:
    return solo_key(hotkey) in MOUSE_BUTTONS


def pretty_hotkey(hotkey: str, sep: str = "+") -> str:
    """'ctrl+alt+d' -> 'Ctrl+Alt+D' (Windows) or 'Control+Option+D' (Mac)."""
    parts = []
    for p in hotkey.split("+"):
        p = p.strip().lower()
        if not p:
            continue
        parts.append(_SOLO_LABELS.get(p) or _MOD_LABELS.get(p) or (p.capitalize() if len(p) > 1 else p.upper()))
    return sep.join(parts)


def parse_combo(text: str, modifiers: dict, keys: dict, modifier_hint: str) -> tuple[int, int]:
    """Shared hotkey parser. 'ctrl+alt+space' -> (modifier flags, key code), using the
    platform's own tables. Raises HotkeyError with a friendly message."""
    parts = [p.strip().lower() for p in text.replace(" ", "").split("+")]
    # Allow "+" as the key itself, e.g. "ctrl++".
    if text.strip().endswith("++"):
        parts = [p for p in parts if p] + ["="]  # the =/+ key
    parts = [p for p in parts if p]
    if not parts:
        raise HotkeyError("The hotkey is empty.")
    mods = 0
    for p in parts[:-1]:
        if p not in modifiers:
            raise HotkeyError(f'Unknown modifier "{p}" in hotkey "{text}". Use {modifier_hint}.')
        mods |= modifiers[p]
    key = parts[-1]
    if key in modifiers:
        raise HotkeyError(f'The hotkey "{text}" needs a normal key at the end, for example ctrl+alt+d.')
    if key not in keys:
        raise HotkeyError(f'Unknown key "{key}" in hotkey "{text}".')
    if mods == 0:
        raise HotkeyError(f'The hotkey "{text}" needs at least one modifier ({modifier_hint}).')
    return mods, keys[key]
