#!/bin/bash
# Builds dist/Floice.app and dist/Floice-<version>-mac.dmg for Macs with Apple chips.
# Run on a Mac after scripts/setup.sh. Free tools only: PyInstaller, plutil, codesign
# (no paid Apple account) and hdiutil.
#
# Signing: with MAC_CERT_P12 (base64 of a .p12) and MAC_CERT_PASSWORD set, the app is
# signed with that self-made certificate. Every build then has the same identity, so
# macOS keeps the Accessibility permission across updates. Without them it is signed
# ad-hoc, which works but makes macOS ask for Accessibility again after each update.
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PYTHON:-.venv/bin/python}"

VERSION=$("$PY" -c "import floice; print(floice.__version__)")
echo "Version $VERSION"

"$PY" -m pip install --quiet --upgrade pyinstaller
"$PY" tools/make_icon.py build/floice.png
rm -rf dist/Floice.app dist/Floice "dist/Floice-$VERSION-mac.dmg"

"$PY" -m PyInstaller --noconfirm --clean --windowed --name Floice \
    --add-data "CHANGELOG.md:." \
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

# Changing Info.plist breaks the signature, so sign again.
IDENTITY="-"
if [ -n "${MAC_CERT_P12:-}" ] && [ -n "${MAC_CERT_PASSWORD:-}" ]; then
    KEYCHAIN="$PWD/build/signing.keychain-db"
    KEYCHAIN_PASS="$(uuidgen)"
    rm -f "$KEYCHAIN"
    security create-keychain -p "$KEYCHAIN_PASS" "$KEYCHAIN"
    security set-keychain-settings -lut 3600 "$KEYCHAIN"
    security unlock-keychain -p "$KEYCHAIN_PASS" "$KEYCHAIN"
    echo "$MAC_CERT_P12" | base64 --decode > build/signing.p12
    security import build/signing.p12 -k "$KEYCHAIN" -P "$MAC_CERT_PASSWORD" -T /usr/bin/codesign
    rm -f build/signing.p12
    security set-key-partition-list -S apple-tool:,apple: -s -k "$KEYCHAIN_PASS" "$KEYCHAIN" >/dev/null
    security list-keychains -d user -s "$KEYCHAIN" $(security list-keychains -d user | tr -d '"')
    # A self-made certificate is not trusted by default; codesign needs it trusted.
    security find-certificate -c "Floice Code Signing" -p "$KEYCHAIN" > build/signing.pem
    if [ -n "${CI:-}" ]; then
        sudo security add-trusted-cert -d -r trustRoot -p codeSign -k /Library/Keychains/System.keychain build/signing.pem
    else
        security add-trusted-cert -r trustRoot -p codeSign -k "$KEYCHAIN" build/signing.pem
    fi
    IDENTITY="Floice Code Signing"
    echo "Signing with the Floice certificate"
else
    echo "No signing certificate given, signing ad-hoc"
fi
codesign --force --deep --sign "$IDENTITY" --identifier app.floice dist/Floice.app
codesign --verify --deep dist/Floice.app
codesign -d -r- dist/Floice.app 2>&1 | grep -i "designated" || true

STAGE=build/dmg
rm -rf "$STAGE"
mkdir -p "$STAGE"
cp -R dist/Floice.app "$STAGE/"
ln -s /Applications "$STAGE/Applications"
hdiutil create -volname "Floice" -srcfolder "$STAGE" -ov -format UDZO "dist/Floice-$VERSION-mac.dmg"

echo
echo "Done: dist/Floice-$VERSION-mac.dmg"
