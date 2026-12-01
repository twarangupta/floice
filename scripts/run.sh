#!/bin/bash
# Mac: starts Floice from source with its messages in this Terminal window.
# macOS asks Terminal (not Floice) for the microphone and Accessibility permissions here.
set -euo pipefail
cd "$(dirname "$0")/.."
if [ ! -x .venv/bin/python ]; then
    echo ".venv not found. Run scripts/setup.sh first."
    exit 1
fi
exec .venv/bin/python -m floice
