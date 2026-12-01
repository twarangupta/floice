"""macOS auto paste: press Cmd+V in the active app with Quartz events.

Needs the Accessibility permission. Never presses Return.
"""

from __future__ import annotations

import logging
import os
import time

from .mac_hotkey import COMMAND, MOD_MASK

log = logging.getLogger(__name__)

KEY_V = 9  # virtual key code of V


def _modifiers_down(quartz) -> bool:
    return bool(quartz.CGEventSourceFlagsState(quartz.kCGEventSourceStateHIDSystemState) & MOD_MASK)


def _foreground_is_ours() -> bool:
    try:
        from AppKit import NSWorkspace
        app = NSWorkspace.sharedWorkspace().frontmostApplication()
        return app is None or app.processIdentifier() == os.getpid()
    except Exception:
        return False


def paste_now(wait_for_release: float = 1.5) -> bool:
    """Press Cmd+V in the active app. Returns True if the keys were sent.

    Waits until Shift, Control, Option and Command are released first, otherwise the
    paste would become something like Cmd+Option+V."""
    from .mac import is_trusted
    if not is_trusted():
        log.info("Auto-paste skipped: Accessibility permission is off")
        return False
    try:
        import Quartz
    except ImportError:
        log.warning("Auto-paste skipped: PyObjC (Quartz) is missing")
        return False
    deadline = time.monotonic() + wait_for_release
    while _modifiers_down(Quartz):
        if time.monotonic() > deadline:
            log.info("Auto-paste skipped: modifier keys still held")
            return False
        time.sleep(0.02)
    if _foreground_is_ours():
        log.info("Auto-paste skipped: no other app is active")
        return False
    time.sleep(0.03)  # let the clipboard settle
    source = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStateHIDSystemState)
    for down in (True, False):
        event = Quartz.CGEventCreateKeyboardEvent(source, KEY_V, down)
        Quartz.CGEventSetFlags(event, COMMAND)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
    return True
