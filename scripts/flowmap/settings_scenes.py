"""Render every state of the Windows Settings window to PNG.

Usage: .venv\\Scripts\\python.exe scripts\\flowmap\\settings_scenes.py OUTPUT_DIR [scene-prefix ...]

Builds the real Tk SettingsWindow with sample data (no personal stats),
puts it into each state a person can reach and captures it with
PrintWindow. Nothing is saved: on_save is a no-op.
"""

from __future__ import annotations

import sys
import threading
import time
import tkinter as tk
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from capture import (  # noqa: E402
    capture_region, capture_window, close_native_menu, make_dpi_aware, native_menu_rect, tk_hwnd, window_rect,
)

make_dpi_aware()

from auto_update import UpdateUiState  # noqa: E402
from achievements import Redemption  # noqa: E402
from cat_accessories import ACCESSORY_BY_ID  # noqa: E402
from cat_settings import AppSettings  # noqa: E402
from settings_window import SettingsWindow  # noqa: E402
from usage_metrics import UsageMetrics  # noqa: E402

ICON = ROOT / "assets" / "icons" / "cat-type.png"

TODAY = date.today()
SAMPLE_METRICS = UsageMetrics(
    total_keystrokes=48210,
    daily={
        (TODAY - timedelta(days=back)).isoformat(): count
        for back, count in enumerate((
            2140, 1830, 2410, 960, 0, 3120, 2250, 1400, 880, 1900, 2600, 1750, 990, 2050, 300,
            1200, 2210, 1980, 0, 760, 1540, 2890, 2300, 1100, 640, 1880, 2470, 1320, 900, 1650,
        ))
    },
    hourly={
        f"{TODAY.isoformat()}T{hour:02d}": count
        for hour, count in ((8, 60), (9, 180), (10, 290), (11, 140), (13, 150), (14, 420), (15, 610), (16, 290))
    },
)
UNLOCKED = {"raincoat", "ribbon-clip", "round-glasses", "bell-collar", "bow-tie", "beanie", "party-hat", "angel-wings", "sunglasses"}
# The About scenes never use a real unlock code or show a gift: a stub decides
# what the typed sample word does, and the item it "unlocks" is an ordinary
# typing reward standing in for a gift.
SAMPLE_CODE = "SAMPLE CODE"
STAND_IN = ACCESSORY_BY_ID["striped-tee"]
MANY = tuple(ACCESSORY_BY_ID[i] for i in ("striped-tee", "headphones", "crown", "chef-hat", "wizard-hat", "tuxedo"))
DRESSED = AppSettings(cat_style="ginger", hat="beanie", glasses="round-glasses", neck="bell-collar")


# --- prepare steps: run after the window settles, before the capture -------

def find(widget, kind):
    found = []
    for child in widget.winfo_children():
        if type(child).__name__ == kind:
            found.append(child)
        found.extend(find(child, kind))
    return found


def metrics_range(days):
    def prepare(win):
        win.metrics_range_days.set(days)
        win._change_metrics_range()
    return prepare


def chart_hover(fraction):
    def prepare(win):
        chart = win.metrics_chart
        x = int(chart.winfo_width() * fraction)
        y = int(chart.winfo_height() * 0.5)
        chart.event_generate("<Motion>", x=x, y=y)
    return prepare


