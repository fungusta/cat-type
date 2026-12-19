"""Capture Cat Type's live Windows surfaces: the cat overlay, the tray menu,
notifications and the "already running" message.

Usage: .venv\\Scripts\\python.exe scripts\\flowmap\\runtime_scenes.py OUTPUT_DIR SANDBOX_DIR

Runs the real CatTypeApp against a sandbox profile (LOCALAPPDATA points at
SANDBOX_DIR), so the person's own settings, stats and unlocks are untouched.
The launch-at-sign-in Run key and the web browser are stubbed out: nothing
outside the sandbox changes. Key presses are injected into the app's own
event queue; nothing is typed into other apps.
"""

from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
import threading
import time
from ctypes import wintypes
from datetime import date
from pathlib import Path

OUT = Path(sys.argv[1]).resolve()
SANDBOX = Path(sys.argv[2]).resolve()
ROOT = Path(__file__).resolve().parents[2]

# --- sandbox profile, before anything reads LOCALAPPDATA --------------------
PROFILE = SANDBOX / "Cat Type"
PROFILE.mkdir(parents=True, exist_ok=True)
for name in ("settings.json", "usage.json", "achievements.json", "update-state.json"):
    (PROFILE / name).unlink(missing_ok=True)
UNLOCKED = ["round-glasses", "bell-collar", "bow-tie", "beanie", "party-hat", "sunglasses"]
(PROFILE / "settings.json").write_text(json.dumps({
    "version": 1, "enabled": True, "cat_style": "ginger", "hat": "beanie",
    "glasses": "round-glasses", "neck": "bell-collar", "animations": True,
    "launch_at_startup": False, "hold_seconds": 3.0,
}), encoding="utf-8")
today = date.today().isoformat()
# 240 keystrokes: 10 more unlock Ribbon clip (250) live.
(PROFILE / "usage.json").write_text(json.dumps({
    "version": 1, "total_keystrokes": 240, "daily": {today: 240}, "hourly": {f"{today}T10": 240},
}), encoding="utf-8")
(PROFILE / "achievements.json").write_text(json.dumps({"version": 1, "unlocked": UNLOCKED}), encoding="utf-8")
os.environ["LOCALAPPDATA"] = str(SANDBOX)

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from PIL import Image  # noqa: E402

from capture import capture_region, capture_window, close_native_menu, native_menu_rect, tk_hwnd  # noqa: E402

import cat_type  # noqa: E402
from auto_update import UpdateUiState  # noqa: E402
from cat_settings import SettingsStore  # noqa: E402

# Nothing outside the sandbox: no Run key, no browser.
cat_type.set_launch_at_startup = lambda _enabled: None
cat_type.webbrowser.open = lambda *_a, **_k: True

user32 = ctypes.windll.user32
log = lambda *a: print(*a, flush=True)  # noqa: E731


def work_area() -> tuple[int, int, int, int]:
    rect = wintypes.RECT()
    user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0)  # SPI_GETWORKAREA
    return rect.left, rect.top, rect.right, rect.bottom


