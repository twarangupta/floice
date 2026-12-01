"""Settings window: a normal window (it takes focus) with a Windows 11 style dark theme."""

from __future__ import annotations

import copy
import ctypes
import logging
import subprocess
import tkinter as tk
import webbrowser
from tkinter import ttk

from . import config, startup, theme
from .hotkey import HotkeyError, parse_hotkey

log = logging.getLogger(__name__)

MODES = [
    ("toggle", "Press to start, press again to stop"),
    ("hold", "Hold while you talk, let go to stop"),
    ("both", "Both: tap to start and stop, or hold to talk"),
]
LANGUAGES = [("en", "English"), ("", "Hinglish or other (auto detect)")]
MODELS = [("whisper-large-v3-turbo", "Fast (recommended)"), ("whisper-large-v3", "Most accurate (a bit slower)")]
DEFAULT_MIC = "Windows default"

MOD_KEYS = {
    "Control_L": "ctrl", "Control_R": "ctrl", "Alt_L": "alt", "Alt_R": "alt",
    "Shift_L": "shift", "Shift_R": "shift", "Win_L": "win", "Win_R": "win",
    "Super_L": "win", "Super_R": "win",
}
KEYSYM_NAMES = {
    "space": "space", "Return": "enter", "Tab": "tab", "BackSpace": "backspace",
    "Insert": "insert", "Delete": "delete", "Home": "home", "End": "end",
    "Prior": "pageup", "Next": "pagedown", "Up": "up", "Down": "down", "Left": "left", "Right": "right",
    "Pause": "pause", "semicolon": ";", "equal": "=", "comma": ",", "minus": "-", "period": ".",
    "slash": "/", "grave": "`", "bracketleft": "[", "backslash": "\\", "bracketright": "]",
    "apostrophe": "'",
}

APPEARANCE = [("dark", "Dark"), ("light", "Light"), ("system", "Match Windows")]


def pretty(hotkey: str) -> str:
    return "  +  ".join(p.capitalize() if len(p) > 1 else p.upper() for p in hotkey.split("+"))


def input_devices() -> list[str]:
    """Names of microphones, without the duplicates other Windows audio APIs add."""
    try:
        import sounddevice as sd
        default = sd.query_devices(kind="input")
        hostapi = default["hostapi"]
        names = []
        for dev in sd.query_devices():
            if dev["max_input_channels"] > 0 and dev["hostapi"] == hostapi and dev["name"] not in names:
                names.append(dev["name"])
        return names
    except Exception:
        log.exception("Could not list microphones")
        return []