def scenes(root: tk.Tk):
    """(name, build, prepare, capture-kind)."""

    def window(page="Settings", settings=None, **options):
        options.setdefault("usage_metrics", SAMPLE_METRICS)
        options.setdefault("unlocked_accessories", set(UNLOCKED))
        options.setdefault("update_status", "Ready to check for updates.")
        win = SettingsWindow(
            root, settings or AppSettings(), lambda _s: None,
            icon_path=str(ICON) if ICON.exists() else None,
            keystroke_count=options["usage_metrics"].total_keystrokes,
            on_check_for_updates=lambda: None, on_open_release_page=lambda: None,
            **options,
        )
        if page != "Settings":
            win.show_page(page)
        return win

    def first_run(page):
        return lambda: window(page, AppSettings(), usage_metrics=UsageMetrics(), unlocked_accessories=set())

    # Settings page
    yield "settings-default", lambda: window(), None, "window"
    yield "settings-dressed", lambda: window(settings=DRESSED), None, "window"
    yield "settings-disabled", lambda: window(settings=AppSettings(enabled=False)), None, "window"
    yield "settings-sounds-on", lambda: window(settings=AppSettings(sounds=True)), None, "window"
    yield "settings-style-menu", lambda: window(settings=DRESSED), "style-menu", "menu"
    yield "settings-spot-menu", lambda: window(settings=DRESSED), "spot-menu", "menu"
    yield "settings-infotip", lambda: window(settings=DRESSED), "infotip", "closeup"

    def update(state):
        def make():
            win = window(settings=DRESSED)
            win.set_update_state(state)
            return win
        return make

    yield "update-idle", update(UpdateUiState("idle", "Ready to check for updates.")), None, "window"
    yield "update-checking", update(UpdateUiState("checking", "Checking for updates…")), None, "window"
    yield "update-uptodate", update(UpdateUiState("idle", "Cat Type is up to date.")), None, "window"
    yield "update-available", update(UpdateUiState("available", "Cat Type 1.4.0 is available.", "1.4.0")), None, "window"
    yield "update-downloading", update(UpdateUiState("downloading", "Downloading update… 42%", "1.4.0")), None, "window"
    yield "update-ready", update(UpdateUiState("ready", "Cat Type 1.4.0 is ready — restart to update.", "1.4.0")), None, "window"
    yield "update-failed", update(UpdateUiState("idle", "Update failed: the download was interrupted.")), None, "window"

    # Metrics page
    yield "metrics-line", lambda: window("Metrics", DRESSED), None, "window"
    yield "metrics-columns", lambda: window("Metrics", AppSettings(cat_style="ginger", hat="beanie", glasses="round-glasses", neck="bell-collar", metrics_view="columns")), None, "window"
    yield "metrics-1d", lambda: window("Metrics", DRESSED), metrics_range(1), "window"
    yield "metrics-30d", lambda: window("Metrics", DRESSED), metrics_range(30), "window"
    yield "metrics-hover", lambda: window("Metrics", DRESSED), chart_hover(0.62), "window"
    yield "metrics-empty", first_run("Metrics"), None, "window"

    # Wardrobe page
    yield "wardrobe-default", lambda: window("Wardrobe", DRESSED), None, "window"
    yield "wardrobe-tryon", lambda: window("Wardrobe", DRESSED), "tile-unlocked", "window+closeup"
    yield "wardrobe-locked", lambda: window("Wardrobe", DRESSED), "tile-locked", "window+closeup"
    yield "wardrobe-new-unlock", lambda: window(
        "Wardrobe", DRESSED, newly_unlocked=(ACCESSORY_BY_ID["party-hat"],),
    ), None, "window"
    yield "wardrobe-first-run", first_run("Wardrobe"), None, "window"

    # About page: links and unlock codes
    def about(result=None, typed="", redeem=False, page=None):
        def make():
            holder = {}

            def redeem_code(_code):
                outcome = result or Redemption("unknown")
                if outcome.status == "unlocked":
                    win = holder["win"]
                    win.update_unlocks(win.unlocked_accessories | {i.id for i in outcome.items}, outcome.items)
                return outcome

            holder["win"] = window("About", DRESSED, on_redeem_code=redeem_code)
            return holder["win"]

        def prepare(win):
            win.code_text.set(typed)
            if redeem:
                win._redeem_code()
            if page:
                win.show_page(page)
        return make, prepare

    for name, args in (
        ("about-main", {}),
        ("about-typed", {"typed": SAMPLE_CODE}),
        ("about-unlocked", {"typed": SAMPLE_CODE, "redeem": True, "result": Redemption("unlocked", (STAND_IN,))}),
        ("about-many", {"typed": SAMPLE_CODE, "redeem": True, "result": Redemption("unlocked", MANY)}),
        ("about-wrong", {"typed": "SAMPEL CODE", "redeem": True, "result": Redemption("unknown")}),
        ("about-owned", {"typed": SAMPLE_CODE, "redeem": True, "result": Redemption("owned")}),
        ("about-empty", {"typed": "", "redeem": True, "result": Redemption("empty")}),
        ("wardrobe-redeemed", {"typed": SAMPLE_CODE, "redeem": True, "result": Redemption("unlocked", (STAND_IN,)),
                               "page": "Wardrobe"}),
    ):
        make, prepare = about(**args)
        yield name, make, prepare, "window"

    # First launch
    yield "first-settings", first_run("Settings"), None, "window"


