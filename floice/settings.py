"""Settings window, laid out like Windows 11 Settings: a sidebar on the left and simple
rows on the right (name and a short description on the left, the control on the right).
Uses the Sun Valley ttk theme and the system font (Segoe UI Variable, SF Pro on a Mac)."""

from __future__ import annotations

import copy
import logging
import tkinter as tk
import tkinter.font as tkfont
import webbrowser
from tkinter import ttk

from . import config, startup, theme
from .hotkey import HotkeyError, KeyRecorder, parse_hotkey
from .platforms import (DEFAULT_MIC_LABEL, IS_MAC, MATCH_SYSTEM_LABEL, MODIFIER_ORDER, OS_NAME, PASTE_KEYS,
                        STARTUP_LABEL, THIS_COMPUTER, pretty_hotkey, system)

log = logging.getLogger(__name__)

MODES = [
    ("toggle", "Press to start, press again to stop"),
    ("hold", "Hold while you talk"),
    ("both", "Tap to toggle, or hold to talk"),
]
APPEARANCE = [("dark", "Dark"), ("light", "Light"), ("system", MATCH_SYSTEM_LABEL)]
LANGUAGES = [("en", "English"), ("", "Hinglish or other (auto detect)")]
MODELS = [("whisper-large-v3-turbo", "Fast (recommended)"), ("whisper-large-v3", "Most accurate")]
PREVIEW = [1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]
DEFAULT_MIC = DEFAULT_MIC_LABEL

MOD_KEYS = {
    "Control_L": "ctrl", "Control_R": "ctrl", "Alt_L": "alt", "Alt_R": "alt",
    "Shift_L": "shift", "Shift_R": "shift", "Win_L": "win", "Win_R": "win",
    "Super_L": "win", "Super_R": "win",
}
# The same modifier keys, one side each, for a shortcut that is that key alone.
SIDE_SYMS = {"Control_L": "lctrl", "Control_R": "rctrl", "Alt_L": "lalt", "Alt_R": "ralt",
             "Shift_L": "lshift", "Shift_R": "rshift", "Win_L": "lwin", "Win_R": "rwin"}
KEYSYM_NAMES = {
    "Caps_Lock": "capslock", "Scroll_Lock": "scrolllock",
    "space": "space", "Return": "enter", "Tab": "tab", "BackSpace": "backspace",
    "Insert": "insert", "Delete": "delete", "Home": "home", "End": "end",
    "Prior": "pageup", "Next": "pagedown", "Up": "up", "Down": "down", "Left": "left", "Right": "right",
    "Pause": "pause", "semicolon": ";", "equal": "=", "comma": ",", "minus": "-", "period": ".",
    "slash": "/", "grave": "`", "bracketleft": "[", "backslash": "\\", "bracketright": "]",
    "apostrophe": "'",
}
PAGES = [("general", "General"), ("speech", "Speech"), ("account", "Account")]


def pretty(hotkey: str) -> str:
    return pretty_hotkey(hotkey, sep=" + ")


def input_devices(refresh: bool = True) -> list[str]:
    """Names of microphones, without the duplicates other audio APIs add (on Windows).
    With `refresh`, the list is read again first, so earbuds connected after Floice
    started show up. (Not while recording: that would cut the recording.)"""
    from .recorder import input_names, refresh_devices
    if refresh:
        refresh_devices()
    names = input_names()
    if not names:
        log.warning("No microphones found")
    return names


def _family(root, *names: str) -> str:
    available = set(tkfont.families(root))
    return next((n for n in names if n in available), system.UI_FONT_FALLBACK)


