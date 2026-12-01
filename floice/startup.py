"""Start with Windows: a value under HKCU\\...\\Run. Works for the .exe and for pythonw + scripts/run.pyw."""

from __future__ import annotations

import logging
import sys
import winreg
from pathlib import Path

log = logging.getLogger(__name__)

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "Floice"


def startup_command() -> str:
    if getattr(sys, "frozen", False):  # PyInstaller .exe
        return f'"{Path(sys.executable).resolve()}"'
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    if not pythonw.is_file():
        pythonw = Path(sys.executable)
    script = Path(__file__).resolve().parent.parent / "scripts" / "run.pyw"
    return f'"{pythonw}" "{script}"'


def _read() -> str | None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _ = winreg.QueryValueEx(key, VALUE_NAME)
            return str(value)
    except OSError:
        return None


def is_enabled() -> bool:
    return _read() is not None


def set_enabled(enabled: bool) -> None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, startup_command())
            else:
                try:
                    winreg.DeleteValue(key, VALUE_NAME)
                except FileNotFoundError:
                    pass
        log.info("Start with Windows: %s", enabled)
    except OSError:
        log.exception("Could not change the Start with Windows setting")


def refresh() -> None:
    """If start with Windows is on but Floice was moved, point it at the current location."""
    current = _read()
    if current is not None and current != startup_command():
        set_enabled(True)
