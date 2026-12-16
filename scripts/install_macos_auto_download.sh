#!/bin/bash
# Make this Mac download and install every new Cat Type release on its own.
#
# Copies macos_auto_download.sh out of the repository (so deleting a checkout
# doesn't break it) and registers a LaunchAgent that runs it at login and
# every hour. Run with --uninstall to remove both.
#
#   scripts/install_macos_auto_download.sh
#   scripts/install_macos_auto_download.sh --uninstall
#
# Logs: ~/Library/Logs/Cat Type Auto Download.log

set -euo pipefail

LABEL="com.fungusta.cat-type.auto-download"
SUPPORT="$HOME/Library/Application Support/Cat Type Auto Download"
SCRIPT="$SUPPORT/macos_auto_download.sh"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
LOG="$HOME/Library/Logs/Cat Type Auto Download.log"
DOMAIN="gui/$(id -u)"

launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true

if [[ "${1:-}" == "--uninstall" ]]; then
  rm -f "$PLIST"
  rm -rf "$SUPPORT"
  echo "Removed automatic Cat Type downloads."
  exit 0
fi

mkdir -p "$SUPPORT" "$HOME/Library/LaunchAgents" "$(dirname "$LOG")"
install -m 755 "$(cd "$(dirname "$0")" && pwd)/macos_auto_download.sh" "$SCRIPT"

cat > "$PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>Label</key>
	<string>$LABEL</string>
	<key>ProgramArguments</key>
	<array>
		<string>/bin/bash</string>
		<string>$SCRIPT</string>
	</array>
	<key>RunAtLoad</key>
	<true/>
	<key>StartInterval</key>
	<integer>3600</integer>
	<key>StandardOutPath</key>
	<string>$LOG</string>
	<key>StandardErrorPath</key>
	<string>$LOG</string>
	<key>ProcessType</key>
	<string>Background</string>
</dict>
</plist>
PLIST
plutil -lint -s "$PLIST"

launchctl bootstrap "$DOMAIN" "$PLIST"
echo "Cat Type will now download and install new releases automatically (checked hourly)."
echo "Log: $LOG"
