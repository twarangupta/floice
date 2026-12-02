"""What's new: short notes per release, read from CHANGELOG.md.

The file is bundled with the app, so the notes work offline. Floice shows the notes for
the current version once after an update, all versions from the menu, and the notes of a
new version (fetched from GitHub) in the update window.
"""

from __future__ import annotations

import logging
import re
import sys
from pathlib import Path

from . import __version__
from .platforms import system

log = logging.getLogger(__name__)

REPO = "twarangupta/floice"
HEADING = re.compile(r"^##\s+v?(\d+(?:\.\d+)*)\s*(?:\((.*?)\))?\s*$")

Entry = tuple[str, str, list[str]]  # (version, date, points)


def changelog_path() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "CHANGELOG.md"
    return Path(__file__).resolve().parents[1] / "CHANGELOG.md"


def parse(text: str) -> list[Entry]:
    """'## 0.3.0 (2 Dec 2026)' headings with '- point' lines under them, newest first."""
    entries: list[Entry] = []
    for line in text.splitlines():
        m = HEADING.match(line.strip())
        if m:
            entries.append((m.group(1), m.group(2) or "", []))
        elif entries and line.strip().startswith("- "):
            entries[-1][2].append(line.strip()[2:].strip())
    return entries


def load() -> list[Entry]:
    try:
        return parse(changelog_path().read_text(encoding="utf-8"))
    except OSError:
        log.warning("CHANGELOG.md not found at %s", changelog_path())
        return []


def _version_tuple(v: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", v)[:3]) or (0,)


def between(entries: list[Entry], after: str, upto: str) -> list[Entry]:
    """Entries newer than `after`, up to and including `upto`."""
    lo, hi = _version_tuple(after), _version_tuple(upto)
    return [e for e in entries if lo < _version_tuple(e[0]) <= hi]


def fetch_remote(version: str, timeout: float = 6) -> list[Entry]:
    """The changelog of a release on GitHub (for the update window). Empty if offline."""
    try:
        import httpx
        url = f"https://raw.githubusercontent.com/{REPO}/v{version}/CHANGELOG.md"
        r = httpx.get(url, timeout=timeout, follow_redirects=True, headers={"User-Agent": "Floice"})
        r.raise_for_status()
        return parse(r.text)
    except Exception as exc:
        log.info("Could not fetch release notes: %r", exc)
        return []


def as_text(entries: list[Entry], with_headings: bool = True) -> str:
    parts = []
    for version, date, points in entries:
        if with_headings:
            parts.append(f"Floice {version}" + (f"  ({date})" if date else ""))
        parts.extend(f"• {p}" for p in points)
        parts.append("")
    return "\n".join(parts).strip()


_open = None


def show(root, entries: list[Entry], title: str) -> None:
    """A small window with the notes. One at a time."""
    import tkinter as tk

    global _open
    if _open is not None:
        try:
            _open.destroy()
        except tk.TclError:
            pass
    if not entries:
        entries = [(__version__, "", ["No notes found for this version."])]
    win = tk.Toplevel(root)
    _open = win
    win.title(title)
    win.resizable(False, False)
    win.attributes("-topmost", True)
    size = round(10 * system.UI_FONT_SCALE)
    font = (system.UI_FONT_FALLBACK, size)
    bold = (system.UI_FONT_FALLBACK, size + 1, "bold")

    # Visible lines, counting long points that wrap (the box is about 60 characters wide).
    lines = sum(2 + sum(1 + len(p) // 58 for p in points) for _v, _d, points in entries)
    text = tk.Text(win, width=64, height=min(22, max(6, lines)), wrap="word", font=font,
                   relief="flat", borderwidth=0, padx=16, pady=12, cursor="arrow")
    text.tag_configure("head", font=bold, spacing1=6, spacing3=4)
    text.tag_configure("point", lmargin1=6, lmargin2=20, spacing1=2)
    for version, date, points in entries:
        text.insert("end", f"Floice {version}" + (f"   {date}" if date else "") + "\n", "head")
        for p in points:
            text.insert("end", f"•  {p}\n", "point")
        text.insert("end", "\n")
    text.configure(state="disabled")
    if lines > 22:
        bar = tk.Scrollbar(win, command=text.yview)
        text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
    text.pack(fill="both", expand=True)

    def close():
        global _open
        _open = None
        win.destroy()
        system.release_front()

    tk.Button(win, text="Close", width=10, command=close, default="active").pack(anchor="e", padx=16, pady=(4, 14))
    win.bind("<Escape>", lambda _e: close())
    win.protocol("WM_DELETE_WINDOW", close)
    win.update_idletasks()
    x = (win.winfo_screenwidth() - win.winfo_width()) // 2
    y = (win.winfo_screenheight() - win.winfo_height()) // 3
    win.geometry(f"+{x}+{y}")
    system.activate_app()
    win.focus_force()
