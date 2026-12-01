"""Auto paste: press Ctrl+V (Cmd+V on a Mac) in the active app. Never presses Enter."""

from __future__ import annotations

from .platforms import IS_MAC

if IS_MAC:
    from .platforms.mac_paste import paste_now
else:
    from .platforms.win_paste import paste_now

__all__ = ["paste_now"]
