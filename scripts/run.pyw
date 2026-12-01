"""Start Floice without a console window (double-click scripts/run.bat, or run with pythonw)."""

import os
import sys

# The floice package is one folder up from this file.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from floice.app import main  # noqa: E402

if __name__ == "__main__":
    main()
