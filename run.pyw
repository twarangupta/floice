"""Start Floice without a console window (double-click run.bat, or run with pythonw)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from floice.app import main  # noqa: E402

if __name__ == "__main__":
    main()
