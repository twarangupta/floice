"""Start Floice when you log in: a Run registry value on Windows, a LaunchAgent on macOS.
Works for the built app and for running from source (scripts/run.pyw)."""

from __future__ import annotations

import logging

from .platforms import system

log = logging.getLogger(__name__)


def startup_command() -> str:
    return system.startup_command()


def is_enabled() -> bool:
    return system.read_startup() is not None


def set_enabled(enabled: bool) -> None:
    try:
        system.write_startup(enabled)
        log.info("Start at login: %s", enabled)
    except OSError:
        log.exception("Could not change the start at login setting")


def refresh() -> None:
    """If start at login is on but Floice was moved, point it at the current location."""
    current = system.read_startup()
    if current is not None and current != startup_command():
        set_enabled(True)
