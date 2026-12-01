"""Floating overlay: a small dark pill near the bottom of the screen.

It never takes keyboard focus, so the app you are typing in stays active. The
window gets WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST and is shown and
hidden with ShowWindow(SW_SHOWNOACTIVATE / SW_HIDE) instead of Tk's own calls.

Every frame is drawn with Pillow at 3x size and scaled down, which gives smooth,
anti-aliased shapes. Tk only shows the finished image.

All methods must be called on the Tk (main) thread.
"""

from __future__ import annotations

import ctypes
import logging
import math
import os
import time
import tkinter as tk
from ctypes import wintypes
from pathlib import Path
from typing import Callable

from PIL import Image, ImageDraw, ImageFont, ImageTk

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
MONITOR_DEFAULTTONEAREST = 2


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


def work_area_at_cursor() -> tuple[int, int, int, int]:
    """Work area (screen minus taskbar) of the monitor under the mouse."""
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    info = MONITORINFO()
    info.cbSize = ctypes.sizeof(MONITORINFO)
    monitor = user32.MonitorFromPoint(pt, MONITOR_DEFAULTTONEAREST)
    if monitor and user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        r = info.rcWork
        return r.left, r.top, r.right, r.bottom
    return 0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)


# ---------------------------------------------------------------- look

from . import theme  # noqa: E402

WHITE = (255, 255, 255)  # glyphs on coloured badges, the same in both themes
COL: dict = dict(theme.OVERLAY["dark"])  # current palette, replaced by Overlay.set_theme


def _hex(rgb) -> str:
    return "#%02x%02x%02x" % tuple(rgb[:3])


SS = 3        # supersampling factor
BARS = 18
ALPHA = 0.97  # window opacity

FONT_DIR = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"


def load_font(px: float, bold: bool = False) -> ImageFont.FreeTypeFont:
    names = ["seguisb.ttf", "segoeuib.ttf"] if bold else ["segoeui.ttf"]
    for name in names + ["arial.ttf"]:
        try:
            return ImageFont.truetype(str(FONT_DIR / name), max(8, round(px)))
        except OSError:
            continue
    return ImageFont.load_default()


def ease_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def ease_in(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * t


def pretty_hotkey(hotkey: str) -> str:
    return "+".join(p.capitalize() if len(p) > 1 else p.upper() for p in hotkey.split("+"))


class Frame:
    """One picture of the overlay. Shapes are drawn at SS x size; text is added after scaling down."""

    def __init__(self, w: int, h: int):
        self.w, self.h = w, h
        self.big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.big)
        self._texts: list = []

    @staticmethod
    def _c(colour, alpha=255):
        return (*colour[:3], alpha)

    def rounded(self, x1, y1, x2, y2, r, fill, alpha=255):
        self.d.rounded_rectangle([x1 * SS, y1 * SS, x2 * SS, y2 * SS], radius=r * SS, fill=self._c(fill, alpha))

    def circle(self, cx, cy, r, fill, alpha=255):
        self.d.ellipse([(cx - r) * SS, (cy - r) * SS, (cx + r) * SS, (cy + r) * SS], fill=self._c(fill, alpha))

    def ring(self, cx, cy, r, colour, width, alpha=255):
        self.d.ellipse([(cx - r) * SS, (cy - r) * SS, (cx + r) * SS, (cy + r) * SS],
                       outline=self._c(colour, alpha), width=max(1, round(width * SS)))

    def arc(self, cx, cy, r, start, end, colour, width, alpha=255):
        self.d.arc([(cx - r) * SS, (cy - r) * SS, (cx + r) * SS, (cy + r) * SS], start, end,
                   fill=self._c(colour, alpha), width=max(1, round(width * SS)))

    def line(self, points, colour, width, alpha=255):
        pts = [(x * SS, y * SS) for x, y in points]
        self.d.line(pts, fill=self._c(colour, alpha), width=max(1, round(width * SS)), joint="curve")
        r = width * SS / 2  # round caps
        for x, y in (pts[0], pts[-1]):
            self.d.ellipse([x - r, y - r, x + r, y + r], fill=self._c(colour, alpha))

    def text(self, x, y, text, font, fill, anchor="lm"):
        self._texts.append(((x, y), text, font, fill, anchor))

    def image(self) -> Image.Image:
        small = self.big.reduce(SS)
        out = Image.new("RGB", (self.w, self.h), COL["key"])
        out.paste(small, (0, 0), small)
        d = ImageDraw.Draw(out)
        for xy, text, font, fill, anchor in self._texts:
            d.text(xy, text, font=font, fill=fill, anchor=anchor)
        return out


# ---------------------------------------------------------------- overlay

class Overlay:
    def __init__(self, root: tk.Tk, on_cancel: Callable[[], None], on_undo: Callable[[], None],
                 on_retry: Callable[[], None], preview_seconds: float = 4.0):
        self.root = root
        self.on_cancel, self.on_undo, self.on_retry = on_cancel, on_undo, on_retry
        self.preview_seconds = float(preview_seconds or 4)
        self.s = max(1.0, root.winfo_fpixels("1i") / 96.0)

        root.withdraw()
        root.overrideredirect(True)
        root.configure(bg=_hex(COL["key"]))
        root.attributes("-topmost", True)
        root.attributes("-transparentcolor", _hex(COL["key"]))
        root.attributes("-alpha", 0.0)
        self.canvas = tk.Canvas(root, bg=_hex(COL["key"]), highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self._img_item = self.canvas.create_image(0, 0, anchor="nw")
        self._photo = None

        S = self.S
        self.f_main = load_font(S(13))
        self.f_bold = load_font(S(13), bold=True)
        self.f_small = load_font(S(12))
        self.f_timer = load_font(S(12), bold=True)
        self.f_big = load_font(S(15.5), bold=True)

        root.geometry("10x10+-3000+-3000")
        root.update_idletasks()
        self.hwnd = user32.GetParent(root.winfo_id())
        style = user32.GetWindowLongW(self.hwnd, GWL_EXSTYLE)
        style = (style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST) & ~WS_EX_APPWINDOW
        user32.SetWindowLongW(self.hwnd, GWL_EXSTYLE, style)
        root.deiconify()
        root.update()
        user32.ShowWindow(self.hwnd, SW_HIDE)
        root.attributes("-alpha", ALPHA)
        self._alpha = ALPHA
        self._placed = (0, 0, 0, 0)

        self.mode: str | None = None
        self._draw: Callable[[Frame, float], None] | None = None
        self._size = (0, 0)
        self._animated = False
        self._dirty = False
        self._regions: list = []      # (x1, y1, x2, y2, action, id)
        self._hover: str | None = None
        self._mouse_inside = False
        self._hide_after = 0.0
        self._t0 = time.monotonic()
        self._level_target = 0.0
        self._level = 0.0
        self._elapsed = 0.0
        self._data: dict = {}

        self.fps = refresh_rate()
        self.frame_ms = 1000.0 / self.fps
        precise_timers(True)
        self._next_frame = time.perf_counter()
        root.after(1, self._loop)

        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Enter>", self._on_enter)
        self.canvas.bind("<Leave>", self._on_leave)
        self.canvas.bind("<ButtonRelease-1>", self._on_click)

    def set_theme(self, mode: str | None) -> None:
        """Switch the pill between dark and light ('dark', 'light' or 'system')."""
        COL.clear()
        COL.update(theme.OVERLAY[theme.resolve(mode)])
        key = _hex(COL["key"])
        self.root.configure(bg=key)
        self.root.attributes("-transparentcolor", key)
        self.canvas.config(bg=key)
        self._dirty = True

    # ------------------------------------------------------------ helpers

    def S(self, v: float) -> float:
        return v * self.s

    def _set_alpha(self, a: float) -> None:
        a = max(0.0, min(ALPHA, a))
        if abs(a - self._alpha) > 0.004:
            self.root.attributes("-alpha", a)
            self._alpha = a

    def _start(self, mode: str, w: float, h: float, draw, animated: bool, hide_after: float = 0.0) -> None:
        self.mode = mode
        self._draw = draw
        self._size = (int(round(w)), int(round(h)))
        self._animated = animated
        self._regions = []
        self._hover = None
        self._t0 = time.monotonic()
        self._hide_after = time.monotonic() + hide_after if hide_after else 0.0
        self._set_alpha(ALPHA)
        self.canvas.config(cursor="")
        self._render()
        self._place(*self._size)

    def _place(self, w: int, h: int, x: int | None = None, y: int | None = None) -> None:
        if x is None or y is None:
            left, top, right, bottom = work_area_at_cursor()
            x = left + (right - left - w) // 2
            y = bottom - h - int(self.S(40))
        if (x, y, w, h) == self._placed and user32.IsWindowVisible(self.hwnd):
            return  # nothing changed; moving a window every frame makes it flicker
        self._placed = (x, y, w, h)
        self.canvas.config(width=w, height=h)
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        user32.SetWindowPos(self.hwnd, HWND_TOPMOST, x, y, w, h, SWP_NOACTIVATE | SWP_SHOWWINDOW)
        user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)

    def _render(self, scale: float = 1.0) -> Image.Image:
        w, h = self._size
        frame = Frame(w, h)
        self._regions = []
        self._draw(frame, time.monotonic() - self._t0)
        img = frame.image()
        if scale != 1.0:
            img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.LANCZOS)
        if self._photo is not None and (self._photo.width(), self._photo.height()) == img.size:
            self._photo.paste(img)
        else:
            self._photo = ImageTk.PhotoImage(img)
            self.canvas.itemconfig(self._img_item, image=self._photo)
        self._dirty = False
        return img

    def _wrap(self, text: str, font, max_w: float, max_lines: int) -> list[str]:
        words, lines, cur = text.split(), [], ""
        for word in words:
            trial = f"{cur} {word}".strip()
            if font.getlength(trial) <= max_w:
                cur = trial
                continue
            if cur:
                lines.append(cur)
            cur = word
            if len(lines) == max_lines:
                break
        if cur and len(lines) < max_lines:
            lines.append(cur)
        if len(" ".join(lines)) < len(" ".join(words)) and lines:
            last = lines[-1]
            while last and font.getlength(last + "...") > max_w:
                last = last[:-1]
            lines[-1] = last.rstrip() + "..."
        return lines[:max_lines] or [""]

    # ---- shared pieces

    def _panel(self, f: Frame, radius: float | None = None) -> None:
        r = f.h / 2 if radius is None else radius
        f.rounded(0, 0, f.w - 1, f.h - 1, r, COL["border"])
        f.rounded(1, 1, f.w - 2, f.h - 2, max(0, r - 1), COL["bg"])

    def _mic(self, f: Frame, cx: float, cy: float, size: float, colour) -> None:
        S = lambda v: v * size  # noqa: E731  (size is the badge radius / 13)
        f.rounded(cx - S(2.6), cy - S(7.2), cx + S(2.6), cy + S(2.2), S(2.6), colour)
        f.arc(cx, cy - S(1.2), S(5.4), 15, 165, colour, S(1.5))
        f.line([(cx, cy + S(4.3)), (cx, cy + S(6.6))], colour, S(1.5))
        f.line([(cx - S(3), cy + S(6.8)), (cx + S(3), cy + S(6.8))], colour, S(1.5))

    def _close(self, f: Frame, cx: float, cy: float, action, rid: str, label: str = "") -> None:
        S = self.S
        hot = self._hover == rid
        r = S(10)
        if hot:
            f.circle(cx, cy, r, COL["hover"])
            if label:
                f.text(cx - r - S(6), cy, label, self.f_small, COL["muted"], anchor="rm")
        k = S(3.6)
        colour = COL["text"] if hot else COL["muted"]
        f.line([(cx - k, cy - k), (cx + k, cy + k)], colour, S(1.6))
        f.line([(cx - k, cy + k), (cx + k, cy - k)], colour, S(1.6))
        self._regions.append((cx - r, cy - r, cx + r, cy + r, action, rid))

    # ------------------------------------------------------------ states (UI interface)

    def show_listening(self) -> None:
        S = self.S
        self._level = self._level_target = 0.0
        self._elapsed = 0.0
        self._start("listening", S(210), S(42), self._draw_listening, animated=True)

    def _draw_listening(self, f: Frame, t: float) -> None:
        S = self.S
        cy = f.h / 2
        self._panel(f)
        # mic badge with a glow that follows your voice
        bx, br = S(21), S(13.5)
        glow = br + S(2) + self._level * S(5.5)
        f.circle(bx, cy, glow, COL["red"], alpha=int(45 + 60 * self._level))
        f.circle(bx, cy, br, COL["red"])
        self._mic(f, bx, cy, br / 13, WHITE)
        # voice bars
        x, step, bw = S(46), S(5), S(2.8)
        for i in range(BARS):
            centre = math.sin(math.pi * (i + 0.5) / BARS)
            wobble = 0.5 + 0.5 * math.sin(t * 9.0 + i * 1.25) * math.sin(t * 3.3 + i * 0.6)
            amp = self._level * (0.3 + 0.7 * wobble) * (0.4 + 0.6 * centre)
            half = max(bw / 2, amp * S(12))
            f.rounded(x - bw / 2, cy - half, x + bw / 2, cy + half, bw / 2, COL["bar"],
                      alpha=int(120 + 135 * min(1.0, amp * 1.6)))
            x += step
        secs = int(self._elapsed)
        f.text(S(146), cy, f"{secs // 60}:{secs % 60:02d}", self.f_timer, COL["muted"])
        self._close(f, f.w - S(20), cy, self.on_cancel, "cancel")

    def update_listening(self, elapsed: float, level: float) -> None:
        self._elapsed = elapsed
        self._level_target = level

    def show_transcribing(self) -> None:
        S = self.S
        w = S(50) + self.f_main.getlength("Transcribing") + S(18)
        self._start("transcribing", w, S(42), self._draw_transcribing, animated=True)

    def _draw_transcribing(self, f: Frame, t: float) -> None:
        S = self.S
        cy = f.h / 2
        self._panel(f)
        bx, br = S(21), S(13.5)
        f.circle(bx, cy, br, COL["badge"])
        start = (t * 360 * 1.3) % 360
        sweep = 70 + 60 * (0.5 + 0.5 * math.sin(t * 4))
        f.arc(bx, cy, S(7), start, start + sweep, COL["text"], S(2))
        shimmer = 0.5 + 0.5 * math.sin(t * 3.0)
        colour = tuple(int(a + (b - a) * shimmer) for a, b in zip(COL["muted"], COL["text"]))
        f.text(S(44), cy, "Transcribing", self.f_main, colour)

    def show_preview(self, text: str, pasted: bool = False) -> None:
        S = self.S
        lines = self._wrap(text, self.f_main, S(470), 2)
        title, sub = ("Pasted", "Also on your clipboard") if pasted else ("Copied", "Ctrl+V to paste")
        title_w = self.f_bold.getlength(title) + S(8) + self.f_main.getlength(sub)
        content_w = max([title_w] + [self.f_main.getlength(line) for line in lines])
        w = max(S(300), min(S(590), content_w + S(110)))
        h = S(48) + S(20) * len(lines)
        self._data = {"lines": lines, "title": title, "sub": sub}
        self._start("preview", w, h, self._draw_preview, animated=False, hide_after=self.preview_seconds)

    def _draw_preview(self, f: Frame, t: float) -> None:
        S = self.S
        self._panel(f, radius=S(18))
        bx, by, br = S(25), S(23), S(11)
        f.circle(bx, by, br, COL["green"])
        f.line([(bx - S(4.5), by + S(0.3)), (bx - S(1.3), by + S(3.5)), (bx + S(4.8), by - S(3.4))],
               WHITE, S(2))
        title = self._data["title"]
        f.text(S(46), by, title, self.f_bold, COL["text"])
        f.text(S(46) + self.f_bold.getlength(title) + S(8), by, self._data["sub"], self.f_main, COL["muted"])
        y = S(49)
        for line in self._data["lines"]:
            f.text(S(46), y, line, self.f_main, COL["soft"])
            y += S(20)
        self._close(f, f.w - S(22), by, self.on_undo, "undo", label="Undo copy")

    def show_notice(self, text: str) -> None:
        S = self.S
        w = max(S(170), self.f_main.getlength(text) + S(60))
        self._data = {"text": text}
        self._start("notice", w, S(42), self._draw_notice, animated=False, hide_after=2.5)

    def _draw_notice(self, f: Frame, t: float) -> None:
        S = self.S
        cy = f.h / 2
        self._panel(f)
        f.circle(S(21), cy, S(4), COL["muted"])
        f.text(S(36), cy, self._data["text"], self.f_main, COL["text"])

    def show_error(self, text: str, can_retry: bool) -> None:
        S = self.S
        lines = self._wrap(text, self.f_main, S(450), 2)
        content_w = max([self.f_main.getlength(line) for line in lines] + [self.f_bold.getlength("Try again")])
        w = max(S(280), min(S(570), content_w + S(100)))
        h = S(24) + S(20) * (len(lines) + (1 if can_retry else 0)) + S(16)
        self._data = {"lines": lines, "retry": can_retry}
        self._start("error", w, h, self._draw_error, animated=False, hide_after=15)

    def _draw_error(self, f: Frame, t: float) -> None:
        S = self.S
        self._panel(f, radius=S(18))
        bx, by, br = S(25), S(23), S(11)
        f.circle(bx, by, br, COL["red"])
        f.rounded(bx - S(1.1), by - S(6), bx + S(1.1), by + S(1.5), S(1.1), WHITE)
        f.circle(bx, by + S(4.6), S(1.3), WHITE)
        y = by
        for line in self._data["lines"]:
            f.text(S(46), y, line, self.f_main, COL["text"])
            y += S(20)
        if self._data["retry"]:
            hot = self._hover == "retry"
            label = "Try again"
            f.text(S(46), y, label, self.f_bold, COL["text"] if hot else COL["blue"])
            lw = self.f_bold.getlength(label)
            if hot:
                f.line([(S(46), y + S(9)), (S(46) + lw, y + S(9))], COL["text"], S(1))
            self._regions.append((S(40), y - S(11), S(52) + lw, y + S(11), self.on_retry, "retry"))
        self._close(f, f.w - S(22), by, self.hide, "dismiss")

    def show_startup(self, hotkey: str) -> None:
        """Short animation when Floice starts: a card in the middle of the screen that then
        shrinks and flies to the tray, so you know Floice is running and where to find it."""
        S = self.S
        self._data = {"hotkey": pretty_hotkey(hotkey)}
        sub = f"Press {self._data['hotkey']} to dictate"
        w = S(92) + max(self.f_big.getlength("Floice is running"), self.f_main.getlength(sub)) + S(28)
        self._data["sub"] = sub
        self.mode = "startup"
        self._draw = self._draw_startup
        self._size = (int(w), int(S(84)))
        self._animated = True
        self._regions = []
        self._hover = None
        self._t0 = time.monotonic()
        self._hide_after = 0.0
        left, top, right, bottom = work_area_at_cursor()
        self._data["area"] = (left, top, right, bottom)
        self._set_alpha(0.0)
        self._step_startup()

    def _draw_startup(self, f: Frame, t: float) -> None:
        S = self.S
        cy = f.h / 2
        self._panel(f, radius=S(22))
        bx, br = S(44), S(22)
        for k in range(2):  # ripples
            p = ((t * 0.8) + k * 0.5) % 1.0
            f.ring(bx, cy, br + p * S(14), COL["red"], S(2), alpha=int(150 * (1 - p)))
        f.circle(bx, cy, br, COL["red"])
        self._mic(f, bx, cy, br / 13, WHITE)
        f.text(S(80), cy - S(10), "Floice is running", self.f_big, COL["text"])
        f.text(S(80), cy + S(12), self._data["sub"], self.f_main, COL["muted"])

    def _step_startup(self) -> None:
        t = time.monotonic() - self._t0
        left, top, right, bottom = self._data["area"]
        w, h = self._size
        cx0, cy0 = (left + right) / 2, (top + bottom) / 2 - self.S(40)
        fade_in, hold, fly = 0.35, 1.9, 0.65
        if t < fade_in + hold:
            scale = round(0.92 + 0.08 * ease_out(t / fade_in), 3)
            alpha = ALPHA * ease_out(t / fade_in)
            cx, cy = cx0, cy0
        elif t < fade_in + hold + fly:
            p = ease_in((t - fade_in - hold) / fly)
            tx, ty = right - self.S(70), bottom - self.S(12)  # towards the tray, near the clock
            cx, cy = cx0 + (tx - cx0) * p, cy0 + (ty - cy0) * p
            scale = 1.0 - 0.82 * p
            alpha = ALPHA * (1.0 - p * 0.9)
        else:
            self.hide()
            self._set_alpha(ALPHA)
            return
        img = self._render(scale)
        x, y = int(cx - img.width / 2), int(cy - img.height / 2)
        self._place(img.width, img.height, x, y)
        self._set_alpha(alpha)

    def hide(self) -> None:
        self._hide_after = 0.0
        self._animated = False
        self.mode = None
        user32.ShowWindow(self.hwnd, SW_HIDE)

    # ------------------------------------------------------------ animation

    def _loop(self) -> None:
        """Runs at the display refresh rate while something moves, and slowly otherwise."""
        try:
            self.step()
        except Exception:
            log.exception("Overlay frame failed")
        moving = self.mode in ("listening", "transcribing", "startup")
        now = time.perf_counter()
        if moving:
            self._next_frame += self.frame_ms / 1000.0
            if self._next_frame < now:  # fell behind: do not try to catch up
                self._next_frame = now + self.frame_ms / 1000.0
            delay = max(1, int((self._next_frame - now) * 1000))
        else:
            self._next_frame = now
            delay = 40
        self.root.after(delay, self._loop)

    def close(self) -> None:
        precise_timers(False)

    def step(self) -> None:
        if self.mode == "startup":
            self._step_startup()
            return
        if self.mode == "listening":
            target = max(0.0, min(1.0, (self._level_target - 0.28) / 0.5))  # ignore room noise
            rate = 0.45 if target > self._level else 0.18
            self._level += (target - self._level) * rate
        if self.mode and (self._animated or self._dirty):
            self._render()
        if self._hide_after and not self._mouse_inside and time.monotonic() >= self._hide_after:
            self.hide()

    # ------------------------------------------------------------ mouse

    def _on_enter(self, _event) -> None:
        self._mouse_inside = True

    def _on_leave(self, _event) -> None:
        self._mouse_inside = False
        self._set_hover(None)
        if self._hide_after:  # give a moment after the mouse leaves
            self._hide_after = max(self._hide_after, time.monotonic() + 1.5)

    def _region_at(self, x, y):
        for x1, y1, x2, y2, action, rid in self._regions:
            if x1 <= x <= x2 and y1 <= y <= y2:
                return action, rid
        return None

    def _on_motion(self, event) -> None:
        self._mouse_inside = True
        hit = self._region_at(event.x, event.y)
        self._set_hover(hit[1] if hit else None)

    def _set_hover(self, rid: str | None) -> None:
        if rid == self._hover:
            return
        self._hover = rid
        self._dirty = True
        self.canvas.config(cursor="hand2" if rid else "")

    def _on_click(self, event) -> None:
        hit = self._region_at(event.x, event.y)
        if hit:
            try:
                hit[0]()
            except Exception:
                log.exception("Overlay action failed")
