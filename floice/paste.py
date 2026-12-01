"""Auto paste: press Ctrl+V (Cmd+V on a Mac) in the active app. Never presses Enter."""

from __future__ import annotations

from .platforms import IS_MAC

if IS_MAC:
    from .platforms import mac_paste as _impl
    from .platforms.mac_paste import paste_now, remember_target
else:
    from .platforms import win_paste as _impl
    from .platforms.win_paste import paste_now

    def remember_target() -> None:
        """Only needed on a Mac."""


def skip_reason() -> str | None:
    """Why the last paste_now() did not paste (Mac only), or None."""
    return getattr(_impl, "last_skip_reason", None)


__all__ = ["paste_now", "remember_target", "skip_reason"]
