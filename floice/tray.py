"""Tray icon (menu bar icon on a Mac). Menu clicks only post events to the controller."""

from __future__ import annotations

import logging
from pathlib import Path

import pystray
from PIL import Image, ImageDraw

from . import config, startup
from .platforms import STARTUP_LABEL, system

log = logging.getLogger(__name__)

IDLE_COLOR = (45, 45, 48, 255)
RECORDING_COLOR = (220, 53, 69, 255)


def make_icon(background=IDLE_COLOR, size: int = 64) -> Image.Image:
    """A white microphone on a round background, drawn at 4x and scaled down for smooth edges."""
    s = size * 4
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((0, 0, s - 1, s - 1), fill=background)
    white = (255, 255, 255, 255)
    u = s / 64  # one unit on a 64 px grid
    d.rounded_rectangle((24 * u, 12 * u, 40 * u, 38 * u), radius=8 * u, fill=white)   # capsule
    d.arc((17 * u, 22 * u, 47 * u, 46 * u), start=0, end=180, fill=white, width=int(3 * u))  # holder
    d.line((32 * u, 46 * u, 32 * u, 52 * u), fill=white, width=int(3 * u))           # stand
    d.line((25 * u, 52 * u, 39 * u, 52 * u), fill=white, width=int(3 * u))           # base
    return img.resize((size, size), Image.LANCZOS)


def short_label(text: str, limit: int = 48) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 3].rstrip() + "..."


def open_in_notepad(path: Path) -> None:
    """Open a text file in Notepad (TextEdit on a Mac)."""
    system.open_text_file(path)


class Tray:
    def __init__(self, controller, hotkey: str):
        self.controller = controller
        self.hotkey = hotkey
        self._update: tuple[str, object] | None = None  # (version, show callback)
        self._mic = ""
        self._icons = {False: make_icon(IDLE_COLOR), True: make_icon(RECORDING_COLOR)}
        self.icon = pystray.Icon("Floice", self._icons[False], f"Floice ({hotkey})", self._menu(),
                                **system.tray_options())

    def _menu(self) -> pystray.Menu:
        return pystray.Menu(
            pystray.MenuItem(f"Floice ({self.hotkey})", None, enabled=False),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Recent", pystray.Menu(self._recent_items)),
            pystray.MenuItem("Settings", lambda icon, item: self.controller.post("settings"), default=True),
            pystray.MenuItem("Open history", lambda icon, item: open_in_notepad(config.HISTORY_PATH)),
            pystray.MenuItem("What's new", lambda icon, item: self.controller.post("whats_new")),
            pystray.MenuItem(STARTUP_LABEL, self._toggle_startup,
                             checked=lambda item: startup.is_enabled()),
            self._update_item(),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", lambda icon, item: self.controller.post("quit")),
        )

    def _update_item(self) -> pystray.MenuItem:
        if self._update is not None:
            version, show = self._update
            return pystray.MenuItem(f"Update to {version}", lambda icon, item: show())
        return pystray.MenuItem("Check for updates", lambda icon, item: self.controller.post("update_check"))

    def set_update(self, version: str, show) -> None:
        """Show "Update to X" in the menu."""
        self._update = (version, show)
        self.set_hotkey(self.hotkey)  # rebuilds the menu

    def _recent_items(self):
        recent = list(self.controller.recent)
        if not recent:
            yield pystray.MenuItem("Nothing yet", None, enabled=False)
            return
        for text in recent:
            yield pystray.MenuItem(short_label(text), self._copy_action(text))

    def _toggle_startup(self, icon, item) -> None:
        startup.set_enabled(not startup.is_enabled())
        self.refresh()

    def _copy_action(self, text: str):
        return lambda icon, item: self.controller.post("copy_recent", text)

    # ---- called from the main thread
    def start(self) -> None:
        startup.refresh()
        system.show_tray(self.icon)

    def set_hotkey(self, hotkey: str) -> None:
        self.hotkey = hotkey
        try:
            self.icon.menu = self._menu()
            self.icon.title = self._title()
            self.icon.update_menu()
        except Exception:
            log.debug("Tray hotkey update failed", exc_info=True)

    def refresh(self) -> None:
        try:
            self.icon.update_menu()
        except Exception:
            log.debug("Tray menu update failed", exc_info=True)

    def _title(self, recording: bool = False) -> str:
        mic = f" · Mic: {self._mic}" if self._mic else ""
        return (f"Floice: listening ({self.hotkey} to stop)" if recording else f"Floice ({self.hotkey})") + mic

    def set_mic(self, mic: str) -> None:
        """Show the microphone in use when you hover over the icon."""
        self._mic = mic
        try:
            self.icon.title = self._title()
        except Exception:
            log.debug("Tray title update failed", exc_info=True)

    def set_recording(self, recording: bool) -> None:
        try:
            self.icon.icon = self._icons[recording]
            self.icon.title = self._title(recording)
        except Exception:
            log.debug("Tray icon update failed", exc_info=True)

    def stop(self) -> None:
        try:
            system.hide_tray(self.icon)
        except Exception:
            log.debug("Tray stop failed", exc_info=True)