class SettingsWindow:
    """`runtime` provides: cfg, apply_settings(new_cfg) -> error or None,
    pause_hotkey(), resume_hotkey()."""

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
        self._held_mods: set[str] = set()

        self.look = theme.resolve(self.cfg.get("theme", "dark"))
        self.pal = theme.WINDOW[self.look]
        self._set_ttk_theme(self.look)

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
        except Exception:
            pass

        self._style_labels()

        outer = ttk.Frame(win, padding=(22, 18, 22, 16))
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="Floice Settings", style="Title.TLabel").pack(anchor="w")
        ttk.Label(outer, text="Changes apply as soon as you click Save.", style="Muted.TLabel").pack(
            anchor="w", pady=(2, 12))

        nb = ttk.Notebook(outer)
        nb.pack(fill="both", expand=True)
        self._build_general(nb)
        self._build_speech(nb)
        self._build_account(nb)

        footer = ttk.Frame(outer)
        footer.pack(fill="x", pady=(14, 0))
        self.status = ttk.Label(footer, text="", style="Status.TLabel", wraplength=300, justify="left")
        self.status.pack(side="left", fill="x", expand=True)
        ttk.Button(footer, text="Save", style="Accent.TButton", width=10, command=self.save).pack(side="right")
        ttk.Button(footer, text="Cancel", width=10, command=self.close).pack(side="right", padx=(0, 8))

        win.bind("<KeyPress>", self._on_key_press)
        win.bind("<KeyRelease>", self._on_key_release)
        win.update_idletasks()
        theme.title_bar(ctypes.windll.user32.GetParent(win.winfo_id()), self.look == "dark")
        w, h = win.winfo_reqwidth(), win.winfo_reqheight()
        x = (win.winfo_screenwidth() - w) // 2
        y = max(20, (win.winfo_screenheight() - h) // 3)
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

    def _style_labels(self) -> None:
        style = ttk.Style(self.root)
        style.configure("Title.TLabel", font=("Segoe UI Semibold", 16))
        style.configure("Section.TLabel", font=("Segoe UI Semibold", 11))
        style.configure("Muted.TLabel", foreground=self.pal["muted"], font=("Segoe UI", 9))
        style.configure("Keycap.TLabel", font=("Segoe UI Semibold", 12), padding=(14, 8),
                        background=self.pal["card"], foreground=self.pal["text"])
        style.configure("Status.TLabel", foreground=self.pal["muted"])

    def _apply_look(self, look: str) -> None:
        """Repaint this window in dark or light."""
        self.look = look
        self.pal = theme.WINDOW[look]
        self._set_ttk_theme(look)
        self._style_labels()
        self.win.configure(bg=self.pal["bg"])
        self.vocab.config(bg=self.pal["card"], fg=self.pal["text"], insertbackground=self.pal["text"],
                          highlightbackground=self.pal["field_border"], highlightcolor=self.pal["focus"])
        theme.title_bar(ctypes.windll.user32.GetParent(self.win.winfo_id()), look == "dark")

    def _preview_appearance(self) -> None:
        self._apply_look(theme.resolve(self.appearance.get()))

    def bring_to_front(self) -> None:
        # Windows does not let background apps steal the foreground, so go on top briefly.
        win = self.win
        win.deiconify()
        win.attributes("-topmost", True)
        win.lift()
        win.focus_force()
        win.after(400, lambda: win.winfo_exists() and win.attributes("-topmost", False))

    # ------------------------------------------------------------ tabs

    def _tab(self, nb: ttk.Notebook, title: str) -> ttk.Frame:
        frame = ttk.Frame(nb, padding=(18, 16, 18, 16))
        nb.add(frame, text=f"  {title}  ")
        return frame

    def _section(self, parent, text: str, first: bool = False) -> None:
        ttk.Label(parent, text=text, style="Section.TLabel").pack(anchor="w", pady=(0 if first else 16, 6))

    def _switch(self, parent, text: str, value: bool) -> tk.BooleanVar:
        var = tk.BooleanVar(value=value)
        ttk.Checkbutton(parent, text=text, variable=var, style="Switch.TCheckbutton").pack(anchor="w", pady=3)
        return var

    def _build_general(self, nb) -> None:
        tab = self._tab(nb, "General")
        self._section(tab, "Shortcut", first=True)
        row = ttk.Frame(tab)
        row.pack(fill="x")
        self.hotkey = self.cfg.get("hotkey", "ctrl+alt+d")
        self.keycap = ttk.Label(row, text=pretty(self.hotkey), style="Keycap.TLabel")
        self.keycap.pack(side="left")
        self.change_btn = ttk.Button(row, text="Change", command=self._start_capture)
        self.change_btn.pack(side="left", padx=(12, 0))
        self.hotkey_hint = ttk.Label(tab, text="Click Change, then press the new keys together.",
                                     style="Muted.TLabel")
        self.hotkey_hint.pack(anchor="w", pady=(6, 0))

        self._section(tab, "How the shortcut works")
        self.mode = tk.StringVar(value=self.cfg.get("trigger_mode", "both"))
        for value, label in MODES:
            ttk.Radiobutton(tab, text=label, value=value, variable=self.mode).pack(anchor="w", pady=3)

        self._section(tab, "Appearance")
        self.appearance = tk.StringVar(value=self.cfg.get("theme", "dark"))
        row = ttk.Frame(tab)
        row.pack(anchor="w")
        for value, label in APPEARANCE:
            ttk.Radiobutton(row, text=label, value=value, variable=self.appearance,
                            command=self._preview_appearance).pack(side="left", padx=(0, 18))

        self._section(tab, "General")
        self.auto_paste = self._switch(tab, "Paste automatically (Floice presses Ctrl+V for you)",
                                       self.cfg.get("auto_paste", True))
        self.sounds = self._switch(tab, "Play sounds when recording starts and stops", self.cfg.get("sounds", True))
        self.autostart = self._switch(tab, "Start Floice when Windows starts", startup.is_enabled())
        row = ttk.Frame(tab)
        row.pack(anchor="w", pady=(8, 0))
        ttk.Label(row, text="Show the copied text for").pack(side="left")
        self.preview = tk.StringVar(value=str(int(float(self.cfg.get("preview_seconds") or 4))))
        ttk.Spinbox(row, from_=2, to=15, width=4, textvariable=self.preview).pack(side="left", padx=8)
        ttk.Label(row, text="seconds").pack(side="left")

    def _build_speech(self, nb) -> None:
        tab = self._tab(nb, "Speech")
        self._section(tab, "Microphone", first=True)
        mics = [DEFAULT_MIC] + input_devices()
        current = self.cfg.get("input_device")
        if isinstance(current, str) and current and current not in mics:
            mics.append(current)
        self.mic = tk.StringVar(value=current if isinstance(current, str) and current else DEFAULT_MIC)
        ttk.Combobox(tab, textvariable=self.mic, values=mics, state="readonly", width=46).pack(anchor="w")

        self._section(tab, "Language")
        lang_labels = [label for _v, label in LANGUAGES]
        lang_now = next((label for v, label in LANGUAGES if v == (self.cfg.get("language") or "")), lang_labels[0])
        self.language = tk.StringVar(value=lang_now)
        ttk.Combobox(tab, textvariable=self.language, values=lang_labels, state="readonly", width=46).pack(anchor="w")

        self._section(tab, "Accuracy")
        model_labels = [label for _v, label in MODELS]
        model_now = next((label for v, label in MODELS if v == self.cfg.get("model")), model_labels[0])
        self.model = tk.StringVar(value=model_now)
        ttk.Combobox(tab, textvariable=self.model, values=model_labels, state="readonly", width=46).pack(anchor="w")

        self._section(tab, "Clean up")
        self.fillers = self._switch(tab, 'Remove filler words like "um" and "uh"', self.cfg.get("remove_fillers", True))
        self.pauses = self._switch(tab, "Shorten long pauses (faster)", self.cfg.get("trim_silence", True))
        self.fixes = self._switch(tab, 'Fix common tech word mistakes ("clod" to "Claude")',
                                  self.cfg.get("builtin_fixes", True))

        self._section(tab, "Your words")
        ttk.Label(tab, text="Names and terms Floice should spell correctly, separated by commas.",
                  style="Muted.TLabel").pack(anchor="w", pady=(0, 6))
        self.vocab = tk.Text(tab, height=4, width=52, wrap="word", bg=self.pal["card"], fg=self.pal["text"],
                             insertbackground=self.pal["text"], relief="flat", font=("Segoe UI", 10),
                             padx=8, pady=6, highlightthickness=1, highlightbackground=self.pal["field_border"],
                             highlightcolor=self.pal["focus"])
        self.vocab.insert("1.0", ", ".join(self.cfg.get("vocabulary") or []))
        self.vocab.pack(anchor="w", fill="x")

    def _build_account(self, nb) -> None:
        tab = self._tab(nb, "Account")
        self._section(tab, "Groq API key", first=True)
        ttk.Label(tab, text="Floice uses your own free Groq key. It is saved only on this PC.",
                  style="Muted.TLabel").pack(anchor="w", pady=(0, 6))
        self.key = tk.StringVar(value=self.cfg.get("api_key", ""))
        self.key_entry = ttk.Entry(tab, textvariable=self.key, show="•", width=50)
        self.key_entry.pack(anchor="w", fill="x")
        row = ttk.Frame(tab)
        row.pack(anchor="w", pady=(6, 0))
        self.show_key = tk.BooleanVar(value=False)
        ttk.Checkbutton(row, text="Show key", variable=self.show_key,
                        command=lambda: self.key_entry.config(show="" if self.show_key.get() else "•")
                        ).pack(side="left")
        ttk.Button(row, text="Get a free key", command=lambda: webbrowser.open("https://console.groq.com/keys")
                   ).pack(side="left", padx=(12, 0))

        self._section(tab, "Files")
        row = ttk.Frame(tab)
        row.pack(anchor="w")
        ttk.Button(row, text="Open history", command=lambda: self._notepad(config.HISTORY_PATH)).pack(side="left")
        ttk.Button(row, text="Open config file (advanced)",
                   command=lambda: self._notepad(config.CONFIG_PATH)).pack(side="left", padx=(8, 0))
        ttk.Label(tab, text="The config file has a few more options, like word replacements.",
                  style="Muted.TLabel").pack(anchor="w", pady=(8, 0))

    @staticmethod
    def _notepad(path) -> None:
        try:
            if not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
            subprocess.Popen(["notepad.exe", str(path)])
        except OSError:
            log.exception("Could not open %s", path)

    # ------------------------------------------------------------ shortcut recording

    def _start_capture(self) -> None:
        self._capturing = True
        self._held_mods = set()
        self.runtime.pause_hotkey()  # otherwise pressing the current shortcut would start dictation
        self.keycap.config(text="Press keys...")
        self.change_btn.config(state="disabled")
        self.hotkey_hint.config(text="Hold Ctrl, Alt, Shift or Win and press a key. Esc cancels.")
        self.win.focus_force()

    def _end_capture(self, new_hotkey: str | None, message: str = "") -> None:
        self._capturing = False
        self._held_mods = set()
        self.runtime.resume_hotkey()
        if new_hotkey:
            self.hotkey = new_hotkey
        self.keycap.config(text=pretty(self.hotkey))
        self.change_btn.config(state="normal")
        self.hotkey_hint.config(text=message or "Click Change, then press the new keys together.")

    def _on_key_press(self, event) -> str | None:
        if not self._capturing:
            return None
        sym = event.keysym
        if sym in MOD_KEYS:
            self._held_mods.add(MOD_KEYS[sym])
            self.keycap.config(text=pretty("+".join(self._ordered(self._held_mods))) + "  +  ...")
            return "break"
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
            self._held_mods.discard(MOD_KEYS[event.keysym])

    @staticmethod
    def _ordered(mods) -> list[str]:
        return [m for m in ("ctrl", "alt", "shift", "win") if m in mods]

    # ------------------------------------------------------------ save

    def save(self) -> None:
        if self._capturing:
            self._end_capture(None)
        new = copy.deepcopy(self.runtime.cfg)
        new["hotkey"] = self.hotkey
        new["trigger_mode"] = self.mode.get()
        new["sounds"] = bool(self.sounds.get())
        new["theme"] = self.appearance.get()
        new["auto_paste"] = bool(self.auto_paste.get())
        try:
            new["preview_seconds"] = max(2, min(15, int(float(self.preview.get()))))
        except ValueError:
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
            self.status.config(text="The API key cannot be empty.")
            return
        if key != (self.runtime.cfg.get("api_key") or ""):
            from .transcriber import validate_key
            self.status.config(text="Checking the key with Groq...")
            self.win.update()
            ok, msg = validate_key(key)
            if not ok:
                self.status.config(text=f"That key did not work: {msg}")
                return
        new["api_key"] = key

        error = self.runtime.apply_settings(new, autostart=bool(self.autostart.get()))
        if error:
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
        if saved:
            self.runtime.on_settings_saved()
