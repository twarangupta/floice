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

# The app that was in front when recording started. If Floice's own windows take
# the front while it listens, this app is brought back before pasting.
_target = None

# Why the last paste_now() did not paste: "permission", "modifiers", "no_app" or None.
last_skip_reason = None


def _modifiers_down(quartz) -> bool:
    return bool(quartz.CGEventSourceFlagsState(quartz.kCGEventSourceStateHIDSystemState) & MOD_MASK)


def _foreground_is_ours() -> bool:
    try:
        from AppKit import NSWorkspace
        app = NSWorkspace.sharedWorkspace().frontmostApplication()
        return app is None or app.processIdentifier() == os.getpid()
    except Exception:
        return False


def _frontmost():
    try:
        from AppKit import NSWorkspace
        return NSWorkspace.sharedWorkspace().frontmostApplication()
    except Exception:
        return None


def remember_target() -> None:
    """Called when recording starts: remember the app the text should go to."""
    global _target
    app = _frontmost()
    if app is not None and app.processIdentifier() != os.getpid():
        _target = app
        log.info("Paste target: %s", app.localizedName())


def give_back_front() -> None:
    """If showing the pill made Floice the active app, make the remembered app active
    again right away, so its text field keeps the keyboard. Does not wait."""
    try:
        if _target is not None and not _target.isTerminated() and _foreground_is_ours():
            _target.activateWithOptions_(2)  # NSApplicationActivateIgnoringOtherApps
    except Exception:
        log.debug("Could not give the front back", exc_info=True)


def _bring_back_target() -> bool:
    """If Floice is in front, give the front back to the remembered app."""
    if _target is None or _target.isTerminated():
        return False
    try:
        _target.activateWithOptions_(2)  # NSApplicationActivateIgnoringOtherApps
    except Exception:
        log.debug("Could not bring back %s", _target, exc_info=True)
        return False
    deadline = time.monotonic() + 0.6
    while time.monotonic() < deadline:
        if not _foreground_is_ours():
            time.sleep(0.05)  # let its text field get focus again
            return True
        time.sleep(0.02)
    return False


def paste_now(wait_for_release: float = 1.5) -> bool:
    """Press Cmd+V in the active app. Returns True if the keys were sent.

    Waits until Shift, Control, Option and Command are released first, otherwise the
    paste would become something like Cmd+Option+V."""
    global last_skip_reason
    last_skip_reason = None
    from .mac import is_trusted
    if not is_trusted():
        log.info("Auto-paste skipped: Accessibility permission is off")
        last_skip_reason = "permission"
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
            last_skip_reason = "modifiers"
            return False
        time.sleep(0.02)
    if _foreground_is_ours() and not _bring_back_target():
        log.info("Auto-paste skipped: no other app is active")
        last_skip_reason = "no_app"
        return False
    time.sleep(0.03)  # let the clipboard settle
    source = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStateHIDSystemState)
    for down in (True, False):
        event = Quartz.CGEventCreateKeyboardEvent(source, KEY_V, down)
        Quartz.CGEventSetFlags(event, COMMAND)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
    app = _frontmost()
    log.info("Pasted into %s", app.localizedName() if app is not None else "unknown app")
    return True
