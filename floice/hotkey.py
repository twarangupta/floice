"""Global shortcut. The code for each platform is in floice/platforms."""

from __future__ import annotations

from .platforms import IS_MAC, HotkeyError

if IS_MAC:
    from .platforms.mac_hotkey import HotkeyListener, KeyRecorder, KeyWatcher, parse_hotkey
else:
    from .platforms.win_hotkey import HotkeyListener, KeyWatcher, parse_hotkey

    KeyRecorder = None  # Windows records new shortcuts with Tk key events instead

__all__ = ["HotkeyError", "HotkeyListener", "KeyRecorder", "KeyWatcher", "parse_hotkey"]
