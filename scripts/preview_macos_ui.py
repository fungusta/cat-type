"""Render the SwiftUI windows to PNG files for a visual check.

Usage: python scripts/preview_macos_ui.py OUTPUT_DIR [guide|settings ...]
Builds nothing: run scripts/build_macos_ui.py first.
"""

from __future__ import annotations

import ctypes
import sys
import tempfile
import tkinter as tk
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import macos_ui_bridge  # noqa: E402
from macos_ui_bridge import CrashMarker, load_bridge  # noqa: E402


def scenes(bridge, root):
    from macos_ui_windows import MacPermissionGuideWindow

    def guide(granted: bool, opened: bool):
        return MacPermissionGuideWindow(
            bridge, granted=granted, opened=opened,
            on_open_settings=lambda: None, on_help=lambda: None, on_close=lambda: None,
        )

    yield "guide-start", lambda: guide(False, False)
    yield "guide-waiting", lambda: guide(False, True)
    yield "guide-granted", lambda: guide(True, True)

    from auto_update import UpdateUiState
    from cat_settings import AppSettings
    from macos_ui_windows import MacSettingsWindow
    from usage_metrics import UsageMetrics

    from datetime import date, timedelta

    today = date.today()
    sample_daily = {
        (today - timedelta(days=back)).isoformat(): count
        for back, count in enumerate((420, 1830, 2410, 960, 0, 3120, 2250, 1400, 880, 1900))
    }
    sample_hourly = {
        f"{today.isoformat()}T{hour:02d}": count
        for hour, count in ((8, 60), (9, 180), (10, 90), (11, 40), (13, 50))
    }
    sample_metrics = UsageMetrics(
        total_keystrokes=48210, daily=sample_daily, hourly=sample_hourly,
    )

    from cat_type import ASSETS_ROOT
    from cat_accessories import ACCESSORY_BY_ID
    from ui_image_cache import StageImageCache

    image_cache = StageImageCache(ASSETS_ROOT, Path(tempfile.mkdtemp()))
    unlocked = {"ribbon-clip", "round-glasses", "bell-collar", "bow-tie", "beanie", "party-hat", "angel-wings",
                "striped-tee", "cozy-sweater", "balloon-bunch"}

    def settings(page: str = "Settings", settings: AppSettings | None = None, **options):
        options.setdefault("unlocked_accessories", unlocked)
        options.setdefault("defer", root.after_idle)
        window = MacSettingsWindow(
            bridge, settings or AppSettings(sounds=True), lambda _settings: None,
            usage_metrics=sample_metrics,
            requires_input_monitoring=True, input_monitoring_granted=False,
            on_request_input_monitoring=lambda: None,
            on_check_for_updates=lambda: None, on_open_release_page=lambda: None,
            update_status="Cat Type is up to date.", image_cache=image_cache, **options,
        )
        window.show_page(page)
        return window

    def downloading():
        window = settings()
        window.set_input_monitoring_status(True)
        window.set_update_state(UpdateUiState("downloading", "Downloading Cat Type 1.1.0…", "1.1.0"))
        return window

    yield "settings-page", settings
    yield "settings-downloading", downloading
    yield "settings-metrics", lambda: settings("Metrics")
    yield "settings-metrics-columns", lambda: settings(
        "Metrics", AppSettings(metrics_view="columns")
    )
    yield "settings-wardrobe", lambda: settings(
        "Wardrobe", AppSettings(cat_style="ginger", hat="beanie", glasses="round-glasses", body="striped-tee"),
        newly_unlocked=(ACCESSORY_BY_ID["party-hat"],),
    )

    def about():
        from achievements import Redemption

        window = settings("About", on_redeem_code=lambda _code: Redemption(
            "unlocked", (ACCESSORY_BY_ID["flower-crown"],)))
        window._redeem_code("sample")
        return window

    yield "settings-about", about


def main() -> None:
    output = Path(sys.argv[1])
    wanted = set(sys.argv[2:])
    output.mkdir(parents=True, exist_ok=True)
    root = tk.Tk()
    root.withdraw()
    marker = CrashMarker(Path(tempfile.mkdtemp()) / macos_ui_bridge.MARKER_NAME)
    bridge = load_bridge(lambda callback: root.after(16, callback), environ={}, marker=marker)
    if bridge is None:
        raise SystemExit("SwiftUI library unavailable; see the log line above.")
    snapshot = bridge._library.catui_debug_snapshot
    snapshot.argtypes = [ctypes.c_int64, ctypes.c_char_p, ctypes.c_int32]
    snapshot.restype = ctypes.c_int32
    queue = [(name, make) for name, make in scenes(bridge, root) if not wanted or name.split("-")[0] in wanted]

    def step() -> None:
        if not queue:
            bridge.shutdown()
            root.after(100, root.quit)
            return
        name, make = queue.pop(0)
        try:
            window = make()
        except Exception:
            import traceback

            traceback.print_exc()
            bridge.shutdown()
            root.quit()
            return
        handle = window._handle

        def shoot() -> None:
            for dark in (False, True):
                path = output / f"{name}-{'dark' if dark else 'light'}.png"
                ok = snapshot(handle, str(path).encode(), 1 if dark else 0)
                print(("wrote " if ok else "FAILED ") + str(path))
            window.close()
            root.after(200, step)

        # Long enough for the idle work (thumbnails, other cats) to finish.
        root.after(2500, shoot)

    root.after(100, step)
    root.mainloop()


if __name__ == "__main__":
    main()
