"""Windows pieces: message box, single instance, start with Windows, sounds, light or
dark mode, fonts and the no-focus overlay window."""

from __future__ import annotations

import ctypes
import logging
import os
import subprocess
import sys
import winreg
import winsound
from ctypes import wintypes
from pathlib import Path

log = logging.getLogger(__name__)

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.GetParent.argtypes = [wintypes.HWND]
user32.GetParent.restype = wintypes.HWND
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowLongW.restype = ctypes.c_long
user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
user32.SetWindowLongW.restype = ctypes.c_long
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
user32.MonitorFromPoint.restype = wintypes.HANDLE


def app_dir(name: str) -> Path:
    return Path(os.environ.get("APPDATA") or Path.home()) / name


# ---------------------------------------------------------------- messages and files

def show_message(title: str, text: str, error: bool = False) -> None:
    """A Windows message box, so problems are visible even without a console."""
    flags = 0x10 if error else 0x40  # MB_ICONERROR / MB_ICONINFORMATION
    ctypes.windll.user32.MessageBoxW(None, text, title, flags | 0x10000)  # MB_SETFOREGROUND


_instance_mutex = None


def already_running() -> bool:
    """Single instance check with a named mutex."""
    global _instance_mutex
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    _instance_mutex = kernel32.CreateMutexW(None, False, "Local\\Floice.SingleInstance")
    return ctypes.get_last_error() == 183  # ERROR_ALREADY_EXISTS


def open_text_file(path: Path) -> None:
    try:
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        subprocess.Popen(["notepad.exe", str(path)])
    except OSError:
        log.exception("Could not open %s", path)


def play_sound(path: Path) -> None:
    winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)


def request_permissions() -> None:
    """Nothing to ask for on Windows."""


def is_trusted() -> bool:
    return True


def release_front() -> None:
    """Only needed on a Mac."""


def activate_app() -> None:
    """Windows brings a window forward with Tk's own calls."""


# ---------------------------------------------------------------- start with Windows

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "Floice"


def startup_command() -> str:
    if getattr(sys, "frozen", False):  # PyInstaller .exe
        return f'"{Path(sys.executable).resolve()}"'
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    if not pythonw.is_file():
        pythonw = Path(sys.executable)
    script = Path(__file__).resolve().parents[2] / "scripts" / "run.pyw"
    return f'"{pythonw}" "{script}"'


def read_startup() -> str | None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _ = winreg.QueryValueEx(key, VALUE_NAME)
            return str(value)
    except OSError:
        return None


def write_startup(enabled: bool) -> None:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, startup_command())
        else:
            try:
                winreg.DeleteValue(key, VALUE_NAME)
            except FileNotFoundError:
                pass


# ---------------------------------------------------------------- look

def uses_light_theme() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 1
    except OSError:
        return False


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


def title_bar(window, dark: bool) -> None:
    """Dark or light title bar for a Tk window."""
    try:
        hwnd = user32.GetParent(window.winfo_id())
        value = ctypes.c_int(1 if dark else 0)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass


UI_BOLD: tuple = ()  # Segoe UI has separate semibold families

# Settings window fonts: Windows 11's Segoe UI Variable, Segoe UI on Windows 10.
UI_FONTS = {
    "text": ("Segoe UI Variable Text", "Segoe UI"),
    "strong": ("Segoe UI Variable Text Semibold", "Segoe UI Semibold"),
    "display": ("Segoe UI Variable Display Semib", "Segoe UI Semibold"),
    "small": ("Segoe UI Variable Small", "Segoe UI"),
}
UI_FONT_FALLBACK = "Segoe UI"
UI_FONT_SCALE = 1.0

FONT_DIR = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"


def load_font(px: float, bold: bool = False):
    """Pillow font for the overlay."""
    from PIL import ImageFont
    names = ["seguisb.ttf", "segoeuib.ttf"] if bold else ["segoeui.ttf"]
    for name in names + ["arial.ttf"]:
        try:
            return ImageFont.truetype(str(FONT_DIR / name), max(8, round(px)))
        except OSError:
            continue
    return ImageFont.load_default()


