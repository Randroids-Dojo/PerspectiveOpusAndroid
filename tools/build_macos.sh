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
category=$(/usr/bin/plutil -extract LSApplicationCategoryType raw -o - "$app/Contents/Info.plist")
if [[ "$category" != public.app-category.puzzle-games ]]; then
    echo "Unexpected Mac app category ($category)" >&2
    exit 1
fi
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
/usr/bin/xcrun clang -Wall -Wextra -Werror tools/install_macos.c -o "$stage/install"
# Bash defers a trapped signal until the foreground installer finishes. Keep
# EXIT cleanup away from the staged bundle until then, and preserve cancellation.
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM
"$stage/install" "$app" "$dest"
trap - HUP INT TERM
echo "Verified local build at $dest"
