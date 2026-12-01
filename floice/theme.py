"""Floice look: dark (default), light, or match the system (Windows or macOS).

Colour rule used everywhere:
    grey  = surfaces and text
    blue  = anything you can click
    red   = recording right now
    green = done
"""

from __future__ import annotations

import logging

from .platforms import system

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


def system_uses_light() -> bool:
    return system.uses_light_theme()


def resolve(mode: str | None) -> str:
    """'dark', 'light' or 'system' -> 'dark' or 'light'."""
    if mode == "light":
        return "light"
    if mode == "system":
        return "light" if system_uses_light() else "dark"
    return "dark"


def apply_menus(mode: str | None) -> None:
    """Dark or light native menus (the tray menu on Windows)."""
    system.apply_menus(mode)


def title_bar(window, dark: bool) -> None:
    """Dark or light title bar for a Tk window (Windows only)."""
    system.title_bar(window, dark)
