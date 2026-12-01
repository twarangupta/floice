"""macOS pieces: message box, single instance, open at login, sounds, light or dark mode,
fonts, permissions and the no-focus overlay window.

AppKit and Quartz come from PyObjC (installed only on macOS, see requirements.txt).
"""

from __future__ import annotations

import logging
import os
import plistlib
import shlex
import subprocess
import sys
from pathlib import Path

log = logging.getLogger(__name__)


def app_dir(name: str) -> Path:
    return Path.home() / "Library" / "Application Support" / name


# ---------------------------------------------------------------- messages and files

def _applescript_text(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def show_message(title: str, text: str, error: bool = False) -> None:
    """A native dialog, so problems are visible even without a console."""
    script = (f"display dialog {_applescript_text(text)} with title {_applescript_text(title)} "
              f'buttons {{"OK"}} default button "OK" with icon {"stop" if error else "note"}')
    try:
        subprocess.run(["osascript", "-e", script], capture_output=True, timeout=3600)
    except Exception:
        log.exception("Could not show a message")


_lock_file = None


def already_running() -> bool:
    """Single instance check with a lock file (released by the system when Floice exits)."""
    global _lock_file
    import fcntl
    from .. import config
    config.APP_DIR.mkdir(parents=True, exist_ok=True)
    _lock_file = open(config.APP_DIR / "floice.lock", "w")
    try:
        fcntl.flock(_lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return True
    return False


def open_text_file(path: Path) -> None:
    try:
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        subprocess.Popen(["open", "-t", str(path)])
    except OSError:
        log.exception("Could not open %s", path)


def play_sound(path: Path) -> None:
    subprocess.Popen(["afplay", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# ---------------------------------------------------------------- permissions

ACCESSIBILITY_HELP = (
    "Turn on Floice in Accessibility (opened for you). "
    "Already on? Remove it with the minus button and turn it on again."
)


def is_trusted() -> bool:
    """True if Floice may watch the shortcut and press Cmd+V (Accessibility permission)."""
    try:
        from ApplicationServices import AXIsProcessTrusted
        return bool(AXIsProcessTrusted())
    except Exception:
        log.debug("Could not check Accessibility permission", exc_info=True)
        return True  # do not block on a failed check


def _clear_stale_permission() -> None:
    """After an update the Accessibility switch can still show "on" for the old copy of
    Floice while macOS refuses the new one. Clear Floice's entry once per new version,
    so macOS asks again and the switch really applies to this copy."""
    if not getattr(sys, "frozen", False):
        return
    try:
        from .. import __version__
        app_dir = Path.home() / "Library" / "Application Support" / "Floice"
        marker = app_dir / "permission-version.txt"
        seen = marker.read_text(encoding="utf-8").strip() if marker.exists() else ""
        if seen == __version__:
            return
        app_dir.mkdir(parents=True, exist_ok=True)
        marker.write_text(__version__, encoding="utf-8")
        if not is_trusted():
            subprocess.run(["tccutil", "reset", "Accessibility", "app.floice"],
                           capture_output=True, timeout=10)
            log.info("Cleared the old Accessibility entry (previous version %s)", seen or "unknown")
    except Exception:
        log.debug("Could not clear the old Accessibility entry", exc_info=True)


def request_permissions() -> None:
    """Ask for Accessibility permission once (macOS shows its own prompt)."""
    _clear_stale_permission()
    try:
        from ApplicationServices import AXIsProcessTrustedWithOptions, kAXTrustedCheckOptionPrompt
        if not AXIsProcessTrustedWithOptions({kAXTrustedCheckOptionPrompt: True}):
            log.info("Accessibility permission not granted yet")
    except Exception:
        log.debug("Could not request Accessibility permission", exc_info=True)


_previous_app = None  # the app that was in front before Floice opened a window


def activate_app() -> None:
    """Bring Floice to the front, so a window it opens (Settings, the key prompt) gets focus."""
    global _previous_app
    try:
        from AppKit import NSApplication, NSWorkspace
        front = NSWorkspace.sharedWorkspace().frontmostApplication()
        if front is not None and front.processIdentifier() != os.getpid():
            _previous_app = front
        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
    except Exception:
        log.debug("Could not activate Floice", exc_info=True)


def release_front() -> None:
    """After Floice closes its window, give the front back to the app that had it.
    Otherwise Floice stays the active app and the next paste has nowhere to go."""
    try:
        from AppKit import NSWorkspace
        front = NSWorkspace.sharedWorkspace().frontmostApplication()
        if front is not None and front.processIdentifier() != os.getpid():
            return  # the user already moved on
        if _previous_app is not None and not _previous_app.isTerminated():
            _previous_app.activateWithOptions_(2)  # NSApplicationActivateIgnoringOtherApps
        else:
            from AppKit import NSApplication
            NSApplication.sharedApplication().hide_(None)  # macOS picks the next app
    except Exception:
        log.debug("Could not release the front", exc_info=True)


def open_accessibility_settings() -> None:
    subprocess.Popen(["open", "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"])


# ---------------------------------------------------------------- open at login

AGENT_LABEL = "app.floice.login"
AGENT_PATH = Path.home() / "Library" / "LaunchAgents" / f"{AGENT_LABEL}.plist"


def _program() -> list[str]:
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable).resolve()
        app = next((p for p in exe.parents if p.suffix == ".app"), None)
        return ["/usr/bin/open", "-a", str(app)] if app else [str(exe)]
    script = Path(__file__).resolve().parents[2] / "scripts" / "run.pyw"
    return [sys.executable, str(script)]


def startup_command() -> str:
    return shlex.join(_program())


def read_startup() -> str | None:
    try:
        with open(AGENT_PATH, "rb") as f:
            return shlex.join(plistlib.load(f).get("ProgramArguments", []))
    except (OSError, ValueError, plistlib.InvalidFileException):
        return None


def write_startup(enabled: bool) -> None:
    if enabled:
        AGENT_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(AGENT_PATH, "wb") as f:
            plistlib.dump({"Label": AGENT_LABEL, "ProgramArguments": _program(),
                           "RunAtLoad": True, "ProcessType": "Interactive"}, f)
    else:
        AGENT_PATH.unlink(missing_ok=True)


# ---------------------------------------------------------------- look

def uses_light_theme() -> bool:
    try:
        out = subprocess.run(["defaults", "read", "-g", "AppleInterfaceStyle"],
                             capture_output=True, text=True, timeout=5)
        return out.stdout.strip().lower() != "dark"
    except Exception:
        return False


def apply_menus(mode: str | None) -> None:
    """The menu bar menu follows macOS by itself."""


def title_bar(window, dark: bool) -> None:
    """macOS draws the title bar itself."""


# Settings window fonts. Tk on macOS measures in points, so sizes are scaled up a little.
UI_FONTS = {
    "text": ("SF Pro Text", "SF Pro", "Helvetica Neue"),
    "strong": ("SF Pro Text", "SF Pro", "Helvetica Neue"),
    "display": ("SF Pro Display", "SF Pro", "Helvetica Neue"),
    "small": ("SF Pro Text", "SF Pro", "Helvetica Neue"),
}
UI_FONT_FALLBACK = "Helvetica Neue"
UI_FONT_SCALE = 1.3
UI_BOLD = ("strong", "display")

_REGULAR = [("/System/Library/Fonts/SFNS.ttf", 0, "Regular"),
            ("/System/Library/Fonts/Helvetica.ttc", 0, None),
            ("/System/Library/Fonts/Supplemental/Arial.ttf", 0, None),
            ("/Library/Fonts/Arial.ttf", 0, None)]
_BOLD = [("/System/Library/Fonts/SFNS.ttf", 0, "Semibold"),
         ("/System/Library/Fonts/Helvetica.ttc", 1, None),
         ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 0, None),
         ("/Library/Fonts/Arial Bold.ttf", 0, None)]


def load_font(px: float, bold: bool = False):
    """Pillow font for the overlay."""
    from PIL import ImageFont
    for path, index, variation in (_BOLD if bold else _REGULAR):
        try:
            font = ImageFont.truetype(path, max(8, round(px)), index=index)
        except OSError:
            continue
        if variation:
            try:
                font.set_variation_by_name(variation)
            except Exception:
                pass
        return font
    return ImageFont.load_default()


# ---------------------------------------------------------------- display

def enable_dpi_awareness() -> None:
    """Not needed on macOS."""


def refresh_rate() -> int:
    try:
        from AppKit import NSScreen
        hz = int(NSScreen.mainScreen().maximumFramesPerSecond())
    except Exception:
        hz = 60
    return max(60, min(120, hz or 60))


def precise_timers(on: bool) -> None:
    """Not needed on macOS."""


def work_area_at_cursor(root=None) -> tuple[int, int, int, int]:
    """Visible area (screen minus menu bar and Dock) of the screen under the mouse,
    in Tk coordinates (top left of the main screen is 0, 0)."""
    try:
        from AppKit import NSEvent, NSScreen
        mouse = NSEvent.mouseLocation()
        screens = NSScreen.screens()
        main_h = screens[0].frame().size.height
        chosen = screens[0]
        for screen in screens:
            f = screen.frame()
            if (f.origin.x <= mouse.x <= f.origin.x + f.size.width
                    and f.origin.y <= mouse.y <= f.origin.y + f.size.height):
                chosen = screen
                break
        v = chosen.visibleFrame()
        left = int(v.origin.x)
        top = int(main_h - (v.origin.y + v.size.height))
        return left, top, left + int(v.size.width), top + int(v.size.height)
    except Exception:
        log.debug("Could not read the screen size", exc_info=True)
        if root is not None:
            return 0, 25, root.winfo_screenwidth(), root.winfo_screenheight()
        return 0, 25, 1440, 900


TRAY_CORNER = "top"  # the menu bar icon is at the top right


# ---------------------------------------------------------------- overlay window

class OverlayWindow:
    """The overlay's Tk root window on macOS: a floating panel that does not activate
    Floice, so the app you are typing in keeps the keyboard. Uses real transparency."""

    def __init__(self, root, key: str):
        import tkinter as tk
        # A fresh Toplevel, styled before it is ever shown. macOS ignores style changes
        # on a window that already exists (the Tk root does by now).
        root = tk.Toplevel(root)
        root.withdraw()
        self.root = self.widget = root
        self._shown = False
        # FLOICE_OVERLAY and FLOICE_OVERLAY_TRANSPARENT are only for trying variants in
        # the build's screenshots. Default: a borderless window (no title bar, never
        # takes the keyboard) with real transparency.
        style = os.environ.get("FLOICE_OVERLAY", "borderless")
        # Tk's -transparent mode draws nothing inside the window (checked in the build
        # screenshots), so the pill uses a solid background and macOS rounds the corners.
        transparent = os.environ.get("FLOICE_OVERLAY_TRANSPARENT", "0") == "1"
        self._round = os.environ.get("FLOICE_OVERLAY_ROUND", "1") == "1"
        self._radius = 0.0
        self._nswindow = None
        root.title("Floice overlay")
        self._use_alpha = os.environ.get("FLOICE_OVERLAY_ALPHA", "1") == "1"
        self._logged = False
        styled = style == "plain"
        if style == "help":
            for attrs in ("noActivates", "none"):
                try:
                    root.tk.call("::tk::unsupported::MacWindowStyle", "style", root._w, "help", attrs)
                    styled = True
                    break
                except tk.TclError:
                    continue
        if not styled:
            root.overrideredirect(True)
        root.attributes("-topmost", True)
        self.rgba = True
        self._bg = "systemTransparent"
        try:
            if not transparent:
                raise tk.TclError("solid background requested")
            root.attributes("-transparent", True)
            root.configure(bg=self._bg)
        except tk.TclError:
            log.warning("Transparent windows not available, using a solid background")
            self.rgba = False
            self._bg = key
            root.configure(bg=key)
        self.set_alpha(0.0)
        log.info("Overlay window: style=%s transparent=%s alpha=%s", style, self.rgba, self._use_alpha)

    def _find_nswindow(self):
        if self._nswindow is None:
            try:
                from AppKit import NSApplication
                for w in NSApplication.sharedApplication().windows():
                    if w.title() == "Floice overlay":
                        self._nswindow = w
                        break
            except Exception:
                log.debug("Could not find the overlay NSWindow", exc_info=True)
        return self._nswindow

    def set_radius(self, radius: float) -> None:
        self._radius = radius
        self._apply_radius()

    def _apply_radius(self) -> None:
        if not self._round or not self._shown:
            return
        w = self._find_nswindow()
        if w is None:
            return
        try:
            from AppKit import NSColor
            w.setOpaque_(False)
            w.setBackgroundColor_(NSColor.clearColor())
            w.setHasShadow_(False)
            view = w.contentView()
            view.setWantsLayer_(True)
            layer = view.layer()
            if abs(layer.cornerRadius() - self._radius) > 0.5:
                layer.setCornerRadius_(self._radius)
            layer.setMasksToBounds_(True)
        except Exception:
            log.debug("Could not round the overlay", exc_info=True)
            self._round = False

    def set_alpha(self, a: float) -> None:
        if self._use_alpha:
            self.root.attributes("-alpha", a)

    def _log_state(self) -> None:
        """Log what macOS thinks of Floice's windows (for the build screenshots)."""
        try:
            r = self.root
            log.info("Overlay Tk: mapped=%s geometry=%s alpha=%s viewable=%s",
                     r.winfo_ismapped(), r.winfo_geometry(), r.attributes("-alpha"), r.winfo_viewable())
            from AppKit import NSApplication
            for w in NSApplication.sharedApplication().windows():
                f = w.frame()
                log.info("NSWindow %r visible=%s alpha=%.2f level=%s frame=(%d,%d %dx%d) opaque=%s",
                         w.title(), w.isVisible(), w.alphaValue(), w.level(),
                         f.origin.x, f.origin.y, f.size.width, f.size.height, w.isOpaque())
        except Exception:
            log.exception("Could not log the overlay state")

    def background(self, key: str) -> str:
        return self._bg

    def realize(self, alpha: float) -> None:
        self.set_alpha(alpha)

    def set_key(self, key: str) -> None:
        if not self.rgba:
            self._bg = key
            self.root.configure(bg=key)

    def is_visible(self) -> bool:
        return self._shown

    def place(self, x: int, y: int, w: int, h: int) -> None:
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        if not self._shown:
            self.root.deiconify()
            self.root.attributes("-topmost", True)
            self.root.geometry(f"{w}x{h}+{x}+{y}")  # again: a withdrawn window may forget it
            self._shown = True
            self._apply_radius()
            if not self._logged:
                self._logged = True
                self.root.after(400, self._log_state)
            # Showing a window can make Floice the active app. Hand the keyboard
            # back to the app the user is typing in.
            from .mac_paste import give_back_front
            self.root.after(30, give_back_front)

    def hide(self) -> None:
        if self._shown:
            self.root.withdraw()
            self._shown = False


# ---------------------------------------------------------------- menu bar icon

def tray_options() -> dict:
    return {}


def show_tray(icon) -> None:
    """AppKit must only be used from the main thread, so show the icon here instead of
    letting pystray do it from its setup thread. Tk's event loop drives the menu."""
    icon.run_detached(setup=lambda _icon: None)
    icon.visible = True


def hide_tray(icon) -> None:
    icon.visible = False

