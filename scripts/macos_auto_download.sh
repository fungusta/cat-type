#!/bin/bash
# Download and install the newest Cat Type release on this Mac.
#
# Run by the LaunchAgent that scripts/install_macos_auto_download.sh sets up.
# Each run asks GitHub for the latest release; when it is newer than the copy
# in /Applications, it downloads the DMG for this Mac's chip, checks it
# against SHA256SUMS.txt and the developer signature, and swaps it in. A Cat
# Type that was running is quit first and reopened afterwards.

set -euo pipefail

REPO="fungusta/cat-type"
APP="/Applications/Cat Type.app"
BUNDLE_ID="com.fungusta.cat-type"
TEAM_ID="9B98U2J5Q2"
REQUIREMENT="anchor apple generic and identifier \"$BUNDLE_ID\" and certificate leaf[subject.OU] = \"$TEAM_ID\""
CACHE="$HOME/Library/Caches/Cat Type Auto Download"

log() { printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*"; }

# Return success when version $1 is strictly newer than version $2.
newer() {
  awk -v a="$1" -v b="$2" 'BEGIN {
    split(a, x, "."); split(b, y, ".")
    for (i = 1; i <= 3; i++) { if (x[i] + 0 > y[i] + 0) exit 0; if (x[i] + 0 < y[i] + 0) exit 1 }
    exit 1 }'
}

case "$(uname -m)" in
  arm64) DMG="Cat-Type-macOS-arm64.dmg" ;;
  *) DMG="Cat-Type-macOS-x64.dmg" ;;
esac

mkdir -p "$CACHE"
work="$(mktemp -d "$CACHE/run.XXXXXX")"
mount=""
cleanup() {
  if [[ -n "$mount" ]]; then /usr/bin/hdiutil detach "$mount" -quiet -force || true; fi
  rm -rf "$work"
}
trap cleanup EXIT

/usr/bin/curl -fsSL --max-time 30 -H "Accept: application/vnd.github+json" \
  "https://api.github.com/repos/$REPO/releases/latest" -o "$work/release.json"
tag="$(/usr/bin/plutil -extract tag_name raw -o - "$work/release.json")"
latest="${tag#v}"
if [[ ! "$latest" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  log "Unexpected release tag: $tag"; exit 1
fi

installed="0.0.0"
if [[ -d "$APP" ]]; then
  installed="$(/usr/bin/defaults read "$APP/Contents/Info" CFBundleShortVersionString 2>/dev/null || echo 0.0.0)"
fi
if ! newer "$latest" "$installed"; then
  log "Up to date ($installed)."; exit 0
fi
log "Cat Type $latest is out (installed: $installed). Downloading $DMG."

base="https://github.com/$REPO/releases/download/$tag"
/usr/bin/curl -fsSL --max-time 60 "$base/SHA256SUMS.txt" -o "$work/SHA256SUMS.txt"
/usr/bin/curl -fsSL --max-time 900 "$base/$DMG" -o "$work/$DMG"

expected="$(awk -v name="$DMG" '$2 == name || $2 == "*"name { print tolower($1) }' "$work/SHA256SUMS.txt")"
actual="$(/usr/bin/shasum -a 256 "$work/$DMG" | awk '{ print $1 }')"
if [[ -z "$expected" || "$expected" != "$actual" ]]; then
  log "Checksum mismatch for $DMG; not installing."; exit 1
fi

mount="$work/mount"
mkdir -p "$mount"
/usr/bin/hdiutil attach "$work/$DMG" -nobrowse -readonly -noautoopen -mountpoint "$mount" -quiet
staged="/Applications/.Cat Type.app.auto-download"
rm -rf "$staged"
/usr/bin/ditto "$mount/Cat Type.app" "$staged"
/usr/bin/hdiutil detach "$mount" -quiet -force || true
mount=""

if ! /usr/bin/codesign --verify --deep --strict "$staged" \
  || ! /usr/bin/codesign --verify --strict -R "=$REQUIREMENT" "$staged" \
  || ! /usr/sbin/spctl --assess --type execute "$staged"; then
  rm -rf "$staged"
  log "Signature check failed; not installing."; exit 1
fi

was_running=false
if /usr/bin/pgrep -qf "$APP/Contents/MacOS/"; then
  was_running=true
  /usr/bin/osascript -e "tell application id \"$BUNDLE_ID\" to quit" >/dev/null 2>&1 || true
  for _ in $(seq 1 20); do
    /usr/bin/pgrep -qf "$APP/Contents/MacOS/" || break
    sleep 0.5
  done
  /usr/bin/pkill -f "$APP/Contents/MacOS/" || true
fi

if [[ -d "$APP" ]]; then
  rm -rf "$APP.previous"
  mv "$APP" "$APP.previous"
fi
mv "$staged" "$APP"
rm -rf "$APP.previous"
log "Installed Cat Type $latest."

if $was_running; then
  /usr/bin/open "$APP"
fi
/usr/bin/osascript -e "display notification \"Cat Type $latest is installed.\" with title \"Cat Type updated\"" >/dev/null 2>&1 || true
