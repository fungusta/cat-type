#!/usr/bin/env bash

# Sign an already built dist/Cat Type.app and package it as a signed DMG.
#
# Kept apart from the build so the release workflow can run it on a machine
# that holds the signing key but has never run any outside Python package.

set -euo pipefail

project_root="$(cd "$(dirname "$0")/.." && pwd)"
identity="${CAT_TYPE_DEVELOPER_ID_APPLICATION_IDENTITY:-${CAT_TYPE_CODESIGN_IDENTITY:-Developer ID Application: Peter Fung (9B98U2J5Q2)}}"
app_path="$project_root/dist/Cat Type.app"

case "$(uname -m)" in
    arm64) package_arch="arm64" ;;
    x86_64) package_arch="x64" ;;
    *)
        echo "Unsupported macOS architecture: $(uname -m)" >&2
        exit 1
        ;;
esac
dmg_path="${CAT_TYPE_MACOS_DMG_PATH:-$project_root/dist/Cat-Type-macOS-$package_arch.dmg}"

retry() {
    local attempt=1
    local max_attempts=3
    until "$@"; do
        if (( attempt >= max_attempts )); then
            return 1
        fi
        echo "Command failed; retrying signing service request ($attempt/$max_attempts)." >&2
        sleep $((attempt * 3))
        ((attempt += 1))
    done
}

if [[ "$(uname -s)" != "Darwin" ]]; then
    echo "Direct macOS packages must be signed on macOS." >&2
    exit 1
fi
if [[ ! -d "$app_path" ]]; then
    echo "Build the app first: $app_path is missing." >&2
    exit 1
fi
if ! command -v create-dmg >/dev/null 2>&1; then
    echo "create-dmg is required. Install it with: brew install create-dmg" >&2
    exit 1
fi
if ! security find-identity -v -p codesigning | grep -Fq "$identity"; then
    echo "Missing Developer ID Application identity: $identity" >&2
    exit 1
fi

retry codesign --force --deep --strict --timestamp \
    --options runtime \
    --sign "$identity" \
    "$app_path"
codesign --verify --deep --strict --verbose=2 "$app_path"

# Without the SwiftUI library every Mac silently falls back to the Tk windows.
swiftui_library="$app_path/Contents/Frameworks/libCatTypeUI.dylib"
if [[ ! -f "$swiftui_library" ]]; then
    echo "The SwiftUI windows library is missing from $app_path" >&2
    exit 1
fi
codesign --verify --strict "$swiftui_library"

signature_details="$(codesign --display --verbose=4 "$app_path" 2>&1)"
grep -Fq "Authority=Developer ID Application:" <<< "$signature_details"
grep -Fq "TeamIdentifier=9B98U2J5Q2" <<< "$signature_details"
grep -Fq "Identifier=com.fungusta.cat-type" <<< "$signature_details"
grep -Fq "Runtime Version=" <<< "$signature_details"
# The build leaves its libraries signed ad hoc, so check that every one was
# signed again rather than finding out from Apple's notary service.
while IFS= read -r -d '' file; do
    [[ "$(file -b "$file")" == *Mach-O* ]] || continue
    file_signature="$(codesign --display --verbose=4 "$file" 2>&1)"
    if ! grep -Fq "TeamIdentifier=9B98U2J5Q2" <<< "$file_signature"; then
        echo "Not signed by Cat Type's developer: $file" >&2
        exit 1
    fi
done < <(find "$app_path/Contents" -type f -print0)

dmg_source="$(mktemp -d "${TMPDIR:-/tmp}/cat-type-dmg.XXXXXX")"
cleanup() {
    case "$dmg_source" in
        "${TMPDIR:-/tmp}"/cat-type-dmg.*) rm -rf -- "$dmg_source" ;;
        *) echo "Refusing to remove unexpected temporary path: $dmg_source" >&2 ;;
    esac
}
trap cleanup EXIT

ditto "$app_path" "$dmg_source/Cat Type.app"
rm -f -- "$dmg_path"
create-dmg \
    --volname "Cat Type" \
    --window-pos 200 120 \
    --window-size 600 360 \
    --background "$project_root/packaging/dmg-background-v3.png" \
    --volicon "$project_root/assets/cat-type.icns" \
    --icon-size 120 \
    --icon "Cat Type.app" 132 182 \
    --hide-extension "Cat Type.app" \
    --app-drop-link 468 182 \
    --no-internet-enable \
    "$dmg_path" \
    "$dmg_source"

retry codesign --force --timestamp --sign "$identity" "$dmg_path"
codesign --verify --strict --verbose=2 "$dmg_path"
hdiutil verify "$dmg_path"

echo "$dmg_path"
