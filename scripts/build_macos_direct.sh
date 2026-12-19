#!/usr/bin/env bash

set -euo pipefail

project_root="$(cd "$(dirname "$0")/.." && pwd)"
identity="${CAT_TYPE_DEVELOPER_ID_APPLICATION_IDENTITY:-${CAT_TYPE_CODESIGN_IDENTITY:-Developer ID Application: Peter Fung (9B98U2J5Q2)}}"
build_number="${CAT_TYPE_BUILD_NUMBER:-1}"
python_command="${CAT_TYPE_PYTHON:-$project_root/.venv/bin/python}"
app_path="$project_root/dist/Cat Type.app"

if [[ "$(uname -s)" != "Darwin" ]]; then
    echo "Direct macOS packages must be built on macOS." >&2
    exit 1
fi
if [[ ! "$build_number" =~ ^[0-9]+(\.[0-9]+){0,2}$ ]]; then
    echo "Set CAT_TYPE_BUILD_NUMBER to one to three numeric segments." >&2
    exit 1
fi
if [[ "$python_command" == */* ]]; then
    if [[ ! -x "$python_command" ]]; then
        echo "Python interpreter is not executable: $python_command" >&2
        exit 1
    fi
elif ! command -v "$python_command" >/dev/null 2>&1; then
    echo "Python interpreter is not on PATH: $python_command" >&2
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

cd "$project_root"
export CAT_TYPE_BUILD_NUMBER="$build_number"
export CAT_TYPE_CODESIGN_IDENTITY="$identity"
export CAT_TYPE_REQUIRE_SIGNING=1

"$python_command" scripts/build_icon.py
"$python_command" -m PyInstaller --noconfirm --clean CatType.spec
"$python_command" -m scripts.check_bundled_icon \
    "$app_path/Contents/MacOS/Cat Type"

"$project_root/scripts/sign_macos_direct.sh"
