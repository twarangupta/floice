#!/bin/bash
# Builds dist/Floice.app and dist/Floice-<version>-mac.dmg for Macs with Apple chips.
# Run on a Mac after scripts/setup.sh. Free tools only: PyInstaller, plutil, codesign
# (ad-hoc, no Apple account) and hdiutil.
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PYTHON:-.venv/bin/python}"

VERSION=$("$PY" -c "import floice; print(floice.__version__)")
echo "Version $VERSION"

"$PY" -m pip install --quiet --upgrade pyinstaller
"$PY" tools/make_icon.py build/floice.png
rm -rf dist/Floice.app dist/Floice "dist/Floice-$VERSION-mac.dmg"

"$PY" -m PyInstaller --noconfirm --clean --windowed --name Floice \
    --icon build/floice.png \
    --osx-bundle-identifier app.floice \
    --hidden-import pystray._darwin \
    --collect-data sv_ttk \
    --paths . \
    scripts/run.pyw

# Info.plist: microphone prompt text, no Dock icon (Floice lives in the menu bar), version.
PLIST=dist/Floice.app/Contents/Info.plist
plutil -replace NSMicrophoneUsageDescription -string \
    "Floice listens while you hold the shortcut and turns your speech into text." "$PLIST"
plutil -replace LSUIElement -bool true "$PLIST"
plutil -replace CFBundleShortVersionString -string "$VERSION" "$PLIST"
plutil -replace CFBundleVersion -string "$VERSION" "$PLIST"
plutil -replace LSMinimumSystemVersion -string "11.0" "$PLIST"

# Changing Info.plist breaks the signature, so sign again (ad-hoc, free).
codesign --force --deep --sign - dist/Floice.app

STAGE=build/dmg
rm -rf "$STAGE"
mkdir -p "$STAGE"
cp -R dist/Floice.app "$STAGE/"
ln -s /Applications "$STAGE/Applications"
hdiutil create -volname "Floice" -srcfolder "$STAGE" -ov -format UDZO "dist/Floice-$VERSION-mac.dmg"

echo
echo "Done: dist/Floice-$VERSION-mac.dmg"