def keyed_overlay(path: Path, key=(0x00, 0xFF, 0x01)) -> None:
    """Turn the overlay's transparent-colour key into real transparency."""
    image = Image.open(path).convert("RGBA")
    pixels = image.load()
    for y in range(image.height):
        for x in range(image.width):
            r, g, b, _ = pixels[x, y]
            if abs(r - key[0]) < 24 and abs(g - key[1]) < 24 and abs(b - key[2]) < 24:
                pixels[x, y] = (0, 0, 0, 0)
    box = image.getbbox()
    if box:
        image = image.crop(box)
    image.save(path)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    cat_type.set_per_monitor_dpi_awareness()
    # Hold the single-instance lock if it is free, so the second launch in
    # step 8 sees "already running". If the person's own Cat Type holds it,
    # that works just as well; this app runs alongside it.
    cat_type.acquire_single_instance()
    store = SettingsStore()
    app = cat_type.CatTypeApp(debug=False, settings=store.load(), settings_store=store)
    root = app.root
    steps: list[tuple[int, object]] = []
    at = 0

    def then(delay_ms, fn):
        nonlocal at
        at += delay_ms
        steps.append((at, fn))

    def key(paw="alternate"):
        app.events.put(cat_type.AppEvent("key", time.monotonic(), paw))

    def shoot_overlay(name):
        def run():
            if not app._overlay_visible:
                log("overlay not visible for", name)
                return
            path = capture_window(tk_hwnd(root), OUT / f"{name}.png")
            keyed_overlay(path)
            log("wrote", name)
        return run

    # Tray menu: post the right-click pystray listens for, grab the menu.
    def tray_menu(name):
        def run():
            icon = app._tray_icon
            icon.update_menu()

            def grab():
                for _ in range(30):
                    time.sleep(0.1)
                    rect = native_menu_rect()
                    if rect:
                        time.sleep(0.4)
                        capture_region(rect, OUT / f"{name}.png")
                        log("wrote", name)
                        break
                else:
                    log("no tray menu for", name)
                close_native_menu()

            threading.Thread(target=grab, daemon=True).start()
            from pystray._util import win32 as pw
            user32.PostMessageW(icon._hwnd, pw.WM_NOTIFY, 0, pw.WM_RBUTTONUP)
        return run

    def toast(name):
        def run():
            left, top, right, bottom = work_area()
            capture_region((right - 420, bottom - 250, right, bottom), OUT / f"{name}.png")
            log("wrote", name)
        return run

    def notice(title, message):
        return lambda: app._post_update_notice(title, message, "flowmap")

    def set_update(state):
        def run():
            app._set_update_ui(state)
        return run

    # 1. The overlay, pose by pose. Each pose holds for 0.16 s after a key.
    then(2500, lambda: key("left"))
    then(60, shoot_overlay("overlay-tap-left"))
    then(600, lambda: key("right"))
    then(60, shoot_overlay("overlay-tap-right"))
    then(600, lambda: key("both"))
    then(60, shoot_overlay("overlay-both-paws"))
    then(600, lambda: key("stomp"))
    then(60, shoot_overlay("overlay-enter-stomp"))
    for _ in range(6):
        then(40, lambda: key("alternate"))
    then(40, shoot_overlay("overlay-excited"))
    then(900, shoot_overlay("overlay-idle"))

    # 2. Tray menu, as it is day to day.
    then(4000, tray_menu("tray-menu"))

    # 3. A live unlock: 10 keys cross 250 keystrokes (Ribbon clip).
    for _ in range(12):
        then(80, lambda: key("alternate"))
    then(2500, toast("toast-unlock"))
    then(1500, tray_menu("tray-menu-new-item"))

    # 4. Open Settings from the tray: it jumps to the Wardrobe page.
    then(1500, lambda: app.events.put(cat_type.AppEvent("settings", time.monotonic())))
    then(3500, lambda: (capture_window(tk_hwnd(app._settings_window.window), OUT / "live-settings-new-item.png"), log("wrote live-settings-new-item")))
    then(500, lambda: app._settings_window.close())

    # 5. Disabled from the tray.
    then(800, lambda: app.events.put(cat_type.AppEvent("toggle", time.monotonic())))
    then(800, tray_menu("tray-menu-disabled"))
    then(1500, lambda: app.events.put(cat_type.AppEvent("toggle", time.monotonic())))

    # 6. The tray's update item through each phase.
    then(800, set_update(UpdateUiState("checking", "Checking for updates…")))
    then(300, tray_menu("tray-menu-update-checking"))
    then(1500, set_update(UpdateUiState("available", "Cat Type 1.2.0 is available.", "1.2.0")))
    then(300, tray_menu("tray-menu-update-available"))
    then(1500, set_update(UpdateUiState("downloading", "Downloading update… 42%", "1.2.0")))
    then(300, tray_menu("tray-menu-update-downloading"))
    then(1500, set_update(UpdateUiState("ready", "Cat Type 1.2.0 is ready. Restart to finish updating.", "1.2.0")))
    then(300, tray_menu("tray-menu-update-ready"))
    then(1500, set_update(UpdateUiState("idle", "Ready to check for updates.")))

    # 7. Every update notification, spaced so they don't stack.
    v = cat_type.APP_VERSION
    for name, title, message in (
        ("toast-up-to-date", "Cat Type is up to date", f"Cat Type {v} is the newest version."),
        ("toast-update-available", "Cat Type update available",
         "Cat Type 1.2.0 is available. Choose Update to Cat Type 1.2.0 in the menu to get it."),
        ("toast-update-ready", "Cat Type update ready", "Cat Type 1.2.0 is ready — restart to update."),
        ("toast-check-failed", "Couldn't check for updates",
         "Couldn't reach the update server. Try again in a little while."),
        ("toast-install-failed", "Cat Type couldn't update",
         "Cat Type 1.2.0 couldn't be installed. Download it from the Cat Type releases page."),
    ):
        then(7000, notice(title, message))
        then(2500, toast(name))

    # 8. A second launch while this one runs.
    def second_launch():
        env = dict(os.environ)
        subprocess.Popen([sys.executable, str(ROOT / "cat_type.py")], env=env, cwd=str(ROOT))

        def grab():
            for _ in range(60):
                time.sleep(0.2)
                hwnd = user32.FindWindowW("#32770", "Cat Type")
                if hwnd:
                    time.sleep(0.5)
                    capture_window(hwnd, OUT / "already-running.png")
                    log("wrote already-running")
                    user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
                    return
            log("no already-running box")

        threading.Thread(target=grab, daemon=True).start()

    then(7000, second_launch)

    # 9. Quit from the tray.
    then(6000, lambda: app.events.put(cat_type.AppEvent("quit", time.monotonic())))

    def safe(fn):
        def run():
            try:
                fn()
            except Exception:
                import traceback
                traceback.print_exc()
        return run

    for when, fn in steps:
        root.after(when, safe(fn))
    app.run()
    log("done")


if __name__ == "__main__":
    main()
