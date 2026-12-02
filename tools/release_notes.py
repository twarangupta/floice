"""Print the CHANGELOG.md notes for one version (used for the GitHub release text).

Standalone on purpose: the release job runs on Linux, where Floice itself cannot be imported.
Usage: python tools/release_notes.py 0.3.1
"""

import re
import sys
from pathlib import Path

version = sys.argv[1]
text = (Path(__file__).resolve().parents[1] / "CHANGELOG.md").read_text(encoding="utf-8")
points, inside = [], False
for line in text.splitlines():
    heading = re.match(r"^##\s+v?(\d+(?:\.\d+)*)", line.strip())
    if heading:
        inside = heading.group(1) == version
    elif inside and line.strip().startswith("- "):
        points.append(line.strip())
print("\n".join(points) if points else "- See CHANGELOG.md")
