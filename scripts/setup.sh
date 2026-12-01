#!/bin/bash
# Mac: creates .venv with Python 3.11 or newer and installs the requirements.
set -euo pipefail
cd "$(dirname "$0")/.."

PY=""
for candidate in "${FLOICE_PYTHON:-}" python3.13 python3.12 python3.11 python3; do
    if [ -n "$candidate" ] && command -v "$candidate" >/dev/null 2>&1 \
        && "$candidate" -c "import sys, tkinter; sys.exit(0 if sys.version_info >= (3, 11) else 1)" 2>/dev/null; then
        PY="$candidate"
        break
    fi
done
if [ -z "$PY" ]; then
    echo "Could not find Python 3.11 or newer with tkinter."
    echo "Install it from https://www.python.org/downloads/ and run scripts/setup.sh again."
    exit 1
fi

echo "Using: $PY ($("$PY" --version))"
[ -x .venv/bin/python ] || "$PY" -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
echo
echo "Setup complete. Start Floice with scripts/run.sh"
