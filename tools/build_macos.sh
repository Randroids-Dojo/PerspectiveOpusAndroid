#!/bin/bash
# Local Mac build only. The preset uses ad hoc signing and no publisher credentials.
set -euo pipefail
cd "$(dirname "$0")/.."
godot="${GODOT:-$HOME/Applications/Godot-4.6/Godot.app/Contents/MacOS/Godot}"
mkdir -p build/mac
stage=$(mktemp -d "$PWD/build/mac/check.XXXXXXXX")
trap 'rm -rf "$stage"' EXIT
app="$stage/PerspectiveOpus.app"

"$godot" --headless --path . --import
"$godot" --headless --path . --script tests/parity.gd
"$godot" --headless --path . --export-release macOS "$app"
/usr/bin/codesign --verify --deep --strict "$app"
name=$(/usr/bin/plutil -extract CFBundleExecutable raw -o - "$app/Contents/Info.plist")
game="$app/Contents/MacOS/$name"
archs=$(/usr/bin/lipo -archs "$game")
for arch in arm64 x86_64; do
    if [[ " $archs " != *" $arch "* ]]; then
        echo "Missing $arch in Mac game ($archs)" >&2
        exit 1
    fi
done
# This mode uses selftest_save.json, separate from player progress.
"$game" --headless --resolution 951x669 -- --selftest=flow --speed=4 | tee "$stage/flow.log"
grep -qx 'SELFTEST PASS' "$stage/flow.log"

dest="$PWD/build/mac/PerspectiveOpus.app"
if [ -e "$dest" ]; then
    mv "$dest" "$stage/previous.app"
fi
if ! mv "$app" "$dest"; then
    trap - EXIT
    echo "Could not move the verified app. Builds preserved in $stage" >&2
    exit 1
fi
echo "Verified local build at $dest"
