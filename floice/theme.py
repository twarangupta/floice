"""Floice look: dark (default), light, or match Windows.

Colour rule used everywhere:
    grey  = surfaces and text
    blue  = anything you can click
    red   = recording right now
    green = done
"""

from __future__ import annotations

import ctypes
import logging
import winreg

log = logging.getLogger(__name__)

MODES = ("dark", "light", "system")

# The pill and startup card (RGB tuples, drawn with Pillow).
OVERLAY = {
    "dark": {
        "key": (1, 2, 3),           # transparent colour around the shapes
        "bg": (28, 28, 28),         # #1c1c1c, same as the settings window
        "border": (56, 56, 56),
        "text": (245, 245, 245),
        "soft": (214, 214, 214),
        "muted": (150, 150, 150),
        "bar": (245, 245, 245),
        "red": (244, 63, 94),
        "green": (16, 185, 129),
        "blue": (87, 200, 255),     # #57c8ff, the settings accent in dark mode
        "hover": (56, 56, 56),
        "badge": (43, 43, 43),
    },
    "light": {
        "key": (253, 254, 252),
        "bg": (250, 250, 250),      # #fafafa, same as the settings window
        "border": (214, 214, 214),
        "text": (27, 27, 27),
        "soft": (64, 64, 64),
        "muted": (110, 110, 110),
        "bar": (40, 40, 40),
        "red": (230, 45, 80),
        "green": (12, 160, 110),
        "blue": (0, 95, 184),       # #005fb8, the settings accent in light mode
        "hover": (228, 228, 228),
        "badge": (232, 232, 232),
    },
}

# Plain tk widgets in the settings window that the Sun Valley theme does not style.
WINDOW = {
    "dark": {"bg": "#1c1c1c", "card": "#2b2b2b", "text": "#ffffff", "muted": "#a0a0a0",
             "field_border": "#3a3a3a", "focus": "#57c8ff", "accent": "#57c8ff",
             "nav_sel": "#2d2d2d", "nav_hover": "#262626"},
    "light": {"bg": "#fafafa", "card": "#ffffff", "text": "#1b1b1b", "muted": "#5f5f5f",
              "field_border": "#d0d0d0", "focus": "#005fb8", "accent": "#005fb8",
              "nav_sel": "#ebebeb", "nav_hover": "#f2f2f2"},
}


def windows_uses_light() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 1
    except OSError:
        return False


def resolve(mode: str | None) -> str:
    """'dark', 'light' or 'system' -> 'dark' or 'light'."""
    if mode == "light":
        return "light"
    if mode == "system":
        return "light" if windows_uses_light() else "dark"
    return "dark"


def apply_menus(mode: str | None) -> None:
    """Dark or light native menus (the tray menu). Windows 10 1903 and newer."""
    value = {"dark": 2, "light": 3, "system": 1}.get(mode or "dark", 2)  # ForceDark / ForceLight / AllowDark
    try:
        uxtheme = ctypes.WinDLL("uxtheme")
        set_preferred_app_mode = uxtheme[135]
        set_preferred_app_mode.argtypes = [ctypes.c_int]
        set_preferred_app_mode(value)
        uxtheme[136]()  # FlushMenuThemes
    except Exception:
        log.debug("Menu theme not available", exc_info=True)


def title_bar(hwnd: int, dark: bool) -> None:
    try:
        value = ctypes.c_int(1 if dark else 0)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass
