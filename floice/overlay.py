"""Floating overlay: a small dark pill at the bottom of the screen.

It never takes keyboard focus, so the app you are typing in stays active. The
window gets WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST and is shown and
hidden with ShowWindow(SW_SHOWNOACTIVATE / SW_HIDE) instead of Tk's own calls.

All methods must be called on the Tk (main) thread.
"""

from __future__ import annotations

import ctypes
import logging
import math
import time
import tkinter as tk
import tkinter.font as tkfont
from ctypes import wintypes
from typing import Callable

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


C = {
    "key": "#010203",      # transparent colour around the rounded shape
    "bg": "#16161a",
    "border": "#2b2b31",
    "text": "#f4f4f5",
    "muted": "#9d9da6",
    "red": "#f43f5e",
    "green": "#34d399",
    "amber": "#fbbf24",
    "bar": "#e9e9ee",
    "hover": "#303038",
}


def mix(a: str, b: str, t: float) -> str:
    """Blend two #rrggbb colours (t=0 gives a, t=1 gives b)."""
    t = max(0.0, min(1.0, t))
    ca = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    cb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(ca, cb))


BARS = 15


class Overlay:
    def __init__(self, root: tk.Tk, on_cancel: Callable[[], None], on_undo: Callable[[], None],
                 on_retry: Callable[[], None], preview_seconds: float = 4.0):
        self.root = root
        self.on_cancel, self.on_undo, self.on_retry = on_cancel, on_undo, on_retry
        self.preview_seconds = float(preview_seconds or 4)
        self.s = max(1.0, root.winfo_fpixels("1i") / 96.0)

        root.withdraw()
        root.overrideredirect(True)
        root.configure(bg=C["key"])
        root.attributes("-topmost", True)
        root.attributes("-transparentcolor", C["key"])
        root.attributes("-alpha", 0.0)
        self.canvas = tk.Canvas(root, bg=C["key"], highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)

        self.font = tkfont.Font(family="Segoe UI", size=10)
        self.font_bold = tkfont.Font(family="Segoe UI Semibold", size=10)
        self.font_mono = tkfont.Font(family="Segoe UI", size=10)

        root.geometry("10x10+-3000+-3000")
        root.update_idletasks()
        self.hwnd = user32.GetParent(root.winfo_id())
        style = user32.GetWindowLongW(self.hwnd, GWL_EXSTYLE)
        style = (style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST) & ~WS_EX_APPWINDOW
        user32.SetWindowLongW(self.hwnd, GWL_EXSTYLE, style)
        root.deiconify()
        root.update()
        user32.ShowWindow(self.hwnd, SW_HIDE)
        root.attributes("-alpha", 0.97)

        self.mode: str | None = None
        self._regions: list[tuple[tuple[float, float, float, float], Callable[[], None], list]] = []
        self._hovered = None
        self._mouse_inside = False
        self._hide_job = None
        self._hide_after = 0.0
        self._t0 = time.monotonic()
        self._level_target = 0.0
        self._level = 0.0
        self._elapsed = 0.0
        self._items: dict = {}

        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Enter>", self._on_enter)
        self.canvas.bind("<Leave>", self._on_leave)
        self.canvas.bind("<ButtonRelease-1>", self._on_click)

    # ------------------------------------------------------------ helpers

    def S(self, v: float) -> int:
        return int(round(v * self.s))

    def _begin(self, w: int, h: int, radius: int | None = None) -> None:
        self._cancel_hide()
        self.canvas.delete("all")
        self._regions = []
        self._hovered = None
        self._items = {}
        self.canvas.config(width=w, height=h, cursor="")
        r = h // 2 if radius is None else radius
        self._round_rect(1, 1, w - 2, h - 2, r, fill=C["bg"], outline=C["border"])
        self._place(w, h)

    def _round_rect(self, x1, y1, x2, y2, r, **kw):
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
               x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        return self.canvas.create_polygon(pts, smooth=True, splinesteps=24, **kw)

    def _place(self, w: int, h: int) -> None:
        left, top, right, bottom = work_area_at_cursor()
        x = left + (right - left - w) // 2
        y = bottom - h - self.S(36)
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        user32.SetWindowPos(self.hwnd, HWND_TOPMOST, x, y, w, h, SWP_NOACTIVATE | SWP_SHOWWINDOW)
        user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)

    def _mic(self, cx: int, cy: int, colour: str) -> list[tuple[str, int]]:
        """A small microphone icon centred on (cx, cy). Returns (option, item) pairs for recolouring."""
        S, c = self.S, self.canvas
        body = self._round_rect(cx - S(4), cy - S(10), cx + S(4), cy + S(3), S(4), fill=colour, outline="")
        holder = c.create_arc(cx - S(7.5), cy - S(6), cx + S(7.5), cy + S(6.5), start=200, extent=140,
                              style="arc", outline=colour, width=S(1.8))
        stand = c.create_line(cx, cy + S(6.5), cx, cy + S(10), fill=colour, width=S(1.8))
        base = c.create_line(cx - S(4), cy + S(10.5), cx + S(4), cy + S(10.5), fill=colour, width=S(1.8),
                             capstyle="round")
        return [("fill", body), ("outline", holder), ("fill", stand), ("fill", base)]

    def _close_button(self, cx: int, cy: int, action: Callable[[], None]) -> None:
        r = self.S(10)
        circle = self.canvas.create_oval(cx - r, cy - r, cx + r, cy + r, fill=C["bg"], outline="")
        k = self.S(3.5)
        l1 = self.canvas.create_line(cx - k, cy - k, cx + k, cy + k, fill=C["muted"], width=self.S(1.6))
        l2 = self.canvas.create_line(cx - k, cy + k, cx + k, cy - k, fill=C["muted"], width=self.S(1.6))
        self._regions.append(((cx - r, cy - r, cx + r, cy + r), action, [("fill", circle, C["bg"], C["hover"]),
                                                                       ("fill", l1, C["muted"], C["text"]),
                                                                       ("fill", l2, C["muted"], C["text"])]))

    def _wrap(self, text: str, font: tkfont.Font, max_w: int, max_lines: int) -> list[str]:
        words, lines, cur = text.split(), [], ""
        for word in words:
            trial = f"{cur} {word}".strip()
            if font.measure(trial) <= max_w:
                cur = trial
                continue
            if cur:
                lines.append(cur)
            cur = word
            if len(lines) == max_lines:
                break
        if cur and len(lines) < max_lines:
            lines.append(cur)
        shown = " ".join(lines)
        if len(shown) < len(" ".join(words)) and lines:
            last = lines[-1]
            while last and font.measure(last + "...") > max_w:
                last = last[:-1]
            lines[-1] = last.rstrip() + "..."
        return lines[:max_lines] or [""]

    # ------------------------------------------------------------ states (UI interface)

    def show_listening(self) -> None:
        S = self.S
        w, h = S(232), S(44)
        self._begin(w, h)
        self.mode = "listening"
        self._t0 = time.monotonic()
        self._level = self._level_target = 0.0
        self._elapsed = 0.0
        cy = h // 2
        self._items["mic"] = self._mic(S(24), cy, C["red"])
        bars, x = [], S(42)
        for _ in range(BARS):
            bars.append(self.canvas.create_line(x, cy, x, cy, fill=C["bar"], width=S(3), capstyle="round"))
            x += S(7)
        self._items["bars"] = bars
        self._items["timer"] = self.canvas.create_text(S(176), cy, text="0:00", fill=C["muted"],
                                                       font=self.font_mono, anchor="center")
        self._close_button(w - S(24), cy, self.on_cancel)

    def update_listening(self, elapsed: float, level: float) -> None:
        self._elapsed = elapsed
        self._level_target = level

    def show_transcribing(self) -> None:
        S = self.S
        w, h = S(176), S(44)
        self._begin(w, h)
        self.mode = "transcribing"
        self._t0 = time.monotonic()
        cy = h // 2
        self._items["dots"] = [self.canvas.create_oval(0, 0, 0, 0, fill=C["bar"], outline="") for _ in range(3)]
        self.canvas.create_text(S(58), cy, text="Transcribing", fill=C["text"], font=self.font, anchor="w")

    def show_preview(self, text: str) -> None:
        S = self.S
        title = "Copied. Ctrl+V to paste"
        lines = self._wrap(text, self.font, S(460), 2)
        content_w = max(self.font_bold.measure(title), *(self.font.measure(l) for l in lines))
        w = max(S(280), min(S(580), content_w + S(92)))
        h = S(40) + S(20) * len(lines) + S(4)
        self._begin(w, h, radius=S(16))
        self.mode = "preview"
        # green check
        cx, cy = S(26), S(24)
        self.canvas.create_oval(cx - S(9), cy - S(9), cx + S(9), cy + S(9), fill=C["green"], outline="")
        self.canvas.create_line(cx - S(4), cy, cx - S(1), cy + S(3.5), cx + S(4.5), cy - S(3.5),
                                fill=C["bg"], width=S(2), capstyle="round", joinstyle="round")
        self.canvas.create_text(S(46), cy, text=title, fill=C["green"], font=self.font_bold, anchor="w")
        y = S(46)
        for line in lines:
            self.canvas.create_text(S(46), y, text=line, fill=C["text"], font=self.font, anchor="w")
            y += S(20)
        self._close_button(w - S(24), cy, self.on_undo)
        self._schedule_hide(self.preview_seconds)

    def show_notice(self, text: str) -> None:
        S = self.S
        w = max(S(160), self.font.measure(text) + S(56))
        h = S(40)
        self._begin(w, h)
        self.mode = "notice"
        cy = h // 2
        self.canvas.create_oval(S(18), cy - S(4), S(26), cy + S(4), fill=C["muted"], outline="")
        self.canvas.create_text(S(36), cy, text=text, fill=C["text"], font=self.font, anchor="w")
        self._schedule_hide(2.5)

    def show_error(self, text: str, can_retry: bool) -> None:
        S = self.S
        lines = self._wrap(text, self.font, S(440), 2)
        hint = "Click here to try again" if can_retry else ""
        content_w = max([self.font.measure(l) for l in lines] + [self.font_bold.measure(hint)])
        w = max(S(260), min(S(560), content_w + S(92)))
        h = S(24) + S(20) * (len(lines) + (1 if hint else 0)) + S(4)
        self._begin(w, h, radius=S(16))
        self.mode = "error"
        cx, cy = S(26), S(24)
        self.canvas.create_oval(cx - S(9), cy - S(9), cx + S(9), cy + S(9), fill=C["red"], outline="")
        self.canvas.create_text(cx, cy, text="!", fill=C["bg"], font=self.font_bold)
        y = cy
        for line in lines:
            self.canvas.create_text(S(46), y, text=line, fill=C["text"], font=self.font, anchor="w")
            y += S(20)
        if hint:
            item = self.canvas.create_text(S(46), y, text=hint, fill=C["amber"], font=self.font_bold, anchor="w")
            x1, y1, x2, y2 = self.canvas.bbox(item)
            self._regions.append(((x1 - 4, y1 - 3, x2 + 4, y2 + 3), self.on_retry,
                                  [("fill", item, C["amber"], C["text"])]))
        self._close_button(w - S(24), cy, self.hide)
        self._schedule_hide(15)

    def hide(self) -> None:
        self._cancel_hide()
        self.mode = None
        user32.ShowWindow(self.hwnd, SW_HIDE)

    # ------------------------------------------------------------ animation (called every ~30 ms)

    def step(self) -> None:
        if self.mode == "listening":
            self._step_listening()
        elif self.mode == "transcribing":
            self._step_transcribing()
        if self._hide_after and not self._mouse_inside and time.monotonic() >= self._hide_after:
            self.hide()

    def _step_listening(self) -> None:
        S = self.S
        t = time.monotonic() - self._t0
        # Ignore room noise; speech fills the bars.
        target = max(0.0, min(1.0, (self._level_target - 0.28) / 0.5))
        rate = 0.45 if target > self._level else 0.18
        self._level += (target - self._level) * rate
        h = int(self.canvas.cget("height"))
        cy = h // 2
        x = S(42)
        for i, bar in enumerate(self._items["bars"]):
            centre = math.sin(math.pi * (i + 0.5) / BARS)              # taller in the middle
            wobble = 0.5 + 0.5 * math.sin(t * 9.0 + i * 1.3) * math.sin(t * 3.1 + i * 0.7)
            amp = self._level * (0.35 + 0.65 * wobble) * (0.45 + 0.55 * centre)
            half = max(S(1.5), amp * S(14))
            self.canvas.coords(bar, x, cy - half, x, cy + half)
            x += S(7)
        pulse = 0.5 + 0.5 * math.sin(t * 4.0)
        colour = mix(C["red"], "#9f1239", pulse * 0.55)
        for kind, item in self._items["mic"]:
            self.canvas.itemconfig(item, **{kind: colour})
        secs = int(self._elapsed)
        self.canvas.itemconfig(self._items["timer"], text=f"{secs // 60}:{secs % 60:02d}")

    def _step_transcribing(self) -> None:
        S = self.S
        t = time.monotonic() - self._t0
        cy = int(self.canvas.cget("height")) // 2
        for i, dot in enumerate(self._items["dots"]):
            y = cy - S(4) * max(0.0, math.sin(t * 6.0 - i * 0.8))
            x = S(22) + i * S(9)
            r = S(3)
            self.canvas.coords(dot, x - r, y - r, x + r, y + r)
            self.canvas.itemconfig(dot, fill=mix(C["muted"], C["bar"], max(0.0, math.sin(t * 6.0 - i * 0.8))))

    # ------------------------------------------------------------ timers and mouse

    def _schedule_hide(self, seconds: float) -> None:
        self._hide_after = time.monotonic() + seconds

    def _cancel_hide(self) -> None:
        self._hide_after = 0.0

    def _on_enter(self, _event) -> None:
        self._mouse_inside = True

    def _on_leave(self, _event) -> None:
        self._mouse_inside = False
        self._set_hover(None)
        if self._hide_after:  # give a moment after the mouse leaves
            self._hide_after = max(self._hide_after, time.monotonic() + 1.5)

    def _region_at(self, x, y):
        for region in self._regions:
            x1, y1, x2, y2 = region[0]
            if x1 <= x <= x2 and y1 <= y <= y2:
                return region
        return None

    def _on_motion(self, event) -> None:
        self._mouse_inside = True
        self._set_hover(self._region_at(event.x, event.y))

    def _set_hover(self, region) -> None:
        if region is self._hovered:
            return
        if self._hovered:
            for opt, item, normal, _hot in self._hovered[2]:
                self.canvas.itemconfig(item, **{opt: normal})
        if region:
            for opt, item, _normal, hot in region[2]:
                self.canvas.itemconfig(item, **{opt: hot})
        self._hovered = region
        self.canvas.config(cursor="hand2" if region else "")

    def _on_click(self, event) -> None:
        region = self._region_at(event.x, event.y)
        if region:
            try:
                region[1]()
            except Exception:
                log.exception("Overlay action failed")
