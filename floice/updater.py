"""Updates: check GitHub for a newer release and install it in one click.

- Windows, installed: downloads Floice-Windows-Setup.exe, runs it silently and starts
  Floice again. Settings, key and history are kept.
- Windows, portable: downloads the new portable exe and swaps it in.
- Mac: downloads Floice-Mac.dmg, replaces Floice.app and opens it again.
- Run from source: opens the releases page (update with git pull).
"""

from __future__ import annotations

import logging
import os
import re
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from . import __version__
from .platforms import IS_MAC

log = logging.getLogger(__name__)

REPO = "twarangupta/floice"
LATEST_API = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases/latest"


def parse_version(text: str) -> tuple[int, ...]:
    """'v0.2.0' -> (0, 2, 0). Anything that is not a number is ignored."""
    return tuple(int(n) for n in re.findall(r"\d+", text.split("-")[0])[:3]) or (0,)


def is_newer(latest: str, current: str = __version__) -> bool:
    return parse_version(latest) > parse_version(current)


def install_kind() -> str:
    """'installer', 'portable', 'mac' or 'source'."""
    if not getattr(sys, "frozen", False):
        return "source"
    if IS_MAC:
        return "mac"
    exe = Path(sys.executable)
    return "installer" if any(exe.parent.glob("unins*.exe")) else "portable"


def asset_name(kind: str) -> str | None:
    return {"installer": "Floice-Windows-Setup.exe", "portable": "Floice-Windows-Portable.exe",
            "mac": "Floice-Mac.dmg"}.get(kind)


def check(timeout: float = 10) -> dict | None:
    """The latest release if it is newer than this Floice, else None. Never raises."""
    try:
        import httpx
        r = httpx.get(LATEST_API, timeout=timeout, follow_redirects=True,
                      headers={"Accept": "application/vnd.github+json", "User-Agent": "Floice-updater"})
        r.raise_for_status()
        data = r.json()
        version = str(data.get("tag_name", "")).lstrip("v")
        if not version or not is_newer(version):
            log.info("Up to date (%s, latest %s)", __version__, version or "?")
            return None
        assets = {a["name"]: a["browser_download_url"] for a in data.get("assets", [])}
        log.info("Update available: %s (this is %s)", version, __version__)
        from . import whatsnew
        notes = whatsnew.between(whatsnew.fetch_remote(version), __version__, version)
        return {"version": version, "assets": assets, "page": data.get("html_url") or RELEASES_PAGE,
                "notes": notes}
    except Exception as exc:
        log.info("Update check failed: %r", exc)
        return None


def download(url: str, dest: Path, progress=None) -> None:
    import httpx
    tmp = dest.with_suffix(dest.suffix + ".part")
    with httpx.stream("GET", url, timeout=60, follow_redirects=True,
                      headers={"User-Agent": "Floice-updater"}) as r:
        r.raise_for_status()
        total = int(r.headers.get("content-length") or 0)
        done = 0
        with open(tmp, "wb") as f:
            for chunk in r.iter_bytes(1 << 16):
                f.write(chunk)
                done += len(chunk)
                if progress and total:
                    progress(done / total)
    tmp.replace(dest)


def _detached(args: list[str]) -> None:
    """Start a process that keeps running after Floice quits."""
    if IS_MAC:
        subprocess.Popen(args, start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        flags = 0x00000200 | 0x08000000  # NEW_PROCESS_GROUP, NO_WINDOW (hidden console; tasklist needs one)
        subprocess.Popen(args, creationflags=flags, close_fds=True)


def _wait_lines(pid: int) -> str:
    """Batch lines that wait until the process `pid` (Floice) has quit."""
    sys32 = r"%SystemRoot%\System32"
    return (":wait\r\n"
            rf'{sys32}\tasklist.exe /FI "PID eq {pid}" /NH | {sys32}\find.exe "{pid}" >nul'
            rf" && ({sys32}\PING.EXE -n 2 127.0.0.1 >nul & goto wait)" "\r\n")


def start_install(release: dict, progress=None) -> str:
    """Download the update and start installing it. Returns "quit" when Floice should
    quit now so the update can finish, or "page" when the releases page was opened."""
    kind = install_kind()
    name = asset_name(kind)
    url = release["assets"].get(name) if name else None
    if url is None:
        import webbrowser
        webbrowser.open(release.get("page") or RELEASES_PAGE)
        return "page"

    folder = Path(tempfile.mkdtemp(prefix="floice-update-"))
    file = folder / name
    log.info("Downloading %s", url)
    download(url, file, progress)
    pid = os.getpid()

    if kind == "installer":
        from . import startup
        exe = sys.executable
        tasks = "" if startup.is_enabled() else ' /MERGETASKS="!autostart"'
        # Wait for Floice to quit, install silently (keeps settings), then start it again.
        script = folder / "update.cmd"
        script.write_text(
            "@echo off\r\n"
            + _wait_lines(pid)
            + f"\"{file}\" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART{tasks}\r\n"
            f"start \"\" \"{exe}\"\r\n", encoding="utf-8")
        _detached(["cmd", "/c", str(script)])
        return "quit"

    if kind == "portable":
        exe = Path(sys.executable)
        script = folder / "update.cmd"
        script.write_text(
            "@echo off\r\n"
            + _wait_lines(pid)
            + f"move /y \"{file}\" \"{exe}\" >nul\r\n"
            f"start \"\" \"{exe}\"\r\n", encoding="utf-8")
        _detached(["cmd", "/c", str(script)])
        return "quit"

    # Mac: swap Floice.app once Floice has quit, then open the new one.
    app = Path(sys.executable).resolve().parents[2]  # .../Floice.app
    mount = folder / "mnt"
    script = folder / "update.sh"
    script.write_text(f"""#!/bin/sh
while kill -0 {pid} 2>/dev/null; do sleep 0.5; done
mkdir -p "{mount}"
hdiutil attach -nobrowse -quiet -mountpoint "{mount}" "{file}" || exit 1
rm -rf "{app}.old"
mv "{app}" "{app}.old" && cp -R "{mount}/Floice.app" "{app}" && rm -rf "{app}.old" || mv "{app}.old" "{app}"
hdiutil detach -quiet "{mount}"
xattr -dr com.apple.quarantine "{app}" 2>/dev/null
open "{app}"
""", encoding="utf-8")
    _detached(["/bin/sh", str(script)])
    return "quit"


def check_in_background(on_result) -> None:
    """Run check() on a thread and call on_result(release_or_None) from it."""
    threading.Thread(target=lambda: on_result(check()), name="update-check", daemon=True).start()