def run_prepare(win, prepare):
    """Returns the widget whose popup a close-up should include, if any."""
    if prepare is None:
        return None
    if callable(prepare):
        prepare(win)
        return None
    if prepare in ("style-menu", "spot-menu"):
        boxes = find(win.window, "SelectBox")
        return boxes[0 if prepare == "style-menu" else 1]
    if prepare == "infotip":
        tip = find(win.window, "InfoTip")[3]  # Cat style
        tip.event_generate("<Enter>")
        return tip
    if prepare.startswith("tile-"):
        state = prepare.removeprefix("tile-")
        tiles = [t for t in find(win.window, "AccessoryTile") if t.winfo_viewable() and t.state == state]
        # Prefer one in a later row so the try-on shows on the stage.
        tile = tiles[-1] if state == "unlocked" else tiles[1]
        tile.event_generate("<Enter>")
        tile.show_tooltip()
        return tile
    raise ValueError(prepare)


def popup_of(widget):
    for name in ("popup", "_popup", "tip", "_tip", "window_tip"):
        value = getattr(widget, name, None)
        if isinstance(value, tk.Toplevel) and value.winfo_exists():
            return value
    for child in widget.winfo_children():
        if isinstance(child, tk.Toplevel) and child.winfo_viewable():
            return child
    return None


def closeup(win, widget, path, pad=48):
    win.window.attributes("-topmost", True)
    win.window.update()
    boxes = [(widget.winfo_rootx(), widget.winfo_rooty(),
              widget.winfo_rootx() + widget.winfo_width(), widget.winfo_rooty() + widget.winfo_height())]
    popup = popup_of(widget)
    if popup is not None:
        # The window was just pinned on top; put the tooltip back above it.
        popup.attributes("-topmost", False)
        popup.attributes("-topmost", True)
        popup.lift()
        popup.update()
        time.sleep(0.15)
        boxes.append((popup.winfo_rootx(), popup.winfo_rooty(),
                      popup.winfo_rootx() + popup.winfo_width(), popup.winfo_rooty() + popup.winfo_height()))
    left, top, right, bottom = window_rect(tk_hwnd(win.window))
    box = (max(left, min(b[0] for b in boxes) - pad), max(top, min(b[1] for b in boxes) - pad),
           min(right, max(b[2] for b in boxes) + pad), min(bottom + 80, max(b[3] for b in boxes) + pad))
    capture_region(box, path)
    win.window.attributes("-topmost", False)


def main() -> None:
    out = Path(sys.argv[1])
    wanted = tuple(sys.argv[2:])
    out.mkdir(parents=True, exist_ok=True)
    root = tk.Tk()
    root.withdraw()
    queue = [s for s in scenes(root) if not wanted or s[0].startswith(wanted)]

    def step():
        if not queue:
            root.after(100, root.quit)
            return
        name, make, prepare, kind = queue.pop(0)
        try:
            win = make()
        except Exception:
            import traceback
            traceback.print_exc()
            root.after(10, step)
            return

        def finish():
            try:
                win.close()
            except Exception:
                pass
            root.after(300, step)

        def shoot():
            try:
                win.window.update()
                target = run_prepare(win, prepare)
                if kind == "menu":
                    # tk_popup runs a modal native menu loop: grab it from
                    # a helper thread, then close it.
                    # Pin the window so nothing else on screen can cover it,
                    # and crop to exactly the window plus the menu.
                    win.window.attributes("-topmost", True)
                    win.window.lift()
                    win.window.update()
                    rect = window_rect(tk_hwnd(win.window))

                    def grab():
                        time.sleep(0.8)
                        menu = native_menu_rect() or rect
                        box = (min(rect[0], menu[0]), min(rect[1], menu[1]),
                               max(rect[2], menu[2]), max(rect[3], menu[3]))
                        capture_region(box, out / f"{name}.png")
                        close_native_menu()

                    threading.Thread(target=grab, daemon=True).start()
                    target.open_menu()
                    win.window.attributes("-topmost", False)
                    print("wrote", name, flush=True)
                    root.after(300, finish)
                    return

                def later():
                    try:
                        win.window.update()
                        if "window" in kind:
                            capture_window(tk_hwnd(win.window), out / f"{name}.png")
                        if "closeup" in kind and target is not None:
                            closeup(win, target, out / f"{name}-closeup.png")
                        print("wrote", name, flush=True)
                    except Exception:
                        import traceback
                        traceback.print_exc()
                    finish()

                root.after(1200 if prepare else 50, later)
            except Exception:
                import traceback
                traceback.print_exc()
                finish()

        # Long enough for the fade-in, loader and thumbnails to finish.
        root.after(2500, shoot)

    root.after(100, step)
    # Hard stop so a stuck scene can never hang the run.
    root.after(480_000, root.quit)
    root.mainloop()


if __name__ == "__main__":
    main()
