"""Write the app icon used by the build scripts: build/floice.ico (Windows) or build/floice.png (Mac)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from floice.tray import make_icon  # noqa: E402

out = Path(sys.argv[1] if len(sys.argv) > 1 else "build/floice.ico")
out.parent.mkdir(parents=True, exist_ok=True)
if out.suffix.lower() == ".png":  # macOS: PyInstaller turns the PNG into an .icns
    make_icon(size=512).save(out)
else:
    make_icon(size=256).save(out, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print(f"Wrote {out}")