class SettingsWindow:
    """`runtime` provides: cfg, apply_settings(new_cfg, autostart) -> error or None,
    pause_hotkey(), resume_hotkey(), on_settings_saved()."""

    _open: "SettingsWindow | None" = None

    @classmethod
    def show(cls, root: tk.Tk, runtime) -> None:
        if cls._open is not None and cls._open.win.winfo_exists():
            cls._open.bring_to_front()
            return
        cls._open = cls(root, runtime)

    def __init__(self, root: tk.Tk, runtime):
        self.root = root
        self.runtime = runtime
        self.cfg = copy.deepcopy(runtime.cfg)
        self._capturing = False
        self._recorder = None  # KeyRecorder while recording a new shortcut on a Mac
        self._checking_key = False  # True while the Groq key check runs
        self._held_mods: set[str] = set()
        self._side: str | None = None  # one modifier pressed alone so far (Right Ctrl)
        self._themed: list[tuple[tk.Label, str]] = []

        self.look = theme.resolve(self.cfg.get("theme", "dark"))
        self.pal = theme.WINDOW[self.look]
        self._set_ttk_theme(self.look)

        # One font family everywhere (Segoe UI Variable on Windows 11, SF Pro on a Mac).
        def font(kind: str, size: float) -> tuple:
            family = _family(root, *system.UI_FONTS[kind])
            spec = (family, round(size * system.UI_FONT_SCALE))
            return spec + ("bold",) if kind in system.UI_BOLD else spec

        self.f_page = font("display", 20)
        self.f_brand = font("display", 13)
        self.f_body = font("text", 10)
        self.f_strong = font("strong", 10)
        self.f_small = font("small", 9)
        self.f_nav = font("text", 10)

        win = self.win = tk.Toplevel(root)
        win.title("Floice Settings")
        win.configure(bg=self.pal["bg"])
        win.resizable(False, False)
        win.protocol("WM_DELETE_WINDOW", self.close)
        self._icon = None
        try:
            from PIL import ImageTk
            from .tray import make_icon
            self._icon = ImageTk.PhotoImage(make_icon(size=64))
            win.iconphoto(False, self._icon)
            self._brand_icon = ImageTk.PhotoImage(make_icon(size=28))
        except Exception:
            self._brand_icon = None
        self._style()

        body = ttk.Frame(win, padding=(0, 0, 0, 0))
        body.pack(fill="both", expand=True)

        # ---- sidebar
        self.nav = tk.Frame(body, bg=self.pal["bg"], width=190)
        self.nav.pack(side="left", fill="y")
        self.nav.pack_propagate(False)
        brand = tk.Frame(self.nav, bg=self.pal["bg"])
        brand.pack(anchor="w", padx=18, pady=(20, 18))
        self._brand_widgets = [brand]
        if self._brand_icon is not None:
            icon = tk.Label(brand, image=self._brand_icon, bg=self.pal["bg"])
            icon.pack(side="left")
            self._brand_widgets.append(icon)
        name = tk.Label(brand, text="Floice", font=self.f_brand, bg=self.pal["bg"], fg=self.pal["text"])
        name.pack(side="left", padx=(10, 0))
        self._brand_widgets.append(name)
        self._nav_items: dict[str, tuple[tk.Frame, tk.Frame, tk.Label]] = {}
        for key, label in PAGES:
            self._nav_item(key, label)

        # ---- content
        right = ttk.Frame(body, padding=(28, 22, 28, 18))
        right.pack(side="left", fill="both", expand=True)
        self.content = ttk.Frame(right)
        self.content.pack(fill="both", expand=True)
        self.pages: dict[str, ttk.Frame] = {}
        self.pages["general"] = self._build_general()
        self.pages["speech"] = self._build_speech()
        self.pages["account"] = self._build_account()

        footer = ttk.Frame(right)
        footer.pack(fill="x", pady=(16, 0))
        self.status = self._label(footer, "", "desc")
        self.status.configure(wraplength=320)
        self.status.pack(side="left", fill="x", expand=True)
        ttk.Button(footer, text="Save", style="Accent.TButton", width=10, command=self.save).pack(side="right")
        ttk.Button(footer, text="Cancel", width=10, command=self.close).pack(side="right", padx=(0, 8))

        # Same size for every page, so the window does not jump when you switch.
        win.update_idletasks()
        w = max(p.winfo_reqwidth() for p in self.pages.values())
        h = max(p.winfo_reqheight() for p in self.pages.values())
        self.content.configure(width=w, height=h)
        self.content.pack_propagate(False)
        self.show_page("general")

        win.bind("<KeyPress>", self._on_key_press)
        win.bind("<KeyRelease>", self._on_key_release)
        win.update_idletasks()
        theme.title_bar(win, self.look == "dark")
        ww, wh = win.winfo_reqwidth(), win.winfo_reqheight()
        x = (win.winfo_screenwidth() - ww) // 2
        y = max(20, (win.winfo_screenheight() - wh) // 3)
        win.geometry(f"+{x}+{y}")
        self.bring_to_front()

    # ------------------------------------------------------------ look

    def _set_ttk_theme(self, look: str) -> None:
        try:
            import sv_ttk
            if ttk.Style(self.root).theme_use() != f"sun-valley-{look}":
                sv_ttk.set_theme(look, self.root)
        except Exception:
            log.exception("Could not load the Sun Valley theme, using the default look")

    def _style(self) -> None:
        style = ttk.Style(self.root)
        style.configure("Page.TLabel", font=self.f_page)
        style.configure("Group.TLabel", font=self.f_strong, foreground=self.pal["muted"])
        style.configure("Row.TLabel", font=self.f_body)
        style.configure("Desc.TLabel", font=self.f_small, foreground=self.pal["muted"])
        style.configure("Muted.TLabel", font=self.f_small, foreground=self.pal["muted"])
        style.configure("Key.TLabel", font=self.f_strong)
        style.configure("Capture.TLabel", font=self.f_strong, foreground=self.pal["accent"])
        style.configure("Link.TLabel", font=self.f_body, foreground=self.pal["accent"])

    def _apply_look(self, look: str) -> None:
        """Repaint this window in dark or light (used for the live preview)."""
        self.look = look
        self.pal = theme.WINDOW[look]
        self._set_ttk_theme(look)
        self._style()
        bg = self.pal["bg"]
        self.win.configure(bg=bg)
        self.nav.configure(bg=bg)
        for w in self._brand_widgets:
            w.configure(bg=bg)
            if isinstance(w, tk.Label) and w.cget("text"):
                w.configure(fg=self.pal["text"])
        for label, kind in self._themed:
            self._color(label, "capture" if (label is self.keycap and self._capturing) else kind)
        self.show_page(self._page)
        self.vocab.config(bg=self.pal["card"], fg=self.pal["text"], insertbackground=self.pal["text"],
                          highlightbackground=self.pal["field_border"], highlightcolor=self.pal["focus"])
        theme.title_bar(self.win, look == "dark")

    def bring_to_front(self) -> None:
        # Windows does not let background apps steal the foreground, so go on top briefly.
        win = self.win
        system.activate_app()
        win.deiconify()
        win.attributes("-topmost", True)
        win.lift()
        win.focus_force()
        win.after(400, lambda: win.winfo_exists() and win.attributes("-topmost", False))

    # ------------------------------------------------------------ sidebar

    def _nav_item(self, key: str, label: str) -> None:
        item = tk.Frame(self.nav, bg=self.pal["bg"], cursor="hand2")
        item.pack(fill="x", padx=8, pady=1)
        bar = tk.Frame(item, width=3, bg=self.pal["bg"])
        bar.pack(side="left", fill="y", pady=8)
        text = tk.Label(item, text=label, font=self.f_nav, anchor="w", bg=self.pal["bg"], fg=self.pal["text"],
                        padx=12, pady=8)
        text.pack(side="left", fill="x", expand=True)
        for w in (item, text, bar):
            w.bind("<Button-1>", lambda _e, k=key: self.show_page(k))
            w.bind("<Enter>", lambda _e, k=key: self._nav_hover(k, True))
            w.bind("<Leave>", lambda _e, k=key: self._nav_hover(k, False))
        self._nav_items[key] = (item, bar, text)

    def _paint_nav(self, key: str, hover: bool = False) -> None:
        item, bar, text = self._nav_items[key]
        selected = key == self._page
        bg = self.pal["nav_sel"] if selected else (self.pal["nav_hover"] if hover else self.pal["bg"])
        item.configure(bg=bg)
        text.configure(bg=bg, fg=self.pal["text"])
        bar.configure(bg=self.pal["accent"] if selected else bg)

    def _nav_hover(self, key: str, on: bool) -> None:
        self._paint_nav(key, hover=on)

    def show_page(self, key: str) -> None:
        self._page = key
        for k, page in self.pages.items():
            if k == key:
                page.pack(fill="both", expand=True)
            else:
                page.pack_forget()
        for k in self._nav_items:
            self._paint_nav(k)

    # ------------------------------------------------------------ building blocks

    def _label(self, parent, text: str, kind: str = "desc", **pack) -> tk.Label:
        """Plain Tk label in the theme colours (Sun Valley ignores custom ttk label colours).
        kind: desc (grey, small), group (grey, bold), link (blue), key (bold), row (normal)."""
        fonts = {"desc": self.f_small, "group": self.f_strong, "link": self.f_body,
                 "key": self.f_strong, "row": self.f_body}
        label = tk.Label(parent, text=text, font=fonts[kind], anchor="w", justify="left",
                         bg=self.pal["bg"], bd=0, padx=0, pady=0)
        self._themed.append((label, kind))
        self._color(label, kind)
        if kind == "link":
            label.configure(cursor="hand2")
        return label

    def _color(self, label: tk.Label, kind: str) -> None:
        fg = {"desc": "muted", "group": "muted", "link": "accent", "key": "text", "row": "text",
              "capture": "accent"}[kind]
        label.configure(bg=self.pal["bg"], fg=self.pal[fg])

    def _page_frame(self, title: str) -> ttk.Frame:
        page = ttk.Frame(self.content)
        ttk.Label(page, text=title, style="Page.TLabel").pack(anchor="w", pady=(0, 10))
        return page

    def _group(self, page, text: str) -> None:
        self._label(page, text, "group").pack(anchor="w", pady=(18, 4))

    def _row(self, page, title: str, desc: str = "") -> ttk.Frame:
        """A setting row. Returns the frame on the right to put the control in."""
        row = ttk.Frame(page)
        row.pack(fill="x", pady=7)
        left = ttk.Frame(row)
        left.pack(side="left", fill="x", expand=True)
        self._label(left, title, "row").pack(anchor="w")
        if desc:
            self._label(left, desc, "desc").pack(anchor="w", pady=(1, 0))
        right = ttk.Frame(row)
        right.pack(side="right", padx=(16, 0))
        return right

    def _toggle(self, page, title: str, desc: str, value: bool) -> tk.BooleanVar:
        var = tk.BooleanVar(value=value)
        ttk.Checkbutton(self._row(page, title, desc), variable=var, style="Switch.TCheckbutton").pack()
        return var

    def _choice(self, page, title: str, desc: str, labels: list[str], current: str, width: int = 26,
                command=None) -> tk.StringVar:
        var = tk.StringVar(value=current)
        box = ttk.Combobox(self._row(page, title, desc), textvariable=var, values=labels, state="readonly",
                           width=width, font=self.f_body)
        box.pack()
        if command:
            box.bind("<<ComboboxSelected>>", lambda _e: command())
        return var

    def _link(self, parent, text: str, command) -> tk.Label:
        link = self._label(parent, text, "link")
        link.bind("<Button-1>", lambda _e: command())
        return link

    # ------------------------------------------------------------ pages

    def _build_general(self) -> ttk.Frame:
        page = self._page_frame("General")

        self._group(page, "Shortcut")
        right = self._row(page, "Dictation shortcut", "Press it in any app to start talking.")
        self.hotkey = self.cfg.get("hotkey", "ctrl+alt+d")
        self.keycap = self._label(right, pretty(self.hotkey), "key")
        self.keycap.pack(side="left", padx=(0, 14))
        self.change_btn = ttk.Button(right, text="Change", command=self._start_capture)
        self.change_btn.pack(side="left")
        self.hotkey_hint = self._label(page, "", "desc")
        self.hotkey_hint.pack(anchor="w")
        mode_now = next((label for v, label in MODES if v == self.cfg.get("trigger_mode", "hold")), MODES[1][1])
        self.mode = self._choice(page, "How it works", "",
                                 [label for _v, label in MODES], mode_now, width=30)

        self._group(page, "Behaviour")
        self.auto_paste = self._toggle(page, "Paste automatically",
                                       f"Floice presses {PASTE_KEYS} for you.",
                                       self.cfg.get("auto_paste", True))
        self.auto_enter = self._toggle(page, "Press Enter after pasting",
                                       "Sends chat messages right away. Off means you check first.",
                                       self.cfg.get("auto_enter", False))
        self.sounds = self._toggle(page, "Sounds", "A soft chime on start and stop.",
                                   self.cfg.get("sounds", True))
        self.autostart = self._toggle(page, STARTUP_LABEL, "Starts by itself when you log in.",
                                      startup.is_enabled())
        seconds = float(self.cfg.get("preview_seconds") or 2.5)
        self.preview = self._choice(page, "Preview time", "How long the text stays on screen.",
                                    [f"{n:g} seconds" for n in PREVIEW], f"{seconds:g} seconds", width=12)

        self._group(page, "Appearance")
        look_now = next((label for v, label in APPEARANCE if v == self.cfg.get("theme", "dark")), "Dark")
        self.appearance = self._choice(page, "Theme", f"Dark, light, or the same as {OS_NAME}.",
                                       [label for _v, label in APPEARANCE], look_now, width=16,
                                       command=self._preview_appearance)
        return page

    def _build_speech(self) -> ttk.Frame:
        page = self._page_frame("Speech")

        self._group(page, "Input")
        mics = [DEFAULT_MIC] + input_devices(refresh=not self.runtime.controller.recorder.active)
        current = self.cfg.get("input_device")
        if isinstance(current, str) and current and current not in mics:
            mics.append(current)
        self.mic = self._choice(page, "Microphone", "", mics,
                                current if isinstance(current, str) and current else DEFAULT_MIC, width=30)
        lang_now = next((label for v, label in LANGUAGES if v == (self.cfg.get("language") or "")), LANGUAGES[0][1])
        self.language = self._choice(page, "Language", "Pick auto detect for Hinglish.",
                                     [label for _v, label in LANGUAGES], lang_now, width=30)
        model_now = next((label for v, label in MODELS if v == self.cfg.get("model")), MODELS[0][1])
        self.model = self._choice(page, "Accuracy", "Most accurate is a little slower.",
                                  [label for _v, label in MODELS], model_now, width=30)

        self._group(page, "Clean up")
        self.fillers = self._toggle(page, "Remove filler words", 'Drops "um", "uh" and similar sounds.',
                                    self.cfg.get("remove_fillers", True))
        self.pauses = self._toggle(page, "Shorten long pauses", "Faster, and no made-up words in silence.",
                                   self.cfg.get("trim_silence", True))
        self.fixes = self._toggle(page, "Fix tech words", 'For example "clod" becomes Claude.',
                                  self.cfg.get("builtin_fixes", True))

        self._group(page, "Your words")
        self._label(page, "Names and terms to spell correctly, separated by commas.").pack(anchor="w", pady=(0, 6))
        self.vocab = tk.Text(page, height=3, width=56, wrap="word", bg=self.pal["card"], fg=self.pal["text"],
                             insertbackground=self.pal["text"], relief="flat", font=self.f_body,
                             padx=10, pady=8, highlightthickness=1, highlightbackground=self.pal["field_border"],
                             highlightcolor=self.pal["focus"])
        self.vocab.insert("1.0", ", ".join(self.cfg.get("vocabulary") or []))
        self.vocab.pack(anchor="w", fill="x")
        return page

    def _build_account(self) -> ttk.Frame:
        page = self._page_frame("Account")

        self._group(page, "Groq API key")
        self._label(page, f"Floice uses your own free Groq key. It is saved only on {THIS_COMPUTER}.").pack(
            anchor="w", pady=(0, 8))
        self.key = tk.StringVar(value=self.cfg.get("api_key", ""))
        self.key_entry = ttk.Entry(page, textvariable=self.key, show="•", font=self.f_body)
        self.key_entry.pack(fill="x")
        row = ttk.Frame(page)
        row.pack(fill="x", pady=(8, 0))
        self.show_key = tk.BooleanVar(value=False)
        ttk.Checkbutton(row, text="Show key", variable=self.show_key,
                        command=lambda: self.key_entry.config(show="" if self.show_key.get() else "•")
                        ).pack(side="left")
        self._link(row, "Get a free key", lambda: webbrowser.open("https://console.groq.com/keys")).pack(side="right")

        self._group(page, "Your files")
        self._link(page, "Open history", lambda: self._notepad(config.HISTORY_PATH)).pack(anchor="w", pady=3)
        self._link(page, "Open config file", lambda: self._notepad(config.CONFIG_PATH)).pack(anchor="w", pady=3)
        self._label(page, "The config file has a few extra options, like word replacements.").pack(
            anchor="w", pady=(2, 0))
        return page

    @staticmethod
    def _notepad(path) -> None:
        system.open_text_file(path)

    def _preview_appearance(self) -> None:
        value = next(v for v, label in APPEARANCE if label == self.appearance.get())
        self._apply_look(theme.resolve(value))

    # ------------------------------------------------------------ shortcut recording

    def _start_capture(self) -> None:
        self._capturing = True
        self._held_mods = set()
        self.runtime.pause_hotkey()  # otherwise pressing the current shortcut would start dictation
        self.keycap.config(text="Press keys...")
        self._color(self.keycap, "capture")
        self.change_btn.config(state="disabled")
        if KeyRecorder is not None:  # macOS: listen to the keyboard directly
            self._recorder = KeyRecorder()
            error = self._recorder.start()
            if error:
                self._recorder = None
                self._end_capture(None, error)
                return
            self.hotkey_hint.config(text="Press a key, a combination, or the middle or side mouse button. Esc cancels.")
            self.win.after(50, self._poll_recorder)
            return
        self._side = None
        self.hotkey_hint.config(text="Press a key, a combination, or the middle or side mouse button. Esc cancels.")
        self.win.focus_force()
        # Windows: a middle or side mouse button can be the shortcut too.
        try:
            from .platforms.win_hotkey import MouseRecorder
            self._mouse_recorder = MouseRecorder()
            self._mouse_recorder.start()
            self.win.after(50, self._poll_mouse)
        except Exception:
            log.debug("Could not record mouse buttons", exc_info=True)
            self._mouse_recorder = None

    def _poll_mouse(self) -> None:
        recorder = getattr(self, "_mouse_recorder", None)
        if recorder is None or not self._capturing:
            return
        if recorder.result is None:
            self.win.after(50, self._poll_mouse)
            return
        self._end_capture(recorder.result, "New shortcut. Click Save to use it.")

    def _poll_recorder(self) -> None:
        recorder = self._recorder
        if recorder is None or not self._capturing:
            return
        if recorder.result is None:
            self.win.after(50, self._poll_recorder)
            return
        kind, combo = recorder.result
        if kind == "cancel":
            self._end_capture(None, "Kept your current shortcut.")
            return
        if kind == "error":
            self._end_capture(None, combo or "")
            return
        try:
            parse_hotkey(combo)
        except HotkeyError as exc:
            self._end_capture(None, str(exc))
            return
        self._end_capture(combo, "New shortcut. Click Save to use it.")

    def _end_capture(self, new_hotkey: str | None, message: str = "") -> None:
        if self._recorder is not None:
            self._recorder.stop()
            self._recorder = None
        mouse = getattr(self, "_mouse_recorder", None)
        if mouse is not None:
            mouse.stop()
            self._mouse_recorder = None
        self._capturing = False
        self._held_mods = set()
        self.runtime.resume_hotkey()
        if new_hotkey:
            self.hotkey = new_hotkey
        self.keycap.config(text=pretty(self.hotkey))
        self._color(self.keycap, "key")
        self.change_btn.config(state="normal")
        self.hotkey_hint.config(text=message)

    def _on_key_press(self, event) -> str | None:
        if not self._capturing:
            return None
        if IS_MAC:
            return "break"  # the KeyRecorder handles keys on a Mac
        sym = event.keysym
        if sym in MOD_KEYS:
            self._side = SIDE_SYMS.get(sym) if not self._held_mods else None
            self._held_mods.add(MOD_KEYS[sym])
            self.keycap.config(text=pretty("+".join(self._ordered(self._held_mods))) + " + ...")
            return "break"
        self._side = None
        if sym == "Escape" and not self._held_mods:
            self._end_capture(None, "Kept your current shortcut.")
            return "break"
        mods = set(self._held_mods)
        if event.state & 0x4:
            mods.add("ctrl")
        if event.state & 0x20000:
            mods.add("alt")
        if event.state & 0x1:
            mods.add("shift")
        key = KEYSYM_NAMES.get(sym)
        if key is None:
            if len(sym) == 1 and sym.isalnum():
                key = sym.lower()
            elif sym.upper().startswith("F") and sym[1:].isdigit():
                key = sym.lower()
        if key is None:
            self.hotkey_hint.config(text=f'"{sym}" cannot be used. Try a letter, number or F-key.')
            return "break"
        candidate = "+".join(self._ordered(mods) + [key])
        try:
            parse_hotkey(candidate)
        except HotkeyError as exc:
            self.hotkey_hint.config(text=str(exc))
            return "break"
        self._end_capture(candidate, "New shortcut. Click Save to use it.")
        return "break"

    def _on_key_release(self, event) -> None:
        if self._capturing and event.keysym in MOD_KEYS:
            if self._side is not None and self._side == SIDE_SYMS.get(event.keysym):
                self._end_capture(self._side, "New shortcut. Click Save to use it.")  # Right Ctrl alone
                return
            self._held_mods.discard(MOD_KEYS[event.keysym])

    @staticmethod
    def _ordered(mods) -> list[str]:
        return [m for m in MODIFIER_ORDER if m in mods]

    # ------------------------------------------------------------ save

    def save(self) -> None:
        if self._capturing:
            self._end_capture(None)
        new = copy.deepcopy(self.runtime.cfg)
        new["hotkey"] = self.hotkey
        new["trigger_mode"] = next(v for v, label in MODES if label == self.mode.get())
        new["sounds"] = bool(self.sounds.get())
        new["theme"] = next(v for v, label in APPEARANCE if label == self.appearance.get())
        new["auto_paste"] = bool(self.auto_paste.get())
        new["auto_enter"] = bool(self.auto_enter.get()) and new["auto_paste"]
        try:
            new["preview_seconds"] = float(self.preview.get().split()[0])
        except (ValueError, IndexError):
            pass
        mic = self.mic.get()
        new["input_device"] = None if mic == DEFAULT_MIC else mic
        language = next(v for v, label in LANGUAGES if label == self.language.get())
        if language != (new.get("language") or ""):
            # Switch the example sentence too, unless the user wrote their own.
            if language == "" and new.get("prompt_style") == config.ENGLISH_STYLE:
                new["prompt_style"] = config.HINGLISH_STYLE
            elif language == "en" and new.get("prompt_style") == config.HINGLISH_STYLE:
                new["prompt_style"] = config.ENGLISH_STYLE
        new["language"] = language
        new["model"] = next(v for v, label in MODELS if label == self.model.get())
        new["remove_fillers"] = bool(self.fillers.get())
        new["trim_silence"] = bool(self.pauses.get())
        new["builtin_fixes"] = bool(self.fixes.get())
        words = [w.strip() for w in self.vocab.get("1.0", "end").replace("\n", ",").split(",")]
        new["vocabulary"] = [w for w in words if w]

        key = self.key.get().strip()
        if not key:
            self.show_page("account")
            self.status.config(text="The API key cannot be empty.")
            return
        new["api_key"] = key
        if key != (self.runtime.cfg.get("api_key") or ""):
            if self._checking_key:
                return
            from .transcriber import check_key_in_background
            self.status.config(text="Checking the key with Groq...")
            self._checking_key = True

            def checked(ok, msg):
                self._checking_key = False
                if not ok:
                    self.show_page("account")
                    self.status.config(text=f"That key did not work: {msg}")
                    return
                self._finish_save(new)

            check_key_in_background(self.win, key, checked)
            return
        self._finish_save(new)

    def _finish_save(self, new: dict) -> None:
        error = self.runtime.apply_settings(new, autostart=bool(self.autostart.get()))
        if error:
            self.show_page("general")
            self.status.config(text=error)
            return
        self.close(saved=True)

    def close(self, saved: bool = False) -> None:
        if self._capturing:
            self._end_capture(None)
        if not saved:  # undo a previewed look
            self._set_ttk_theme(theme.resolve(self.runtime.cfg.get("theme", "dark")))
        SettingsWindow._open = None
        self.win.destroy()
        system.release_front()
        if saved:
            self.runtime.on_settings_saved()