# ---------------------------------------------------------------- display

class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


def enable_dpi_awareness() -> None:
    """Call before creating Tk so text is sharp on scaled displays."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


def refresh_rate() -> int:
    """Refresh rate of the main display in Hz (60 if unknown), capped at 144."""
    try:
        gdi32 = ctypes.WinDLL("gdi32")
        hdc = user32.GetDC(None)
        hz = gdi32.GetDeviceCaps(hdc, 116)  # VREFRESH
        user32.ReleaseDC(None, hdc)
    except Exception:
        hz = 60
    return max(60, min(144, hz if hz and hz > 1 else 60))


def precise_timers(on: bool) -> None:
    """Ask Windows for 1 ms timer resolution so frames are evenly spaced."""
    try:
        winmm = ctypes.WinDLL("winmm")
        (winmm.timeBeginPeriod if on else winmm.timeEndPeriod)(1)
    except Exception:
        pass


def work_area_at_cursor(root=None) -> tuple[int, int, int, int]:
    """Work area (screen minus taskbar) of the monitor under the mouse."""
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    info = MONITORINFO()
    info.cbSize = ctypes.sizeof(MONITORINFO)
    monitor = user32.MonitorFromPoint(pt, 2)  # MONITOR_DEFAULTTONEAREST
    if monitor and user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        r = info.rcWork
        return r.left, r.top, r.right, r.bottom
    return 0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)


TRAY_CORNER = "bottom"  # the tray is at the bottom right, near the clock


# ---------------------------------------------------------------- overlay window

GWL_EXSTYLE = -20
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
WS_EX_NOACTIVATE = 0x08000000
SW_HIDE = 0
SW_SHOWNOACTIVATE = 4
HWND_TOPMOST = wintypes.HWND(-1)
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040


class OverlayWindow:
    """The overlay's Tk root window, set up so it never takes keyboard focus.

    The window gets WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST and is shown and
    hidden with ShowWindow(SW_SHOWNOACTIVATE / SW_HIDE) instead of Tk's own calls.
    Transparent parts use a colour key."""

    rgba = False  # frames are drawn on the key colour

    def __init__(self, root, key: str):
        self.root = root
        self.hwnd = None
        root.withdraw()
        root.overrideredirect(True)
        root.configure(bg=key)
        root.attributes("-topmost", True)
        root.attributes("-transparentcolor", key)
        root.attributes("-alpha", 0.0)

    def background(self, key: str) -> str:
        return key

    def realize(self, alpha: float) -> None:
        """Call once the canvas is packed."""
        root = self.root
        root.geometry("10x10+-3000+-3000")
        root.update_idletasks()
        self.hwnd = user32.GetParent(root.winfo_id())
        style = user32.GetWindowLongW(self.hwnd, GWL_EXSTYLE)
        style = (style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST) & ~WS_EX_APPWINDOW
        user32.SetWindowLongW(self.hwnd, GWL_EXSTYLE, style)
        root.deiconify()
        root.update()
        user32.ShowWindow(self.hwnd, SW_HIDE)
        root.attributes("-alpha", alpha)

    def set_key(self, key: str) -> None:
        self.root.configure(bg=key)
        self.root.attributes("-transparentcolor", key)

    def is_visible(self) -> bool:
        return bool(user32.IsWindowVisible(self.hwnd))

    def place(self, x: int, y: int, w: int, h: int) -> None:
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        user32.SetWindowPos(self.hwnd, HWND_TOPMOST, x, y, w, h, SWP_NOACTIVATE | SWP_SHOWWINDOW)
        user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)

    def hide(self) -> None:
        user32.ShowWindow(self.hwnd, SW_HIDE)


# ---------------------------------------------------------------- tray

def tray_options() -> dict:
    return {}


def show_tray(icon) -> None:
    """Show the tray icon. pystray runs its own thread for the Windows tray."""
    icon.run_detached()


def hide_tray(icon) -> None:
    icon.stop()
