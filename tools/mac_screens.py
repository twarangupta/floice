"""Take screenshots of the built Mac app, so its UI can be checked without a Mac.

Used by the build workflow:  python tools/mac_screens.py dist/Floice.app shots
Starts Floice with a made-up key, then captures the screen at each step:
startup message, after startup, the pill after pressing the shortcut, and Settings
(opened by opening Floice again).
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path


def shot(folder: Path, name: str) -> None:
    subprocess.run(["screencapture", "-x", str(folder / f"{name}.png")], check=False)
    print("captured", name, flush=True)


def press(keycode: int, flags: int, down: bool) -> None:
    import Quartz
    event = Quartz.CGEventCreateKeyboardEvent(None, keycode, down)
    Quartz.CGEventSetFlags(event, flags)
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)


def press_modifier(keycode: int, flags: int) -> None:
    """A modifier key on its own (Right Option) arrives as a "flags changed" event."""
    import Quartz
    event = Quartz.CGEventCreateKeyboardEvent(None, keycode, bool(flags))
    Quartz.CGEventSetType(event, Quartz.kCGEventFlagsChanged)
    Quartz.CGEventSetFlags(event, flags)
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)


def main() -> None:
    app, folder = Path(sys.argv[1]), Path(sys.argv[2])
    folder.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, GROQ_API_KEY="gsk_screenshot_not_a_real_key")
    # Overlay window variants, one short run each, to compare how the startup card looks.
    for rounded in ("0", "1"):
        p = subprocess.Popen([str(app / "Contents" / "MacOS" / "Floice")],
                             env=dict(env, FLOICE_OVERLAY_ROUND=rounded))
        time.sleep(2.0)
        shot(folder, f"0-variant-round{rounded}")
        p.terminate()
        p.wait(10)
        time.sleep(0.5)
    proc = subprocess.Popen([str(app / "Contents" / "MacOS" / "Floice")], env=env)
    try:
        for name, wait in (("1-startup", 1.0), ("2-startup-late", 1.4), ("3-after-startup", 2.5)):
            time.sleep(wait)
            shot(folder, name)
        subprocess.run(["open", "-a", "TextEdit"], check=False)  # something to type into
        time.sleep(2.0)
        shot(folder, "4-textedit")
        right_option = 0x80000 | 0x40
        press_modifier(61, right_option)  # Right Option down (the default shortcut)
        time.sleep(1.2)
        shot(folder, "5-holding-shortcut")
        press_modifier(61, 0)
        time.sleep(1.5)
        shot(folder, "6-after-release")
        subprocess.run(["open", str(app)], check=False)  # opening again shows Settings
        time.sleep(2.5)
        shot(folder, "7-settings")
    finally:
        proc.terminate()
        try:
            proc.wait(5)
        except subprocess.TimeoutExpired:
            proc.kill()
    log = Path.home() / "Library" / "Application Support" / "Floice" / "floice.log"
    if log.exists():
        (folder / "floice.log").write_text(log.read_text(encoding="utf-8", errors="replace"))


if __name__ == "__main__":
    main()
