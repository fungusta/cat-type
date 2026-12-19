from __future__ import annotations

import math
import sys
import tkinter as tk
import tempfile
import time
import unittest
from contextlib import ExitStack
from datetime import date, datetime, timedelta
from pathlib import Path
from tkinter import font as tkfont
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from settings_copy import ABOUT_LINKS

from app_version import APP_VERSION, IS_BETA_BUILD
from auto_update import UpdateUiState
from cat_accessories import ACCESSORY_BY_ID
from cat_settings import CAT_VARIANTS, AppSettings, SettingsStore
from settings_window import CatScale, SettingsWindow
from ui_surfaces import RoundedPanel
from usage_metrics import UsageMetrics
from ui_surfaces import RoundedAction, RoundedBadge, pill_border, soft_pill_radius

# Layout numbers in the compact design are Segoe UI's; other platforms'
# wider fonts may take a toolbar row more, though everything still fits.
WINDOWS_FONTS = sys.platform == "win32"


def settle_settings_window(view: SettingsWindow, passes: int = 6, timeout: float = 3.0) -> None:
    """Run Tk until the window has built, settled its size and appeared.

    Startup sizing finishes on timers out of sight, so a fixed number of
    ``update()`` passes reaches the finished window only on a fast machine.
    """
    deadline = time.monotonic() + timeout
    for _ in range(passes):
        view.window.update()
    while time.monotonic() < deadline and (
        view._settle_after_id is not None
        or view._preview_hydration_after_id is not None
        or not view._window_revealed
    ):
        view.window.update()


class SettingsWindowSizingTests(unittest.TestCase):
    def test_window_is_resizable_in_both_dimensions(self) -> None:
        window = Mock()
        with ExitStack() as stack:
            stack.enter_context(
                patch("settings_window.tk.Toplevel", return_value=window)
            )
            for variable_type in (
                "BooleanVar",
                "StringVar",
                "IntVar",
                "DoubleVar",
            ):
                stack.enter_context(patch(f"settings_window.tk.{variable_type}"))
            for method_name in (
                "_configure_fonts",
                "_configure_styles",
                "_load_preview_frames",
                "_build",
                "_center",
                "_center_shell",
                "_animate_preview",
                "_settings_from_controls",
            ):
                stack.enter_context(patch.object(SettingsWindow, method_name))

            SettingsWindow(Mock(), AppSettings(), Mock())

        window.geometry.assert_called_once_with("720x600")
        window.minsize.assert_called_once_with(640, 480)
        window.resizable.assert_called_once_with(True, True)

    def test_preferred_size_is_clamped_to_available_screen(self) -> None:
        fit_to_screen = getattr(
            SettingsWindow,
            "_fit_to_screen",
            lambda *_args: None,
        )

        self.assertEqual(
            fit_to_screen(920, 800, 1920, 1080),
            (920, 800),
        )
        self.assertEqual(
            fit_to_screen(920, 800, 1366, 768),
            (920, 688),
        )
        self.assertEqual(
            fit_to_screen(920, 800, 800, 600),
            (760, 520),
        )
        self.assertEqual(
            fit_to_screen(920, 800, 640, 480),
            (600, 400),
        )

    def test_content_fitted_height_adds_only_overflow_within_screen(self) -> None:
        fitted_height = getattr(
            SettingsWindow,
            "_content_fitted_height",
            lambda *_args: None,
        )

        self.assertEqual(fitted_height(800, 800, 775, 724, 1120), 851)
        self.assertEqual(fitted_height(800, 800, 677, 736, 1120), 800)
        self.assertEqual(fitted_height(800, 800, 1228, 736, 1120), 1120)
        self.assertEqual(fitted_height(600, 1268, 667, 1205, 1920), 730)

    def test_content_viewport_height_excludes_footer_and_padding(self) -> None:
        viewport_height = getattr(
            SettingsWindow,
            "_content_viewport_height",
            lambda *_args: None,
        )

        self.assertEqual(viewport_height(300, 35), 254)
        self.assertEqual(viewport_height(514, 35), 468)
        self.assertEqual(viewport_height(363, 35), 317)
        self.assertEqual(viewport_height(20, 35), 1)

    def test_center_reduces_minimum_when_screen_is_too_small(self) -> None:
        settings_window = SettingsWindow.__new__(SettingsWindow)
        window = Mock()
        window.winfo_width.return_value = 920
        window.winfo_height.side_effect = [800, 400]
        window.winfo_screenwidth.return_value = 640
        window.winfo_screenheight.return_value = 480
        window.maxsize.return_value = (625, 450)
        settings_window.window = window
        scroll_canvas = Mock()
        scroll_canvas.bbox.return_value = None
        scroll_canvas.winfo_height.return_value = 400
        settings_window.scroll_canvas = scroll_canvas
        settings_window._settle_content_layout = Mock()
        settings_window.footer = Mock()
        settings_window.footer.winfo_reqheight.return_value = 35

        settings_window._center()

        window.minsize.assert_called_once_with(600, 400)
        settings_window._settle_content_layout.assert_called_once_with(600, 354)
        self.assertEqual(
            window.geometry.call_args_list,
            [call("600x400"), call("600x400+20+24")],
        )

    def test_content_layout_settles_canvas_width_before_measurement(self) -> None:
        settings_window = SettingsWindow.__new__(SettingsWindow)
        events: list[tuple[str, int | None]] = []
        settings_window.window = Mock()
        settings_window.scroll_canvas = Mock()
        settings_window.scrollbar = Mock()
        settings_window.scrollbar.winfo_manager.side_effect = ["pack", ""]
        settings_window.scrollbar.winfo_reqwidth.return_value = 16
        settings_window.scroll_canvas.itemconfigure.side_effect = (
            lambda _item, *, width: events.append(("canvas", width))
        )
        settings_window._scroll_content_id = 42
        settings_window._apply_responsive_layout = Mock(
            side_effect=lambda width: events.append(("layout", width))
        )
        settings_window.window.update_idletasks.side_effect = lambda: (
            events.append(("idle", None))
        )
        settings_window._sync_scrollbar_visibility = Mock(
            side_effect=lambda viewport_height: events.append(
                ("scrollbar", viewport_height)
            )
        )

        try:
            settings_window._settle_content_layout(855, 453)
        except TypeError as error:
            self.fail(
                "_settle_content_layout must accept the target window width: "
                f"{error}"
            )

        expected_events: list[tuple[str, int | None]] = []
        for width in (839, 855):
            expected_events.extend(
                [
                    ("canvas", width),
                    ("layout", width),
                    ("idle", None),
                    ("scrollbar", 453),
                    ("idle", None),
                ]
            )
        self.assertEqual(
            events,
            expected_events,
        )


class SettingsWindowMetricsGeometryTests(unittest.TestCase):
    def test_uneven_month_labels_do_not_overlap_after_position_clamping(self) -> None:
        # Thirty-day labels land every five days, plus the final day. Six
        # count-selected labels leave only four buckets between the last two.
        candidates = [0, 5, 10, 20, 25, 29]
        width = 540
        text_width = 76  # Includes the canvas text bounding-box inset.
        labels = [(index, 20 + index * 504 / 29, text_width) for index in candidates]
        centers = SettingsWindow._metric_label_centers(labels, width)
        self.assertIn(29, centers)
        self.assertNotIn(25, centers)
        self.assertGreaterEqual(len(centers), 2)
        bounds = sorted((x - text_width / 2, x + text_width / 2) for x in centers.values())
        self.assertGreaterEqual(bounds[0][0], 0)
        self.assertLessEqual(bounds[-1][1], width)
        for previous, following in zip(bounds, bounds[1:]):
            self.assertGreaterEqual(following[0] - previous[1], 8)

    def test_compact_axis_labels_preserve_exact_significant_digits(self) -> None:
        ticks = (0, 5_000_000_000, 10_000_000_000, 15_000_000_000, 20_000_000_000)
        self.assertEqual(
            [SettingsWindow._format_metric_tick(tick, compact=True) for tick in ticks],
            ["0", "5e9", "1e10", "1.5e10", "2e10"],
        )

    def test_axis_label_selection_can_keep_one_measured_label(self) -> None:
        labels = ["18 Dec", None, "23 Dec", None, "28 Dec"]
        self.assertEqual(
            SettingsWindow._metric_label_indices(labels, 90, minimum_spacing=80),
            {4},
        )
        self.assertEqual(
            SettingsWindow._metric_label_indices(labels, 200, minimum_spacing=80),
            {0, 4},
        )

    def test_line_positions_use_exact_bucket_endpoints(self) -> None:
        self.assertEqual(
            SettingsWindow._metric_line_positions(
                [0, 50, 100],
                300,
                200,
                left=40,
                right=20,
                top=20,
                bottom=30,
            ),
            [(40.0, 170.0), (160.0, 95.0), (280.0, 20.0)],
        )

    def test_column_positions_center_discrete_buckets(self) -> None:
        self.assertEqual(
            SettingsWindow._metric_column_positions(
                [0, 50, 100],
                300,
                200,
                left=40,
                right=20,
                top=20,
                bottom=30,
            ),
            [
                (80.0, 170.0, 170.0),
                (160.0, 170.0, 95.0),
                (240.0, 170.0, 20.0),
            ],
        )

    def test_metric_axis_uses_nice_ticks_and_peak_headroom(self) -> None:
        self.assertEqual(
            SettingsWindow._metric_axis(1),
            (2, [0, 1, 2]),
        )
        self.assertEqual(
            SettingsWindow._metric_axis(100),
            (150, [0, 50, 100, 150]),
        )
        self.assertEqual(
            SettingsWindow._metric_axis(274),
            (400, [0, 200, 400]),
        )

        positions = SettingsWindow._metric_line_positions(
            [0, 50, 100],
            300,
            200,
            left=40,
            right=20,
            top=20,
            bottom=30,
            maximum=125,
        )

        self.assertEqual(
            positions,
            [(40.0, 170.0), (160.0, 110.0), (280.0, 50.0)],
        )


class SettingsWindowCiTests(unittest.TestCase):
    def test_cross_platform_workflows_run_settings_window_tests(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        runner = (project_root / "scripts/run_ci_tests.py").read_text(encoding="utf-8")
        self.assertIn("tests.test_settings_window", runner)
        for workflow_path in (
            project_root / ".github/workflows/build.yml",
            project_root / ".github/workflows/release.yml",
        ):
            with self.subTest(workflow=workflow_path):
                workflow = workflow_path.read_text(encoding="utf-8")
                self.assertTrue(
                    "tests.test_settings_window" in workflow
                    or "scripts/run_ci_tests.py" in workflow
                )


class SettingsWindowScrollingTests(unittest.TestCase):
    def test_wheel_events_are_normalized_across_platforms(self) -> None:
        wheel_units = getattr(
            SettingsWindow,
            "_wheel_scroll_units",
            lambda _event: None,
        )

        cases = (
            (SimpleNamespace(delta=120, num=None), -1),
            (SimpleNamespace(delta=-120, num=None), 1),
            (SimpleNamespace(delta=240, num=None), -2),
            (SimpleNamespace(delta=1, num=None), -1),
            (SimpleNamespace(delta=0, num=4), -1),
            (SimpleNamespace(delta=0, num=5), 1),
            (SimpleNamespace(delta=0, num=None), 0),
        )
        for event, expected in cases:
            with self.subTest(event=event):
                self.assertEqual(wheel_units(event), expected)

    def test_classic_aqua_wheel_scrolls_by_line_distance(self) -> None:
        # Tk 8.6 on macOS reports wheel and trackpad travel in lines: about
        # one per event, many events per swipe. Each becomes a short step.
        pixels = SettingsWindow._wheel_scroll_pixels
        self.assertEqual(pixels(SimpleNamespace(delta=1), "aqua", 8.6), -10)
        self.assertEqual(pixels(SimpleNamespace(delta=-3), "aqua", 8.6), 30)
        self.assertIsNone(pixels(SimpleNamespace(delta=0), "aqua", 8.6))
        # Windows, X11 and Tk 9 Aqua keep notch-based unit scrolling.
        self.assertIsNone(pixels(SimpleNamespace(delta=-120), "win32", 8.6))
        self.assertIsNone(pixels(SimpleNamespace(delta=-120), "aqua", 9.0))

    def test_touchpad_deltas_decode_to_pixel_travel(self) -> None:
        def packed(dx: int, dy: int) -> int:
            return (dx << 16) | (dy & 0xFFFF)

        pixels = SettingsWindow._touchpad_scroll_pixels
        self.assertEqual(pixels(packed(5, -12)), 12)
        self.assertEqual(pixels(packed(-3, 7)), -7)
        self.assertEqual(pixels(packed(4, 0)), 0)

    def test_aqua_wheel_moves_content_by_pixels(self) -> None:
        settings_window = SettingsWindow.__new__(SettingsWindow)
        settings_window._windowing_system = "aqua"
        canvas = Mock()
        canvas.bbox.return_value = (0, 0, 700, 1000)
        canvas.winfo_height.return_value = 400
        canvas.yview.return_value = (0.5, 0.9)
        canvas.master = None
        settings_window.scroll_canvas = canvas
        event = SimpleNamespace(widget=canvas, delta=-2, num=None)

        with patch("settings_window.tk.TkVersion", 8.6):
            result = settings_window._on_mouse_wheel(event)

        canvas.yview_moveto.assert_called_once()
        self.assertAlmostEqual(canvas.yview_moveto.call_args.args[0], 0.52)
        canvas.yview_scroll.assert_not_called()
        self.assertEqual(result, "break")

    def test_touchpad_scroll_moves_content_by_pixels(self) -> None:
        settings_window = SettingsWindow.__new__(SettingsWindow)
        canvas = Mock()
        canvas.bbox.return_value = (0, 0, 700, 1000)
        canvas.winfo_height.return_value = 400
        canvas.yview.return_value = (0.2, 0.6)
        canvas.master = None
        settings_window.scroll_canvas = canvas
        event = SimpleNamespace(widget=canvas, delta=(0 << 16) | (-50 & 0xFFFF))

        result = settings_window._on_touchpad_scroll(event)

        self.assertAlmostEqual(canvas.yview_moveto.call_args.args[0], 0.25)
        self.assertEqual(result, "break")

    def test_wheel_scrolls_overflowing_content_under_pointer(self) -> None:
        settings_window = SettingsWindow.__new__(SettingsWindow)
        canvas = Mock()
        canvas.bbox.return_value = (0, 0, 700, 900)
        canvas.winfo_height.return_value = 400
        canvas.master = None
        settings_window.scroll_canvas = canvas
        content = SimpleNamespace(master=canvas)
        child = SimpleNamespace(master=content)
        event = SimpleNamespace(widget=child, delta=-120, num=None)
        handle_wheel = getattr(
            settings_window,
            "_on_mouse_wheel",
            lambda _event: None,
        )

        result = handle_wheel(event)

        canvas.yview_scroll.assert_called_once_with(1, "units")
        self.assertEqual(result, "break")

    def test_wheel_ignores_footer_and_content_that_fits(self) -> None:
        settings_window = SettingsWindow.__new__(SettingsWindow)
        canvas = Mock()
        canvas.bbox.return_value = (0, 0, 700, 300)
        canvas.winfo_height.return_value = 400
        canvas.master = None
        settings_window.scroll_canvas = canvas
        content = SimpleNamespace(master=canvas)
        footer_child = SimpleNamespace(master=None)
        handle_wheel = getattr(
            settings_window,
            "_on_mouse_wheel",
            lambda _event: None,
        )

        result_over_footer = handle_wheel(
            SimpleNamespace(
                widget=footer_child,
                delta=-120,
                num=None,
            )
        )
        result_when_content_fits = handle_wheel(
            SimpleNamespace(
                widget=content,
                delta=-120,
                num=None,
            )
        )

        canvas.yview_scroll.assert_not_called()
        self.assertIsNone(result_over_footer)
        self.assertIsNone(result_when_content_fits)

    def test_scrollbar_is_hidden_when_content_fits(self) -> None:
        settings_window = SettingsWindow.__new__(SettingsWindow)
        canvas = Mock()
        canvas.bbox.return_value = (0, 0, 700, 300)
        canvas.winfo_height.return_value = 400
        scrollbar = Mock()
        scrollbar.winfo_manager.return_value = "pack"
        settings_window.scroll_canvas = canvas
        settings_window.scrollbar = scrollbar

        settings_window._sync_scrollbar_visibility()

        scrollbar.pack_forget.assert_called_once_with()
        canvas.yview_moveto.assert_called_once_with(0)

    def test_scrollbar_waits_for_nested_height_requests_before_hiding(self) -> None:
        settings_window = SettingsWindow.__new__(SettingsWindow)
        canvas = Mock()
        canvas.bbox.return_value = (0, 0, 601, 580)
        canvas.winfo_height.return_value = 596
        scrollbar = Mock()
        scrollbar.winfo_manager.return_value = "pack"
        content = Mock()
        content.winfo_rooty.return_value = 0
        content.winfo_reqheight.return_value = 580
        shelf = Mock()
        shelf.winfo_ismapped.return_value = True
        shelf.winfo_rooty.return_value = 90
        shelf.winfo_height.return_value = 490
        shelf.winfo_reqheight.return_value = 558
        shelf.winfo_children.return_value = []
        hidden_shelf = Mock()
        hidden_shelf.winfo_ismapped.return_value = False
        hidden_shelf.winfo_manager.return_value = ""
        hidden_shelf.winfo_reqheight.return_value = 2000
        content.winfo_children.return_value = [shelf, hidden_shelf]
        settings_window.scroll_content = content
        settings_window.scroll_canvas = canvas
        settings_window.scrollbar = scrollbar

        # The canvas bbox still fits while a nested shelf's pending request
        # already overflows. Hiding now would reverse the width change before
        # that request has propagated through the parents.
        for origin in (0, 250, -200):
            with self.subTest(content_origin=origin):
                content.winfo_rooty.return_value = origin
                shelf.winfo_rooty.return_value = origin + 90
                settings_window._sync_scrollbar_visibility()
                scrollbar.pack_forget.assert_not_called()

        # Once the real content shrinks, the bar must still disappear.
        shelf.winfo_reqheight.return_value = 490
        settings_window._sync_scrollbar_visibility()
        scrollbar.pack_forget.assert_called_once_with()
        hidden_shelf.winfo_reqheight.assert_not_called()

        # Further content growth restores access immediately, even before
        # the outer canvas window has adopted the new requested height.
        scrollbar.winfo_manager.return_value = ""
        shelf.winfo_reqheight.return_value = 558
        settings_window._sync_scrollbar_visibility()
        scrollbar.pack.assert_called_once_with(side="right", fill="y", before=canvas)

    def test_scrollbar_uses_deterministic_viewport_during_opening(self) -> None:
        settings_window = SettingsWindow.__new__(SettingsWindow)
        canvas = Mock()
        canvas.bbox.return_value = (0, 0, 700, 453)
        canvas.winfo_height.return_value = 239
        scrollbar = Mock()
        scrollbar.winfo_manager.return_value = "pack"
        settings_window.scroll_canvas = canvas
        settings_window.scrollbar = scrollbar

        try:
            settings_window._sync_scrollbar_visibility(453)
        except TypeError as error:
            self.fail(
                "_sync_scrollbar_visibility must accept viewport height: "
                f"{error}"
            )

        scrollbar.pack_forget.assert_called_once_with()
        canvas.yview_moveto.assert_called_once_with(0)

    def test_scrollbar_is_restored_for_overflowing_content(self) -> None:
        settings_window = SettingsWindow.__new__(SettingsWindow)
        canvas = Mock()
        canvas.bbox.return_value = (0, 0, 700, 900)
        canvas.winfo_height.return_value = 400
        scrollbar = Mock()
        scrollbar.winfo_manager.return_value = ""
        settings_window.scroll_canvas = canvas
        settings_window.scrollbar = scrollbar

        settings_window._sync_scrollbar_visibility()

        scrollbar.pack.assert_called_once_with(
            side="right",
            fill="y",
            before=canvas,
        )


class CompactShellTests(unittest.TestCase):
    def setUp(self) -> None:
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk display is unavailable: {error}")
        self.root.withdraw()

        def destroy_root():
            for callback in self.root.tk.call("after", "info"):
                self.root.tk.call("after", "cancel", callback)
            self.root.destroy()
        self.addCleanup(destroy_root)

    def _view(self, *args, **kwargs) -> SettingsWindow:
        view = SettingsWindow(self.root, AppSettings(), *args, **kwargs)
        settle_settings_window(view)
        return view

    def test_tk_settings_window_exists_false_after_destroy(self):
        view = self._view(Mock())
        self.assertTrue(view.exists())
        view.window.destroy()
        self.assertFalse(view.exists())

    def test_default_size_is_compact(self):
        self.assertEqual((SettingsWindow.PREFERRED_WIDTH, SettingsWindow.PREFERRED_HEIGHT), (720, 600))
        self.assertEqual((SettingsWindow.MIN_WIDTH, SettingsWindow.MIN_HEIGHT), (640, 480))

    def test_nav_has_four_pages(self):
        view = self._view(Mock())
        self.assertEqual(SettingsWindow.PAGE_LABELS, ("Settings", "Metrics", "Wardrobe", "About"))
        self.assertEqual(tuple(view.page_buttons), ("Settings", "Metrics", "Wardrobe", "About"))
        self.assertFalse(hasattr(view, "achievements"))
        self.assertFalse(hasattr(view, "update_achievements"))

    def test_about_page_lists_links_that_open_in_the_browser(self):
        view = self._view(Mock())
        view.show_page("About")
        settle_settings_window(view)
        self.assertTrue(view.about_page.winfo_ismapped())
        self.assertEqual(list(view.about_links), [label for label, _url, _icon in ABOUT_LINKS])
        # Without a way to redeem codes, the code box is left out.
        self.assertFalse(hasattr(view, "code_entry"))
        with patch("settings_window.webbrowser.open") as open_url:
            urls = {label: url for label, url, _icon in ABOUT_LINKS}
            row = view.about_links["Help"]
            row.focus_force()
            view.window.update()
            row.event_generate("<Return>")
            open_url.assert_called_once_with(urls["Help"])
            # The whole row is the target, its words included.
            row = view.about_links["Privacy"]
            row._parts[1].event_generate("<ButtonRelease-1>", x=2, y=2)
            open_url.assert_called_with(urls["Privacy"])
            # Letting go outside the row cancels the click.
            row.event_generate("<ButtonRelease-1>", x=5, y=row.winfo_height() + 60)
            self.assertEqual(open_url.call_count, 2)
        for row in view.about_links.values():
            self.assertEqual(row.winfo_width(), row.master.winfo_width())

    def test_about_page_redeems_a_code_and_says_what_it_did(self):
        from achievements import Redemption
        from cat_accessories import ACCESSORY_BY_ID

        redeem = Mock(return_value=Redemption("unknown"))
        view = self._view(Mock(), on_redeem_code=redeem)
        view.show_page("About")
        settle_settings_window(view)
        self.assertTrue(view.code_entry.winfo_ismapped())
        view.code_text.set("typo")
        view.redeem_button.invoke()
        redeem.assert_called_once_with("typo")
        self.assertIn("didn't work", view.code_feedback.get())
        self.assertEqual(view.code_text.get(), "typo")
        redeem.return_value = Redemption("unlocked", (ACCESSORY_BY_ID["monocle"],))
        view.code_entry.focus_force()
        view.window.update()
        view.code_entry.event_generate("<Return>")
        view.window.update()
        self.assertEqual(view.code_feedback.get(), "Unlocked: Monocle. It's waiting in the Wardrobe.")
        self.assertEqual(view.code_text.get(), "")

    def test_rail_stage_is_short_and_wide(self):
        view = self._view(Mock())
        self.assertEqual((SettingsWindow.RAIL_WIDTH, SettingsWindow.RAIL_STAGE_HEIGHT), (176, 96))
        self.assertEqual(int(view.rail_preview.cget("height")), SettingsWindow.RAIL_STAGE_HEIGHT)
        self.assertEqual(int(view.rail_preview.cget("width")), SettingsWindow.RAIL_WIDTH - 24)
        self.assertGreater(int(view.rail_preview.cget("width")), SettingsWindow.RAIL_STAGE_HEIGHT)
        self.assertEqual(view.page_switcher.winfo_width(), SettingsWindow.RAIL_WIDTH)

    def test_nav_rows_span_the_rail_and_the_selected_row_is_accent(self):
        view = self._view(Mock())
        for label, button in view.page_buttons.items():
            self.assertEqual(button.winfo_width(), SettingsWindow.RAIL_WIDTH - 24, label)
            self.assertEqual(button._icon, label.lower())
        view.show_page("Metrics")
        selected = view.page_buttons["Metrics"]
        self.assertEqual(view.active_page.get(), "Metrics")
        self.assertEqual(selected.cget("selectcolor"), view.ACCENT)
        self.assertEqual(str(selected.cget("foreground")), view.ACCENT_DARK)
        self.assertEqual(str(view.page_buttons["Settings"].cget("foreground")), view.INK)
        self.assertTrue(view.metrics_page.winfo_manager())

    def test_update_unlocks_forwards_to_the_wardrobe(self):
        view = self._view(Mock())
        reward = ACCESSORY_BY_ID["round-glasses"]
        view.update_unlocks({reward.id}, (reward,))
        self.assertEqual(view.unlocked_accessories, {reward.id})
        view.show_page("Wardrobe")
        self.assertIn(reward.id, view.wardrobe.unlocked)

    def test_no_title_row_close_button_or_save_display(self):
        view = self._view(Mock())
        for name in ("page_heading", "save_status_label", "retry_button", "close_button",
                     "update_status_label", "check_for_updates_button"):
            self.assertFalse(hasattr(view, name), name)
        # "Mix it up" lives on the rail cat's stage now (see test_wardrobe_integration).
        self.assertFalse(hasattr(view, "mix_it_up_button"))

    def test_footer_shows_update_link_and_version(self):
        on_check = Mock()
        view = self._view(Mock(), on_check_for_updates=on_check)
        self.assertEqual(view.footer_update_link.cget("text"), "Check for updates")
        expected = f"· v{APP_VERSION}" + (" · Beta" if IS_BETA_BUILD else "")
        self.assertEqual(view.footer_version_label.cget("text"), expected)
        view.footer_update_link.invoke()
        on_check.assert_called_once_with()
        view.set_update_status("Checking…", checking=True)
        self.assertEqual(view.footer_update_link.cget("text"), "Checking…")
        self.assertEqual(str(view.footer_update_link.cget("state")), "disabled")
        view.set_update_status("Cat Type is up to date.")
        self.assertEqual(str(view.footer_update_link.cget("state")), "normal")

    def test_one_space_separates_the_update_link_from_the_version(self):
        view = self._view(Mock(), on_check_for_updates=Mock())
        settle_settings_window(view)
        link, version = view.footer_update_link, view.footer_version_label
        font = view.fonts["small"]
        link_text_right = link.winfo_rootx() + (link.winfo_width() + font.measure(link.cget("text"))) // 2
        version_text_left = (version.winfo_rootx() + int(str(version.cget("borderwidth")))
                             + int(str(version.cget("padx"))))
        self.assertTrue(str(version.cget("text")).startswith("· v"))
        self.assertAlmostEqual(version_text_left - link_text_right, font.measure(" "), delta=1)

    def test_footer_items_are_right_aligned_in_order(self):
        view = self._view(Mock(), on_check_for_updates=Mock(), on_open_release_page=Mock())
        view.set_update_status("Cat Type 9.9.9 is available.")
        settle_settings_window(view)
        link, version, release = (view.footer_update_link, view.footer_version_label,
                                  view.footer_release_link)
        self.assertLess(link.winfo_rootx(), version.winfo_rootx())
        self.assertLess(version.winfo_rootx(), release.winfo_rootx())
        footer_right = view.footer.winfo_rootx() + view.footer.winfo_width()
        self.assertLessEqual(release.winfo_rootx() + release.winfo_width(), footer_right)
        self.assertGreater(link.winfo_rootx(), view.footer.winfo_rootx() + view.footer.winfo_width() // 3)

    def test_release_link_appears_only_when_an_update_offers_a_release(self):
        on_release = Mock()
        view = self._view(Mock(), on_check_for_updates=Mock(), on_open_release_page=on_release,
                          update_status="Ready to check for updates.")
        self.assertFalse(view.footer_release_link.winfo_manager())
        view.set_update_status("Cat Type 9.9.9 is available.")
        self.assertTrue(view.footer_release_link.winfo_manager())
        view.footer_release_link.invoke()
        on_release.assert_called_once_with()
        view.set_update_status("Checking for updates…", checking=True)
        self.assertFalse(view.footer_release_link.winfo_manager())
        view.set_update_status("Cat Type is up to date.")
        self.assertFalse(view.footer_release_link.winfo_manager())

    def test_release_link_stays_hidden_without_a_release_handler(self):
        view = self._view(Mock(), on_check_for_updates=Mock())
        view.set_update_status("Cat Type 9.9.9 is available.")
        self.assertFalse(view.footer_release_link.winfo_manager())

    def test_long_update_status_is_shortened_for_the_footer(self):
        view = self._view(Mock(), on_check_for_updates=Mock(), on_open_release_page=Mock())
        view.set_update_status(
            "Cat Type 9.9.9 is available. Download it from https://example.invalid/releases"
        )
        self.assertEqual(view.footer_update_link.cget("text"), "Cat Type 9.9.9 is available.")
        self.assertEqual(view.update_status_text.get(),
                         "Cat Type 9.9.9 is available. Download it from https://example.invalid/releases")

    def test_terminal_status_reverts_to_check_for_updates_after_five_seconds(self):
        view = self._view(Mock(), on_check_for_updates=Mock(), on_open_release_page=Mock())
        with patch.object(view.window, "after", return_value="revert-1") as after, \
                patch.object(view.window, "after_cancel") as cancel:
            view.set_update_status("Cat Type is up to date.")
            self.assertEqual(view.footer_update_link.cget("text"), "Cat Type is up to date.")
            reverts = [c.args for c in after.call_args_list if c.args[0] == 5000]
            self.assertEqual(len(reverts), 1)
            # A newer status cancels the pending revert and schedules its own.
            view.set_update_status("Update failed: network down")
            cancel.assert_any_call("revert-1")
            reverts = [c.args for c in after.call_args_list if c.args[0] == 5000]
            self.assertEqual(len(reverts), 2)
            reverts[-1][1]()
        self.assertEqual(view.footer_update_link.cget("text"), "Check for updates")
        self.assertIsNone(view._update_revert_after_id)

    def test_release_and_checking_statuses_persist(self):
        view = self._view(Mock(), on_check_for_updates=Mock(), on_open_release_page=Mock())
        with patch.object(view.window, "after") as after:
            view.set_update_status("Checking for updates…", checking=True)
            view.set_update_status("Cat Type 9.9.9 is available.")
        self.assertEqual([c for c in after.call_args_list if c.args[0] == 5000], [])
        self.assertEqual(view.footer_update_link.cget("text"), "Cat Type 9.9.9 is available.")
        self.assertTrue(view.footer_release_link.winfo_manager())

    def test_pending_revert_is_cancelled_on_close(self):
        view = self._view(Mock(), on_check_for_updates=Mock())
        view.set_update_status("Cat Type is up to date.")
        pending = view._update_revert_after_id
        self.assertIsNotNone(pending)
        view.close()
        self.assertNotIn(pending, self.root.tk.call("after", "info"))

    def test_disabled_footer_link_uses_the_arrow_cursor(self):
        view = self._view(Mock(), on_check_for_updates=Mock())
        view.set_update_status("Checking…", checking=True)
        self.assertEqual(str(view.footer_update_link.cget("cursor")), "arrow")
        view.set_update_status("Cat Type is up to date.")
        self.assertNotEqual(str(view.footer_update_link.cget("cursor")), "arrow")

    def test_failed_save_is_logged_not_shown(self):
        on_save = Mock(side_effect=OSError("disk full"))
        view = self._view(on_save)
        with patch("sys.stderr") as err:
            view.enabled.set(not view.enabled.get())
            self.root.update()
            self.assertFalse(view._save())
        self.assertTrue(err.write.called)
        self.assertTrue(view._save_failed)
        self.assertFalse(hasattr(view, "save_status"))

    def test_close_still_closes_when_the_last_save_raises_something_unexpected(self):
        on_close = Mock()
        view = self._view(Mock(), on_close=on_close)
        view._on_save = Mock(side_effect=ValueError("bad settings"))
        view.size_percent.set(140)  # a pending (debounced) save
        with patch("sys.stderr") as err:
            view.close()
        view._on_save.assert_called_once()
        self.assertTrue(err.write.called)
        self.assertIn("bad settings", "".join(c.args[0] for c in err.write.call_args_list))
        self.assertFalse(view.window.winfo_exists())
        on_close.assert_called_once_with()

    def _view_requiring_input_monitoring(self, **kwargs) -> SettingsWindow:
        # Input Monitoring is a macOS permission; asking for the row directly
        # lets its states be checked on every platform.
        return self._view(Mock(), requires_input_monitoring=True,
                          on_request_input_monitoring=Mock(), **kwargs)

    @staticmethod
    def _descendants(widget: tk.Misc):
        for child in widget.winfo_children():
            yield child
            yield from CompactShellTests._descendants(child)

    def test_settings_sections_and_rows(self):
        view = self._view(Mock())
        self.assertEqual(view.settings_section_titles, ["COMPANION", "APPEARANCE", "TIMING & SOUND"])
        self.assertFalse(hasattr(view, "cat_style_buttons"))
        self.assertEqual(tuple(view.cat_style_menu.cget("values")),
                         ("Mix it up", "Mushroom", "Donut", "Peanut", "Leo", "Maru", "Allie"))
        view.cat_style_menu.set("Donut")
        self.root.update()
        self.assertEqual(view.cat_style.get(), "Donut")
        self.assertEqual(view._settings_from_controls().cat_style, "ginger")

    def test_section_panel_content_clears_the_rounded_corners(self):
        from ui_surfaces import RoundedPanel
        view = self._view_requiring_input_monitoring()
        view.show_page("Metrics"); settle_settings_window(view)
        panels = {row.master.master for row in view.settings_rows}
        panels |= {w for w in self._descendants(view.metrics_page)
                   if isinstance(w, RoundedPanel) and w.master is view.metrics_page}
        self.assertEqual(len(panels), 5)
        left, top, right, bottom = RoundedPanel.face_insets(view.PANEL_RADIUS)
        for panel in panels:
            content = panel.content
            with self.subTest(panel=str(panel)):
                self.assertEqual((content.winfo_x(), content.winfo_y()), (left, top))
                self.assertGreaterEqual(panel.winfo_width() - content.winfo_x() - content.winfo_width(), right)
                self.assertGreaterEqual(panel.winfo_height() - content.winfo_y() - content.winfo_height(),
                                        bottom)

    def test_settings_rows_are_44px_with_dividers_between_them(self):
        view = self._view(Mock())
        rows = view.settings_rows
        self.assertEqual(len(rows), 8)
        for row in rows:
            # The first and last rows absorb the panel's inner gap, so each
            # reads as a 44px cell between the border and its dividers.
            top, bottom = view._row_cell_gaps(row)
            self.assertEqual(row.winfo_height() + top + bottom, round(44 * view._ui_scale()), row)
        for select in (view.cat_style_menu, view.placement_control):
            self.assertEqual(select.winfo_width(), round(190 * view._ui_scale()))
        for scale in (view.size_scale, view.hold_scale, view.sound_volume_scale):
            self.assertEqual(scale.winfo_width(), round(150 * view._ui_scale()))
        # One hairline between neighbouring rows, none above a panel's first row.
        for panel in {row.master for row in rows}:
            children = panel.winfo_children()
            self.assertIn(children[0], rows)
            dividers = [child for child in children if child not in rows]
            self.assertEqual(len(dividers), len(children) // 2)
            self.assertTrue(all(int(d.cget("height")) == 1 for d in dividers))

    def test_input_monitoring_row_states(self):
        view = self._view_requiring_input_monitoring()
        view.set_input_monitoring_status(False)
        self.root.update()
        self.assertEqual(view.input_monitoring_button.cget("text"), "Set Up…")
        self.assertEqual(view.input_monitoring_hint.cget("text"),
                         "Your cat needs this to notice your typing.")
        self.assertTrue(view.input_monitoring_button.winfo_ismapped())
        self.assertTrue(view.input_monitoring_hint.winfo_ismapped())
        self.assertFalse(view.input_monitoring_badge.winfo_ismapped())
        view.set_input_monitoring_status(False, request_attempted=True)
        self.assertEqual(view.input_monitoring_button.cget("text"), "Show Setup Steps")
        self.assertEqual(view.input_monitoring_hint.cget("text"),
                         "Switch on Cat Type in System Settings.")
        view.set_input_monitoring_status(True)
        self.root.update()
        self.assertFalse(view.input_monitoring_button.winfo_ismapped())
        self.assertFalse(view.input_monitoring_hint.winfo_ismapped())
        self.assertTrue(view.input_monitoring_badge.winfo_ismapped())
        self.assertEqual(view.input_monitoring_badge.cget("text"), "On")
        # Granted, the row still reads as a 44px cell like its neighbours.
        self.assertEqual(view.input_monitoring_row.winfo_height() + view.PANEL_BOTTOM_GAP,
                         round(44 * view._ui_scale()))
        view.set_input_monitoring_status(False)
        self.root.update()
        self.assertTrue(view.input_monitoring_button.winfo_ismapped())
        self.assertFalse(view.input_monitoring_badge.winfo_ismapped())

    def test_every_page_fits_without_scrolling_at_default_size(self):
        def assert_fits(view):
            self.assertEqual((view.window.winfo_width(), view.window.winfo_height()), (720, 600))
            bbox = view.scroll_canvas.bbox("all")
            self.assertLessEqual(bbox[3] - bbox[1], view.scroll_canvas.winfo_height() + 1)
            self.assertFalse(view.scrollbar.winfo_ismapped())

        view = self._view(Mock())
        for page in SettingsWindow.PAGE_LABELS:
            with self.subTest(page=page):
                view.show_page(page); settle_settings_window(view)
                assert_fits(view)
        # The Input Monitoring row is only built on macOS; force it on so the
        # Settings page is held to fit with it in each of its states.
        for granted, attempted in ((False, False), (False, True), (True, False)):
            with self.subTest(page="Settings", input_monitoring_granted=granted,
                              request_attempted=attempted):
                im_view = self._view_requiring_input_monitoring()
                im_view.set_input_monitoring_status(granted, request_attempted=attempted)
                im_view.show_page("Settings"); settle_settings_window(im_view)
                if not granted:
                    # The hint never wraps: one line that fits its column, so
                    # a font that runs wide fails here rather than as overflow.
                    hint = im_view.input_monitoring_hint
                    self.assertEqual(hint.winfo_reqheight(),
                                     im_view.fonts["small"].metrics("linespace"))
                    self.assertLessEqual(hint.winfo_reqwidth(), hint.master.winfo_width())
                assert_fits(im_view)

    def test_content_changes_after_startup_scroll_instead_of_growing_the_window(self):
        view = self._view_requiring_input_monitoring()
        self.assertEqual((view.window.winfo_width(), view.window.winfo_height()), (720, 600))
        view.set_input_monitoring_status(False, request_attempted=True)
        tk.Frame(view.columns, height=300, background=view.BACKGROUND).pack(fill="x")
        settle_settings_window(view)
        self.assertEqual((view.window.winfo_width(), view.window.winfo_height()), (720, 600))
        self.assertTrue(view.scrollbar.winfo_ismapped())

    def test_opening_on_wardrobe_then_visiting_settings_never_moves_or_grows_the_window(self):
        # cat_type opens straight onto Wardrobe when there are unseen unlocks.
        view = SettingsWindow(self.root, AppSettings(), Mock())
        view.show_page("Wardrobe")
        settle_settings_window(view)
        view.window.geometry("+37+41")
        settle_settings_window(view)
        moved = (view.window.winfo_x(), view.window.winfo_y())
        view.show_page("Settings")
        settle_settings_window(view, passes=12)
        self.assertTrue(view._settings_built)
        self.assertEqual((view.window.winfo_x(), view.window.winfo_y()), moved)
        self.assertEqual((view.window.winfo_width(), view.window.winfo_height()), (720, 600))

    def test_footer_is_a_ruled_strip_that_the_rail_divider_meets(self):
        view = self._view(Mock())
        rule = view.footer_rule
        self.assertEqual((rule.winfo_height(), rule.cget("background")), (1, view.BORDER))
        self.assertEqual(rule.winfo_width(), view.body.winfo_width())
        # The rail and its divider run down to the rule, with no gap.
        self.assertEqual(view.page_switcher.winfo_rooty() + view.page_switcher.winfo_height(),
                         rule.winfo_rooty())
        strip = view.body.winfo_rooty() + view.body.winfo_height() - rule.winfo_rooty()
        self.assertEqual(strip, view.footer.winfo_reqheight() + sum(view.FOOTER_VERTICAL_PADDING)
                         + view.FOOTER_RULE_HEIGHT)

    def test_input_monitoring_button_requests_permission(self):
        request = Mock()
        view = self._view(Mock(), requires_input_monitoring=True,
                          on_request_input_monitoring=request)
        view.input_monitoring_button.invoke()
        request.assert_called_once_with()

    def test_input_monitoring_row_is_absent_when_not_required(self):
        view = self._view(Mock())
        self.assertFalse(hasattr(view, "input_monitoring_button"))
        self.assertEqual(len(view.settings_rows), 8)

    def test_privacy_text_lives_in_the_input_monitoring_tooltip(self):
        from settings_window import InfoTip
        view = self._view_requiring_input_monitoring()
        for name in ("privacy_details_button", "privacy_explanation", "_toggle_privacy_details"):
            self.assertFalse(hasattr(view, name), name)
        tips = [w.text for w in self._descendants(view.columns) if isinstance(w, InfoTip)]
        self.assertTrue(any(tip.startswith("Privacy: Cat Type observes key-press events")
                            for tip in tips))

    def test_rows_carry_their_descriptions_as_tooltips(self):
        from settings_window import InfoTip
        view = self._view(Mock())
        tips = [w.text for w in self._descendants(view.columns) if isinstance(w, InfoTip)]
        self.assertIn("Blinks, stomps, and item effects like dragon fire.", tips)
        self.assertIn("Keep the companion visible as you work.", tips)
        self.assertEqual(len(tips), 8)

    def test_info_tip_shows_after_hover_delay_and_hides_on_leave(self):
        from settings_window import InfoTip
        view = self._view(Mock())
        tip = next(w for w in self._descendants(view.columns) if isinstance(w, InfoTip))
        with patch.object(tip, "after", return_value="tip-1") as after:
            tip.event_generate("<Enter>")
            after.assert_called_once()
            self.assertEqual(after.call_args.args[0], 400)
            after.call_args.args[1]()
        self.assertIsNotNone(tip.popup)
        self.assertTrue(tip.popup.winfo_exists())
        tip.event_generate("<Leave>")
        self.assertIsNone(tip.popup)

    def _first_tip(self, view):
        from settings_window import InfoTip
        return next(w for w in self._descendants(view.columns) if isinstance(w, InfoTip))

    def _popup_origin(self, tip):
        self.root.update_idletasks()
        geometry = tip.popup.wm_geometry()
        x, y = (int(v) for v in __import__("re").findall(r"[+-]-?\d+", geometry)[-2:])
        return x, y

    def test_info_tip_stays_on_the_monitor_holding_its_icon(self):
        import settings_window
        view = self._view(Mock())
        tip = self._first_tip(view)
        # A secondary monitor left of the primary (negative x), and one far right.
        for area, icon in (((-1920, -200, 0, 880), (-300, 100)),
                           ((3440, -470, 4520, 1450), (4400, 1400))):
            with self.subTest(area=area), \
                    patch.object(settings_window, "work_area_at", return_value=area) as lookup, \
                    patch.object(tip, "winfo_rootx", return_value=icon[0]), \
                    patch.object(tip, "winfo_rooty", return_value=icon[1]):
                tip._show()
                lookup.assert_called_once_with(tip, icon[0], icon[1])
                x, y = self._popup_origin(tip)
                width, height = tip.popup.winfo_reqwidth(), tip.popup.winfo_reqheight()
                left, top, right, bottom = area
                self.assertGreaterEqual(x, left)
                self.assertLessEqual(x + width, right)
                self.assertGreaterEqual(y, top)
                self.assertLessEqual(y + height, bottom)
                self.assertLess(abs(x - icon[0]), width + 16)
                self.assertLess(abs(y - icon[1]), height + 40)
                tip._hide()

    def test_info_tip_work_area_falls_back_to_the_virtual_root(self):
        import settings_window
        tip = self._first_tip(self._view(Mock()))
        with patch.dict(sys.modules, {"cat_type": None}), \
                patch.object(tip, "winfo_vrootx", return_value=-1920), \
                patch.object(tip, "winfo_vrooty", return_value=-470), \
                patch.object(tip, "winfo_vrootwidth", return_value=6440), \
                patch.object(tip, "winfo_vrootheight", return_value=1920):
            self.assertEqual(settings_window.work_area_at(tip, -500, 100),
                             (-1920, -470, 4520, 1450))

    def test_info_tip_does_not_show_while_unmapped(self):
        tip = self._first_tip(self._view(Mock()))
        with patch.object(tip, "winfo_ismapped", return_value=False):
            tip._show()
        self.assertIsNone(tip.popup)

    def test_select_box_menu_entry_changes_and_saves_the_setting(self):
        on_save = Mock()
        view = self._view(on_save)
        menus = []
        # Record the real menu instead of letting tk_popup block on it.
        with patch.object(tk.Menu, "tk_popup", autospec=True,
                          side_effect=lambda menu, *_args: menus.append(menu)):
            view.cat_style_menu.event_generate("<ButtonRelease-1>")
            self.root.update()
        menu = menus[-1]
        labels = [menu.entrycget(i, "label") for i in range(menu.index("end") + 1)]
        self.assertEqual(labels, list(view.cat_style_menu.cget("values")))
        menu.invoke(labels.index("Allie"))
        self.root.update()
        self.assertEqual(view.cat_style.get(), "Allie")
        self.assertEqual(view.cat_style_menu.cget("text"), "Allie")
        self.assertEqual(on_save.call_args.args[0].cat_style, "black-white")

    def test_select_box_reuses_one_menu_across_opens(self):
        view = self._view(Mock())
        menus = []
        with patch.object(tk.Menu, "tk_popup", autospec=True,
                          side_effect=lambda menu, *_args: menus.append(menu)):
            for _ in range(3):
                view.cat_style_menu.open_menu()
        self.assertEqual(len(menus), 3)
        self.assertEqual(len({str(menu) for menu in menus}), 1)
        children = [w for w in view.cat_style_menu.winfo_children() if isinstance(w, tk.Menu)]
        self.assertEqual(len(children), 1)

    def test_settings_has_no_keystroke_counter(self):
        view = self._view(Mock())
        texts = [str(w.cget("text")) for w in self._descendants(view.columns)
                 if isinstance(w, tk.Label)]
        self.assertNotIn("All-time keystrokes", texts)
        self.assertNotIn(view.keystroke_count_text.get(), texts)

    def test_metrics_layout(self):
        view = SettingsWindow(self.root, AppSettings(), Mock()); view.show_page("Metrics"); settle_settings_window(view)
        self.assertEqual(view.metrics_section_titles, ["KEYSTROKES", "ACTIVITY"])
        self.assertEqual(set(view.metrics_stat_labels), {"Today", "Last 7 days", "All time"})
        rows = {w.winfo_y() for w in view.metrics_toolbar.winfo_children() if w.winfo_ismapped()}
        self.assertEqual(len({y // 10 for y in rows}), 1)  # one row

    def test_metrics_stats_share_one_panel_side_by_side(self):
        view = self._view(Mock())
        view.show_page("Metrics")
        settle_settings_window(view)
        values = view.metrics_stat_labels
        self.assertEqual(str(values["Today"].cget("textvariable")), str(view.metrics_today_text))
        self.assertEqual(str(values["Last 7 days"].cget("textvariable")), str(view.metrics_week_text))
        self.assertEqual(str(values["All time"].cget("textvariable")), str(view.metrics_total_text))
        # One panel: every stat sits in the same row of the KEYSTROKES panel.
        cells = [label.master for label in values.values()]
        self.assertEqual(len({cell.master for cell in cells}), 1)
        self.assertEqual(len({cell.winfo_rooty() for cell in cells}), 1)
        xs = [cell.winfo_rootx() for cell in cells]
        self.assertEqual(xs, sorted(xs))
        # 1px dividers between neighbouring stats.
        dividers = view.metrics_stat_dividers
        self.assertEqual(len(dividers), 2)
        for divider in dividers:
            self.assertTrue(divider.winfo_ismapped())
            self.assertEqual(divider.winfo_width(), 1)
        for value in values.values():
            self.assertEqual(str(value.cget("font")), str(view.fonts["stat"]))
        # 24px at 100%, in the semibold display face the other headings use.
        self.assertEqual(view.fonts["stat"].cget("size"), 18)

    def test_metrics_toolbar_has_glyph_navigation_and_segmented_controls(self):
        view = self._view(Mock())
        view.show_page("Metrics")
        settle_settings_window(view)
        self.assertEqual(view.metrics_previous_button.cget("text"), "‹")
        self.assertEqual(view.metrics_next_button.cget("text"), "›")
        self.assertEqual(str(view.metrics_next_button.cget("state")), "disabled")
        self.assertFalse(hasattr(view, "metrics_range_label"))
        self.assertFalse(hasattr(view, "metrics_view_label"))
        self.assertFalse(hasattr(view, "_reflow_metrics_navigation"))
        toolbar = view.metrics_toolbar
        for widget in (*view.metrics_range_buttons.values(), *view.metrics_view_buttons.values(),
                       view.metrics_previous_button, view.metrics_interval_label,
                       view.metrics_next_button):
            ancestor = widget
            while ancestor is not None and ancestor is not toolbar:
                ancestor = ancestor.master
            self.assertIs(ancestor, toolbar, widget)
        # The date range sits at the right edge; nothing wraps.
        self.assertEqual(int(str(view.metrics_interval_label.cget("wraplength"))), 0)
        right = toolbar.winfo_rootx() + toolbar.winfo_width()
        edge = view.metrics_next_button.winfo_rootx() + view.metrics_next_button.winfo_width()
        self.assertLessEqual(right - edge, 16)
        self.assertEqual(toolbar.winfo_height(), round(44 * view._ui_scale()))
        view.metrics_previous_button.invoke()
        self.assertEqual(view.metrics_period_offset, -1)
        self.assertEqual(str(view.metrics_next_button.cget("state")), "normal")
        view.metrics_next_button.invoke()
        self.assertEqual(view.metrics_period_offset, 0)

    def test_metrics_page_fits_720x600_without_scrolling(self):
        view = self._view(Mock())
        today = datetime.now().astimezone().date()
        daily = {(today - timedelta(days=i)).isoformat(): 1_234_567 for i in range(60)}
        view.update_usage_metrics(UsageMetrics(total_keystrokes=987_654_321, daily=daily))
        view.show_page("Metrics")
        for days in (1, 7, 30):
            view.metrics_range_buttons[days].invoke()
            view.metrics_previous_button.invoke()
            settle_settings_window(view)
            with self.subTest(days=days):
                self.assertEqual((view.window.winfo_width(), view.window.winfo_height()), (720, 600))
                self.assertLessEqual(view.scroll_content.winfo_reqheight(),
                                     view.scroll_canvas.winfo_height())
                self.assertFalse(view.scrollbar.winfo_ismapped())
                rows = {w.winfo_y() // 10 for w in view.metrics_toolbar.winfo_children()
                        if w.winfo_ismapped()}
                if WINDOWS_FONTS:
                    self.assertEqual(len(rows), 1)
            view.metrics_next_button.invoke()


    def _metrics_at(self, percent):
        """A Metrics page at ``percent`` text scaling in a fresh 720x600 window."""
        root = tk.Tk()
        root.withdraw()
        # Tk scaling leaks between interpreters here; put both back afterwards.
        restore = [(interp, float(interp.tk.call("tk", "scaling"))) for interp in (self.root, root)]
        self.addCleanup(root.destroy)
        root.tk.call("tk", "scaling", percent / 100 * 96 / 72)
        view = SettingsWindow(root, AppSettings(), Mock())
        self.addCleanup(view.close)
        self.addCleanup(lambda: [interp.tk.call("tk", "scaling", value) for interp, value in restore])
        today = datetime.now().astimezone().date()
        daily = {(today - timedelta(days=i)).isoformat(): 1_234_567 for i in range(60)}
        view.update_usage_metrics(UsageMetrics(total_keystrokes=987_654_321, daily=daily))
        view.show_page("Metrics")
        view.window.geometry("720x600")
        settle_settings_window(view)
        return view

    @staticmethod
    def _toolbar_rows(view):
        groups = (view.metrics_range_control, view.metrics_view_control, view.metrics_period)
        return len({group.winfo_y() // 10 for group in groups if group.winfo_ismapped()})

    def test_metrics_fit_720x600_at_larger_text_sizes(self):
        for percent, most_rows in ((112.5, 1), (125, 2)):
            view = self._metrics_at(percent)
            for days in (1, 7, 30):
                view.metrics_range_buttons[days].invoke()
                view.metrics_previous_button.invoke()
                settle_settings_window(view)
                with self.subTest(percent=percent, days=days):
                    self.assertEqual((view.window.winfo_width(), view.window.winfo_height()),
                                     (720, 600))
                    if WINDOWS_FONTS:
                        self.assertLessEqual(self._toolbar_rows(view), most_rows)
                    # Nothing on the toolbar is squeezed or pushed past its edge.
                    toolbar = view.metrics_toolbar
                    for group in (view.metrics_range_control, view.metrics_view_control,
                                  view.metrics_period):
                        self.assertGreaterEqual(group.winfo_width(), group.winfo_reqwidth())
                        self.assertLessEqual(group.winfo_x() + group.winfo_width(),
                                             toolbar.winfo_width())
                    self.assertFalse(view.scrollbar.winfo_ismapped())
                    self.assertLessEqual(view.scroll_content.winfo_reqheight(),
                                         view.scroll_canvas.winfo_height())
                    # The totals stay side by side.
                    cells = view.metrics_stat_cells
                    self.assertEqual(len({cell.winfo_rooty() for cell in cells}), 1)
                view.metrics_next_button.invoke()

    def test_metrics_toolbar_uses_two_rows_before_three(self):
        view = self._view(Mock())
        view.show_page("Metrics")
        settle_settings_window(view)
        toolbar = view.metrics_toolbar
        segments = (view.metrics_range_control.winfo_reqwidth()
                    + view.metrics_view_control.winfo_reqwidth())
        for width, layout in ((segments + 40, "two"), (segments - 40, "stack")):
            with self.subTest(width=width), patch.object(toolbar, "winfo_width", return_value=width):
                view._layout_metrics_toolbar()
                self.assertEqual(view._metrics_toolbar_layout[0], layout)
        with patch.object(toolbar, "winfo_width", return_value=segments + 40):
            view._layout_metrics_toolbar()
            self.root.update_idletasks()
            range_y = view.metrics_range_control.winfo_y()
            self.assertEqual(view.metrics_view_control.winfo_y(), range_y)
            self.assertGreater(view.metrics_period.winfo_y(), range_y)
            self.assertEqual(view.metrics_period.pack_info()["anchor"], "e")

    def test_metrics_segments_are_rounded_with_a_palette_focus_ring(self):
        from ui_surfaces import RoundedPanel
        view = self._view(Mock())
        view.show_page("Metrics")
        settle_settings_window(view)
        for control in (view.metrics_range_control, view.metrics_view_control):
            self.assertIsInstance(control, RoundedPanel)
            self.assertEqual(control._radius, view._scaled(8))
            self.assertEqual(control._border, view.BORDER)
            # The panel hugs its segments rather than Tk's default canvas width.
            self.assertEqual(control.winfo_width(),
                             control.content.winfo_reqwidth()
                             + control._insets[0] + control._insets[2])
        button = view.metrics_range_buttons[1]
        self.assertEqual(int(button.cget("highlightthickness")), 1)
        self.assertEqual(str(button.cget("highlightcolor")), view.FOCUS)
        width = button.winfo_reqwidth()
        button.focus_force()
        button.event_generate("<FocusIn>")
        self.root.update()
        self.assertEqual(str(button.cget("relief")), "flat")
        self.assertEqual(button.winfo_reqwidth(), width)
        # Unfocused, the ring takes its segment's own fill and disappears.
        selected = view.metrics_range_buttons[view.metrics_range_days.get()]
        self.assertEqual(str(selected.cget("highlightbackground")), view.ACCENT)
        self.assertEqual(str(button.cget("highlightbackground")), view.CARD)


    def test_metrics_segments_leave_their_rounded_outline_uncovered(self):
        from PIL import ImageColor
        for percent in (100, 125):
            view = self._metrics_at(percent)
            for control in (view.metrics_range_control, view.metrics_view_control):
                width, height = control.winfo_width(), control.winfo_height()
                face = control._shelf_surface(width, height)
                content = control.content
                left, top = content.winfo_x(), content.winfo_y()
                right, bottom = left + content.winfo_width(), top + content.winfo_height()
                fill = ImageColor.getrgb(view.CARD)

                def first_edge(steps):
                    """Walk out from the centre; the first non-fill pixel is the hairline."""
                    return next(i for i, (x, y) in steps if face.getpixel((x, y)) != fill)

                cx, cy = width // 2, height // 2
                outline_top = first_edge((y, (cx, y)) for y in range(cy, -1, -1))
                outline_bottom = first_edge((y, (cx, y)) for y in range(cy, height))
                outline_left = first_edge((x, (x, cy)) for x in range(cx, -1, -1))
                outline_right = first_edge((x, (x, cy)) for x in range(cx, width))
                with self.subTest(percent=percent, control=control):
                    # The hairline is drawn around the content, never under it.
                    self.assertLess(outline_top, top)
                    self.assertGreaterEqual(outline_bottom, bottom)
                    self.assertLess(outline_left, left)
                    self.assertGreaterEqual(outline_right, right)
                    # Each content corner sits on the face's fill, inside the arcs:
                    # at most a faint antialias fringe, nowhere near the hairline.
                    hairline = sum(abs(a - b) for a, b in zip(face.getpixel((cx, outline_bottom)), fill))
                    self.assertGreater(hairline, 20)
                    for x, y in ((left, top), (right - 1, top),
                                 (left, bottom - 1), (right - 1, bottom - 1)):
                        tint = sum(abs(a - b) for a, b in zip(face.getpixel((x, y)), fill))
                        self.assertLessEqual(tint, 6, (x, y))


    def test_two_line_tooltip_fits_the_chart_at_its_floor_height(self):
        for percent in (100, 125):
            view = self._metrics_at(percent)
            canvas = view.metrics_chart
            floor = max(180, view.fonts["small"].metrics("linespace") * 8)
            canvas.configure(height=floor)
            settle_settings_window(view)
            for index in (0, len(view._metrics_positions) - 1):
                view._show_metrics_inspection(index)
                text = canvas.find_withtag("metric-tooltip-text")[0]
                with self.subTest(percent=percent, index=index):
                    self.assertEqual(int(canvas.cget("height")), floor)
                    self.assertGreaterEqual(canvas.itemcget(text, "text").count("\n"), 1)
                    for tag in ("metric-tooltip", "metric-tooltip-text"):
                        for item in canvas.find_withtag(tag):
                            x0, y0, x1, y1 = canvas.bbox(item)
                            self.assertGreaterEqual(y0, 0)
                            self.assertLessEqual(y1, canvas.winfo_height())
                            self.assertGreaterEqual(x0, 0)
                            self.assertLessEqual(x1, canvas.winfo_width())


class SettingsWindowUpdateCardTests(unittest.TestCase):
    def test_preview_error_visibility_changes_release_scrollbar_latch(self):
        view = SettingsWindow.__new__(SettingsWindow)
        view._preview_errors = {("white", "idle")}
        view.preview_error_text = Mock()
        view.preview_error_surface = Mock()
        view._invalidate_scrollbar_reflow = Mock()
        view.preview_error_surface.winfo_manager.return_value = ""
        view._refresh_preview_error()
        view._invalidate_scrollbar_reflow.assert_called_once_with()
        view._invalidate_scrollbar_reflow.reset_mock()
        view.preview_error_surface.winfo_manager.return_value = "grid"
        view._refresh_preview_error()
        view._invalidate_scrollbar_reflow.assert_not_called()
        view._preview_errors.clear()
        view._refresh_preview_error()
        view._invalidate_scrollbar_reflow.assert_called_once_with()


class SettingsWindowTkLayoutTests(unittest.TestCase):
    def setUp(self) -> None:
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk display is unavailable: {error}")
        self.root.withdraw()
        # Legacy layout cases inspect fully hydrated controls. Startup construction
        # and lazy destination reuse are exercised separately.
        original_init = SettingsWindow.__init__
        def hydrated_init(view, *args, **kwargs):
            original_init(view, *args, **kwargs)
            settle_settings_window(view)
            view._ensure_page("Metrics")
        hydration = patch.object(SettingsWindow, "__init__", hydrated_init)
        hydration.start()
        self.addCleanup(hydration.stop)
        self._tk_scaling = float(self.root.tk.call("tk", "scaling"))
        def destroy_root():
            # Save-failure tests intentionally leave the window open; stop its
            # timers before destroying the test interpreter unconditionally.
            for callback in self.root.tk.call("after", "info"):
                self.root.tk.call("after", "cancel", callback)
            self.root.destroy()
        self.addCleanup(destroy_root)
        self.on_save = Mock()
        self.on_check_for_updates = Mock()
        self.on_open_release_page = Mock()
        self.settings_window = SettingsWindow(
            self.root,
            AppSettings(),
            self.on_save,
            keystroke_count=1_234,
            on_check_for_updates=self.on_check_for_updates,
            on_open_release_page=self.on_open_release_page,
            update_status="Ready to check.",
        )
        self.addCleanup(self.settings_window.close)

    def tearDown(self) -> None:
        try:
            self.root.tk.call("tk", "scaling", self._tk_scaling)
        except tk.TclError:
            pass

    @staticmethod
    def _widget_texts(widget: tk.Misc) -> set[str]:
        texts: set[str] = set()
        for child in widget.winfo_children():
            try:
                textvariable = (
                    child.cget("textvariable")
                    if "textvariable" in child.keys()
                    else ""
                )
                text = (
                    child.getvar(textvariable)
                    if textvariable
                    else child.cget("text")
                )
            except tk.TclError:
                text = ""
            if text:
                texts.add(str(text))
            texts.update(SettingsWindowTkLayoutTests._widget_texts(child))
        return texts

    def test_native_chrome_survives_initial_tk_wrapper_recreation(self):
        import sys
        if sys.platform != "win32":
            self.skipTest("Windows native wrapper")
        view = self.settings_window
        chrome = view._window_chrome
        self.assertIsNotNone(chrome.hwnd)
        self.assertEqual(chrome.hwnd, chrome.user.GetParent(view.window.winfo_id()))
        chrome.minimize()
        view.window.update()
        self.assertTrue(chrome.user.IsIconic(chrome.hwnd))
        view.show()
        view.window.update()
        self.assertFalse(chrome.user.IsIconic(chrome.hwnd))
        view._toggle_maximize()
        view.window.update()
        self.assertTrue(chrome.is_maximized())
        self.assertEqual(view.title_bar.controls[1].cget("text"), "Restore")
        view._toggle_maximize()
        view.window.update()
        self.assertFalse(chrome.is_maximized())

    def test_themed_scrollbar_colors_and_overflow_access(self):
        from tkinter import ttk
        view = self.settings_window
        style = ttk.Style(view.window)
        # A quiet neutral thumb leaves Butter Sun for active states.
        self.assertEqual(style.lookup(view.scrollbar_style, "background"), view.SCROLL_THUMB)
        self.assertEqual(style.lookup(view.scrollbar_style, "background", ("pressed",)), view.INK)
        self.assertEqual(style.lookup(view.scrollbar_style, "troughcolor"), view.BACKGROUND)
        self.assertEqual(str(view.scrollbar.cget("takefocus")), "1")
        view.window.geometry("700x480")
        view.window.update()
        view._sync_scrollbar_visibility()
        view.window.update_idletasks()
        self.assertTrue(view.scrollbar.winfo_ismapped())
        view.scrollbar.focus_force()
        self.assertEqual(view.window.focus_get(), view.scrollbar)

    def test_scrollbar_tracks_nested_growth_before_canvas_bbox_updates(self):
        shell = tk.Toplevel(self.root)
        self.addCleanup(shell.destroy)
        shell.geometry("400x300")
        view = SettingsWindow.__new__(SettingsWindow)
        view.scrollbar = tk.Scrollbar(shell)
        view.scrollbar.pack(side="right", fill="y")
        view.scroll_canvas = tk.Canvas(shell, highlightthickness=0)
        view.scroll_canvas.pack(side="left", fill="both", expand=True)
        view.scroll_content = tk.Frame(view.scroll_canvas)
        view.scroll_canvas.create_window((0, 0), anchor="nw", window=view.scroll_content)
        shelf = tk.Frame(view.scroll_content, width=100, height=100)
        shelf.pack()
        shell.update()
        view._sync_scrollbar_visibility()
        shell.update()
        self.assertFalse(view.scrollbar.winfo_ismapped())

        shelf.configure(height=500)
        view._invalidate_scrollbar_reflow()
        self.assertLess(view.scroll_canvas.bbox("all")[3], view.scroll_canvas.winfo_height())
        view._sync_scrollbar_visibility()
        shell.update()
        self.assertTrue(view.scrollbar.winfo_ismapped())

        shelf.configure(height=100)
        view._invalidate_scrollbar_reflow()
        shell.update()
        view._sync_scrollbar_visibility()
        shell.update()
        self.assertFalse(view.scrollbar.winfo_ismapped())

    def test_scrollbar_reflow_cycle_latches_and_releases_for_real_changes(self):
        import _tkinter
        shell = tk.Toplevel(self.root)
        self.addCleanup(shell.destroy)
        shell.geometry("400x200")
        view = SettingsWindow.__new__(SettingsWindow)
        view.window = shell
        view.scrollbar = tk.Scrollbar(shell)
        view.scrollbar.pack(side="right", fill="y")
        view.scroll_canvas = tk.Canvas(shell, highlightthickness=0)
        view.scroll_canvas.pack(side="left", fill="both", expand=True)
        view.scroll_content = tk.Frame(view.scroll_canvas)
        content_id = view.scroll_canvas.create_window((0, 0), anchor="nw", window=view.scroll_content)
        responsive = tk.Frame(view.scroll_content, width=100, height=50)
        responsive.pack_propagate(False)
        responsive.pack()
        label = tk.Label(responsive, text="Responsive content\nMore details")
        label.pack()
        shell.update()
        expanded = True

        def reflow(event):
            view.scroll_canvas.itemconfigure(content_id, width=event.width)
            responsive.configure(height=300 if expanded and event.width >= 395 else 50)
            view._sync_scrollbar_visibility()

        view.scroll_canvas.bind("<Configure>", reflow)
        view.scroll_content.bind("<Configure>", lambda event: view._sync_scrollbar_visibility())

        def settle():
            for _ in range(1000):
                if not shell.tk.dooneevent(_tkinter.ALL_EVENTS | _tkinter.DONT_WAIT):
                    return
            self.fail("Scrollbar visibility did not settle after responsive reflow")

        view._sync_scrollbar_visibility()
        settle()
        self.assertTrue(view.scrollbar.winfo_ismapped())

        shell.geometry("400x400")
        settle()
        self.assertFalse(view.scrollbar.winfo_ismapped())
        shell.geometry("400x200")
        settle()
        self.assertTrue(view.scrollbar.winfo_ismapped())
        shell.geometry("380x200")
        settle()
        self.assertFalse(view.scrollbar.winfo_ismapped())
        shell.geometry("400x200")
        settle()
        self.assertTrue(view.scrollbar.winfo_ismapped())

        expanded = False
        view._invalidate_scrollbar_reflow()
        label.configure(text="Short content")
        responsive.configure(height=50)
        settle()
        self.assertFalse(view.scrollbar.winfo_ismapped())

        expanded = True
        view._invalidate_scrollbar_reflow()
        label.configure(text="Responsive content\nMore details")
        responsive.configure(height=300)
        settle()
        self.assertTrue(view.scrollbar.winfo_ismapped())
        label.destroy()
        expanded = False
        view._invalidate_scrollbar_reflow()
        responsive.configure(height=50)
        label = tk.Label(responsive, text="Another page")
        label.pack()
        settle()
        self.assertFalse(view.scrollbar.winfo_ismapped())

        label.configure(text="\n".join(["Overflowing content"] * 30))
        view._invalidate_scrollbar_reflow()
        settle()
        self.assertTrue(view.scrollbar.winfo_ismapped())

    def test_scrollbar_keyboard_moves_canvas_and_clamps_at_bounds(self):
        view = self.settings_window
        view.window.geometry("700x480")
        view.window.update()
        # Native fonts can make the settings page shorter than two viewports.
        # Provide enough real content that PageDown cannot already reach End.
        spacer = tk.Frame(
            view.scroll_content, height=view.scroll_canvas.winfo_height() * 4
        )
        columns, rows = view.scroll_content.grid_size()
        spacer.grid(row=rows, column=0, columnspan=max(1, columns))
        view.window.update()
        view.scrollbar.focus_force()
        view.window.update()
        def press(key):
            view.scrollbar.event_generate(f"<KeyPress-{key}>")
            view.window.update()
            return view.scroll_canvas.yview()[0]
        self.assertEqual(press("Home"), 0.0)
        down = press("Down")
        self.assertGreater(down, 0.0)
        self.assertLess(press("Up"), down)
        page = press("Next")
        self.assertGreater(page, down)
        self.assertLess(press("Prior"), page)
        end = press("End")
        self.assertGreater(end, page)
        self.assertEqual(view.scroll_canvas.yview()[1], 1.0)
        self.assertEqual(press("Down"), end)
        self.assertEqual(press("Home"), 0.0)
        self.assertEqual(press("Up"), 0.0)

    def test_native_close_retries_pending_save_and_closes_even_on_failure(self):
        import sys
        if sys.platform != "win32":
            self.skipTest("Windows system close command")
        view = self.settings_window
        view.size_percent.set(view.size_percent.get() + 1)
        self.on_save.side_effect = OSError("test save failure")
        chrome = view._window_chrome
        with patch("sys.stderr") as err:
            chrome.user.SendMessageW(chrome.hwnd, 0x112, 0xF060, 0)
            self.root.update()
        self.assertTrue(err.write.called)
        self.assertGreaterEqual(self.on_save.call_count, 1)
        self.assertFalse(view.window.winfo_exists())

    def test_metrics_keeps_summary_and_chart_in_one_activity_shelf(self) -> None:
        self.settings_window.active_page.set("Metrics")
        self.settings_window._switch_page()
        self.settings_window.window.update()
        self.assertEqual(len(self.settings_window.metrics_stat_cells), 3)
        self.assertTrue(self.settings_window.metrics_chart.winfo_ismapped())
        self.assertIs(self.settings_window.metrics_chart.master,
                      self.settings_window.metrics_activity_content)

    def test_metric_totals_stack_only_when_narrow(self) -> None:
        view = self.settings_window
        view.window.minsize(1, 1)
        view.window.geometry("920x900")
        view.page_buttons["Metrics"].invoke()
        view.window.update()
        cells = view.metrics_stat_cells
        for number in view.metrics_stat_labels.values():
            self.assertEqual(str(number.cget("font")), str(view.fonts["stat"]))
        self.assertEqual([int(cell.grid_info()["column"]) for cell in cells], [0, 2, 4])
        with patch.object(view.metrics_stats, "winfo_width", return_value=160):
            view._reflow_metric_stats()
        self.assertEqual({int(cell.grid_info()["column"]) for cell in cells}, {0})
        self.assertEqual([int(cell.grid_info()["row"]) for cell in cells], [0, 2, 4])
        self.assertEqual({str(d.grid_info()["sticky"]) for d in view.metrics_stat_dividers}, {"ew"})

    def test_navigation_items_carry_icons(self) -> None:
        for label, button in self.settings_window.page_buttons.items():
            self.assertEqual(button._icon, label.lower())
            self.assertEqual(button.cget("text"), label)

    def test_metrics_controls_and_exact_values_fit_narrow_high_dpi_windows(self) -> None:
        metrics_clock = patch("settings_window.datetime", wraps=datetime)
        clock = metrics_clock.start()
        self.addCleanup(metrics_clock.stop)
        clock.now.return_value = datetime(2026, 2, 15, 12).astimezone()
        self.root.tk.call("tk", "scaling", 2.5)
        view = SettingsWindow(self.root, AppSettings(), Mock())
        self.addCleanup(view.close)
        today = clock.now.return_value.date()
        daily = {
            (today - timedelta(days=offset)).isoformat(): (offset + 1) * 777_000_000
            for offset in range(60)
        }
        view.update_usage_metrics(UsageMetrics(total_keystrokes=sum(daily.values()), daily=daily))
        view.page_buttons["Metrics"].invoke()
        view.window.minsize(1, 1)

        def assert_fits(widget: tk.Misc) -> None:
            content = view.metrics_activity_content
            self.assertGreaterEqual(widget.winfo_rootx(), content.winfo_rootx())
            self.assertLessEqual(widget.winfo_rootx() + widget.winfo_reqwidth(),
                                 content.winfo_rootx() + content.winfo_width())
            self.assertGreaterEqual(widget.winfo_width(), widget.winfo_reqwidth())

        for width in (600, 620):
            for _ in range(2):
                view.window.geometry(f"{width}x600")
                view.window.update()
            self.assertEqual(view.window.winfo_width(), width)
            view.metrics_range_buttons[30].invoke()
            view.metrics_view_buttons["columns"].invoke()
            view.metrics_previous_button.invoke()
            view.window.update()
            self.assertIn("2025", view.metrics_interval_text.get())
            self.assertIn("2026", view.metrics_interval_text.get())
            for widget in (
                *view.metrics_stat_labels.values(),
                *view.metrics_range_buttons.values(),
                *view.metrics_view_buttons.values(),
                view.metrics_interval_label,
                view.metrics_previous_button, view.metrics_next_button,
            ):
                with self.subTest(width=width, widget=widget):
                    assert_fits(widget)

            canvas = view.metrics_chart
            self.assertEqual(view._metrics_values[-1], daily[(today - timedelta(days=30)).isoformat()])
            self.assertLessEqual(max(x for x, _y in view._metrics_positions), canvas.winfo_width())
            view._show_metrics_inspection(29)
            tooltip = canvas.find_withtag("metric-tooltip-text")[0]
            self.assertIn(f"{31 * 777_000_000:,} keystrokes", canvas.itemcget(tooltip, "text"))
            for tag in ("metric-tooltip", "metric-tooltip-text", "metric-y-label"):
                for item in canvas.find_withtag(tag):
                    left, top, right, bottom = canvas.bbox(item)
                    with self.subTest(width=width, tag=tag):
                        self.assertGreaterEqual(left, 0)
                        self.assertGreaterEqual(top, 0)
                        self.assertLessEqual(right, canvas.winfo_width())
                        self.assertLessEqual(bottom, canvas.winfo_height())
            x_label_bounds = sorted(
                canvas.bbox(item) for item in canvas.find_withtag("metric-x-label")
            )
            for previous, following in zip(x_label_bounds, x_label_bounds[1:]):
                self.assertLess(previous[2], following[0])
            view.metrics_next_button.invoke()
            self.assertEqual(view.metrics_period_offset, 0)
            self.assertEqual(str(view.metrics_next_button.cget("state")), "disabled")

        view.update_usage_metrics(UsageMetrics(
            total_keystrokes=600_000_000_000,
            daily={day: 10_000_000_000 for day in daily},
        ))
        view.window.update()
        axis_texts = {
            view.metrics_chart.itemcget(item, "text")
            for item in view.metrics_chart.find_withtag("metric-y-label")
        }
        # Full labels are used whenever they fit the gutter. Platforms scale
        # Tk fonts differently, so derive which form each tick must take from
        # the same measured limit instead of assuming Windows font metrics.
        canvas = view.metrics_chart
        axis_font = view.fonts["tiny"]
        gutter_limit = (canvas.winfo_width() - min(14, canvas.winfo_width() // 8)) // 2 - 12
        expected = {"0"}
        for full, compact in (("5,000,000k", "5e9"), ("10,000,000k", "1e10"),
                              ("15,000,000k", "1.5e10")):
            expected.add(compact if axis_font.measure(full) > gutter_limit else full)
        self.assertEqual(axis_texts, expected)

    def test_settings_rows_keep_controls_on_the_right(self) -> None:
        self.settings_window.active_page.set("Settings")
        self.settings_window._switch_page()
        self.settings_window.window.update_idletasks()
        menu = self.settings_window.cat_style_menu
        row = menu.master.master
        label = row._cat_parts[0]
        self.assertGreater(menu.winfo_rootx(), label.winfo_rootx() + label.winfo_width())
        self.assertLessEqual(
            menu.winfo_rootx() + menu.winfo_width(),
            row.winfo_rootx() + row.winfo_width(),
        )

    def test_settings_sliders_align_with_their_labels_at_wide_width(self) -> None:
        self.settings_window.window.geometry("920x800")
        self.settings_window.window.update()

        def descendants(widget):
            for child in widget.winfo_children():
                yield child
                yield from descendants(child)

        widgets = list(descendants(self.settings_window.columns))
        scales = [widget for widget in widgets if isinstance(widget, CatScale)]
        self.assertEqual(len(scales), 3)
        for title, scale in zip(("Cat size", "Hang around", "Play cat sounds"), scales):
            label = next(widget for widget in widgets
                         if isinstance(widget, tk.Label) and widget.cget("text") == title)
            row = label.master.master
            with self.subTest(title=title):
                self.assertGreater(scale.winfo_rootx(), label.winfo_rootx() + label.winfo_width())
                self.assertGreaterEqual(scale.winfo_rooty(), row.winfo_rooty())
                self.assertLessEqual(scale.winfo_rooty() + scale.winfo_height(),
                                     row.winfo_rooty() + row.winfo_height())

    def test_narrow_settings_rows_keep_controls_inside_the_shelf(self) -> None:
        view = self.settings_window
        view.window.minsize(1, 1)
        view.window.geometry("600x600")
        view.window.update()
        controls = (view.cat_style_menu, view.placement_control,
                    view.size_scale, view.hold_scale, view.sound_volume_scale,
                    view.enabled_toggle.switch, view.animations_toggle.switch,
                    view.launch_at_startup_toggle.switch, view.sounds_toggle.switch)
        for control in controls:
            shelf = control
            while not isinstance(shelf.master, RoundedPanel):
                shelf = shelf.master
            with self.subTest(control=control):
                self.assertGreaterEqual(control.winfo_rootx(), shelf.winfo_rootx())
                self.assertLessEqual(control.winfo_rootx() + control.winfo_width(),
                                     shelf.winfo_rootx() + shelf.winfo_width())
                self.assertGreaterEqual(control.winfo_width(), control.winfo_reqwidth())

    def test_scaled_narrow_settings_keep_choices_and_copy_reachable(self) -> None:
        self.root.tk.call("tk", "scaling", 2.5)
        view = SettingsWindow(self.root, AppSettings(), Mock())
        self.addCleanup(view.close)
        view.window.minsize(1, 1)
        view.window.update()

        def descendants(widget):
            for child in widget.winfo_children():
                yield child
                yield from descendants(child)

        for width in (600, 620):
            view.window.geometry(f"{width}x600")
            view.window.update()
            # On Windows the first configure also synchronizes native minimums.
            view.window.geometry(f"{width}x600")
            view.window.update()
            self.assertEqual(view.window.winfo_width(), width)
            # Rows too narrow for label and controls side by side stack them,
            # so every label and control stays whole inside its panel.
            for row in view.settings_rows:
                panel = row.master
                widgets = [child for child in descendants(row)
                           if child.winfo_ismapped() and not isinstance(child, tk.Frame)]
                for widget in widgets:
                    with self.subTest(width=width, widget=widget):
                        self.assertGreaterEqual(widget.winfo_rootx(), panel.winfo_rootx())
                        self.assertLessEqual(widget.winfo_rootx() + widget.winfo_width(),
                                             panel.winfo_rootx() + panel.winfo_width())
                        self.assertGreaterEqual(widget.winfo_width(), widget.winfo_reqwidth())
                        self.assertGreaterEqual(widget.winfo_rooty(), row.winfo_rooty())
                        self.assertLessEqual(widget.winfo_rooty() + widget.winfo_height(),
                                             row.winfo_rooty() + row.winfo_height())
            last = view.sound_volume_scale
            visible = False
            for step in range(41):
                view.scroll_canvas.yview_moveto(step / 40)
                view.window.update()
                top = view.scroll_canvas.winfo_rooty()
                bottom = top + view.scroll_canvas.winfo_height()
                if top <= last.winfo_rooty() and last.winfo_rooty() + last.winfo_height() <= bottom:
                    visible = True
                    break
            self.assertTrue(visible)

            for button in (view.placement_control, view.cat_style_menu):
                with self.subTest(width=width, button=button.cget("text")):
                    text_bounds = button.bbox("all")
                    self.assertGreaterEqual(text_bounds[0], 0)
                    self.assertLessEqual(text_bounds[2], button.winfo_width())

    def test_setting_action_text_fits_its_face_at_default_and_large_scaling(self) -> None:
        def assert_text_fits(button):
            text_item = next(item for item in button.find_all() if button.type(item) == "text")
            left, top, right, bottom = button.bbox(text_item)
            self.assertGreaterEqual(left, 0)
            self.assertGreaterEqual(top, 0)
            self.assertLessEqual(right, button.winfo_width())
            self.assertLessEqual(bottom, button.winfo_height())
            return bottom - top

        view = self.settings_window
        view.window.geometry("920x800")
        view.window.update()
        for placement in ("Above · right", "Above · left", "Below · right", "Below · left"):
            view.placement.set(placement)
            view.window.update()
            with self.subTest(placement=placement, scale="default"):
                height = assert_text_fits(view.placement_control)
                face = tkfont.Font(view.placement_control, font=view.placement_control._font)
                self.assertLessEqual(height, face.metrics("linespace") + 3)

        self.root.tk.call("tk", "scaling", 2.5)
        scaled = SettingsWindow(self.root, AppSettings(), Mock(),
                                on_check_for_updates=Mock(), on_open_release_page=Mock(),
                                requires_input_monitoring=True)
        self.addCleanup(scaled.close)
        scaled.window.minsize(1, 1)
        scaled.window.update()
        for _ in range(2):
            scaled.window.geometry("600x600")
            scaled.window.update()
        for placement in ("Above · right", "Above · left", "Below · right", "Below · left"):
            scaled.placement.set(placement)
            scaled.window.update()
            with self.subTest(placement=placement, scale="large"):
                assert_text_fits(scaled.placement_control)
        for checking in (True, False):
            scaled.set_update_status("Checking for updates…" if checking
                                     else "Cat Type 9.9.9 is available.", checking)
            scaled.window.update()
            links = [scaled.footer_update_link]
            if scaled.footer_release_link.winfo_manager():
                links.append(scaled.footer_release_link)
            self.assertEqual(len(links), 1 if checking else 2)
            for button in links:
                with self.subTest(button=button.cget("text"), checking=checking):
                    assert_text_fits(button)
        for attempted in (False, True):
            scaled.set_input_monitoring_status(False, request_attempted=attempted)
            scaled.window.update()
            with self.subTest(button=scaled.input_monitoring_button.cget("text")):
                assert_text_fits(scaled.input_monitoring_button)
        scaled.set_input_monitoring_status(True)
        scaled.window.update()
        assert_text_fits(scaled.input_monitoring_badge)

    def test_settings_uses_only_functional_copy_and_starts_with_switcher(
        self,
    ) -> None:
        # Wardrobe copy and reward progress are covered in test_wardrobe.py.
        texts = set().union(*(self._widget_texts(widget) for widget in (
            self.settings_window.columns, self.settings_window.metrics_page,
            self.settings_window.footer, self.settings_window.page_switcher,
        )))
        filler_copy = {
            "  YOUR TINY TYPING PAL  ",
            "Make it feel like yours.",
            "Choose your cat, its cozy corner, and how long it stays.",
            "See your typing rhythm.",
            "A private view of when your tiny pal has been busiest.",
            "The important purr-t",
            "Pause anytime without quitting Cat Type.",
            "Your typing pal will be ready and waiting.",
            "Pick a favorite fluff",
            "Tiny bean or big floof",
            "smol",
            "chonky",
            "Settle in, then fade",
            "Keep your typing pal current",
            "Your typing rhythm over time",
            (
                "Only activity counts while Cat Type is enabled are stored — "
                "never key names, text, apps, or window titles."
            ),
            "♡  Only keyboard activity is detected — never what you type.",
        }
        expected_texts = {
            "0",
            "1,234",
            "1.5s",
            "100%",
            "50%",
            "1d",
            "7d",
            "30d",
            "Settings",
            "Metrics",
            "Wardrobe",
            "About",
            "Cat style",
            "Cat size",
            "\u200a".join("COMPANION"),
            "\u200a".join("APPEARANCE"),
            "\u200a".join("TIMING & SOUND"),
            "\u200a".join("KEYSTROKES"),
            "\u200a".join("ACTIVITY"),
            "ⓘ",
            "Above · right",
            "All time",
            "Check for updates",
            "Columns",
            "Favorite spot",
            "Hang around",
            "Last 7 days",
            "Line",
            "Mix it up",
            "›",
            "Open release page",
            "Retry previews",
            "Show my cat while I type",
            "Play cat sounds",
            "Animate my cat",
            "Start Cat Type when I sign in",
            "Today",
            f"· v{APP_VERSION}" + (" · Beta" if IS_BETA_BUILD else ""),
            "‹",
        }

        self.assertTrue(filler_copy.isdisjoint(texts))
        self.assertEqual(texts, expected_texts)
        self.assertIs(
            self.settings_window.scroll_content.winfo_children()[0],
            self.settings_window.page_host,
        )
        self.assertIs(
            self.settings_window.page_switcher.master,
            self.settings_window.scroll_host,
        )
        self.assertFalse(hasattr(self.settings_window, "preview_canvas"))
        self.assertFalse(hasattr(self.settings_window, "hero"))

    def test_companion_studio_shell_puts_preview_in_the_rail(self) -> None:
        rail = self.settings_window.rail_content
        self.assertIs(rail.master, self.settings_window.page_switcher)
        self.assertIs(self.settings_window.rail_preview.master, rail)
        # The cat stage stands alone: no brand title or subtitle under it.
        self.assertFalse(hasattr(self.settings_window, "rail_brand_title"))
        self.assertFalse(hasattr(self.settings_window, "rail_brand_subtitle"))
        self.assertFalse(hasattr(self.settings_window, "companion_header"))

    def test_rail_preview_stays_in_view_while_the_page_scrolls(self) -> None:
        self.settings_window.window.geometry("920x600")
        self.settings_window.window.update()
        preview = self.settings_window.rail_preview
        before = preview.winfo_rooty()
        self.settings_window.scroll_canvas.yview_moveto(1.0)
        self.settings_window.window.update()
        self.assertEqual(preview.winfo_rooty(), before)

    def test_minimum_window_keeps_the_stage_above_every_nav_row(self) -> None:
        view = self.settings_window
        view.window.geometry(f"{view.MIN_WIDTH}x{view.MIN_HEIGHT}")
        view.window.update()
        view.window.update()
        preview = view.rail_preview
        nav = next(iter(view.page_buttons.values())).master
        self.assertGreater(int(nav.grid_info()["row"]), int(preview.grid_info()["row"]))
        self.assertEqual(int(preview.cget("height")), view.RAIL_STAGE_HEIGHT)
        last_tab = view.page_buttons["Wardrobe"]
        self.assertLessEqual(
            last_tab.winfo_rooty() + last_tab.winfo_height(),
            view.scroll_host.winfo_rooty() + view.scroll_host.winfo_height(),
        )

    def test_navigation_pills_share_one_face_width(self) -> None:
        widths = {button._size[0] for button in self.settings_window.page_buttons.values()}
        self.assertEqual(len(widths), 1)
        self.settings_window.window.update_idletasks()
        self.assertLessEqual(
            next(iter(widths)),
            self.settings_window.rail_preview.winfo_width(),
        )

    def test_page_content_starts_in_the_main_host(self) -> None:
        self.settings_window.active_page.set("Settings")
        self.settings_window._switch_page()
        self.settings_window.window.update_idletasks()
        self.assertIs(self.settings_window.columns.master, self.settings_window.page_host)
        self.assertIs(self.settings_window.metrics_page.master, self.settings_window.page_host)

    def test_scaled_opening_grows_to_remove_avoidable_scrolling(self) -> None:
        self.root.tk.call("tk", "scaling", 2.5)
        fitted_window = SettingsWindow(
            self.root,
            AppSettings(),
            Mock(),
        )
        self.addCleanup(fitted_window.close)
        settle_settings_window(fitted_window)

        bounds = fitted_window.scroll_canvas.bbox("all")
        self.assertIsNotNone(bounds)
        assert bounds is not None
        actual_height = fitted_window.window.winfo_height()
        viewport_height = fitted_window.scroll_canvas.winfo_height()
        content_height = bounds[3] - bounds[1]
        non_scroll_height = actual_height - viewport_height
        available_height = (
            fitted_window.window.winfo_screenheight()
            - fitted_window.SCREEN_VERTICAL_MARGIN
        )
        maximum_height = fitted_window.window.maxsize()[1]
        if maximum_height > 0:
            available_height = min(available_height, maximum_height)
        expected_height = min(
            max(
                min(fitted_window.PREFERRED_HEIGHT, available_height),
                content_height + non_scroll_height,
            ),
            available_height,
        )

        self.assertEqual(actual_height, expected_height)
        if content_height > viewport_height:
            self.assertEqual(actual_height, available_height)
            self.assertTrue(fitted_window.scrollbar.winfo_ismapped())
        else:
            self.assertFalse(fitted_window.scrollbar.winfo_ismapped())

    def test_narrow_opening_fits_content_within_available_height(
        self,
    ) -> None:
        self.root.tk.call("tk", "scaling", 1.0)
        with (
            patch.object(SettingsWindow, "PREFERRED_WIDTH", 760),
            patch.object(SettingsWindow, "PREFERRED_HEIGHT", 600),
        ):
            fitted_window = SettingsWindow(
                self.root,
                AppSettings(),
                Mock(),
            )
        self.addCleanup(fitted_window.close)
        fitted_window.window.geometry("760x600")
        fitted_window.window.minsize(
            fitted_window.MIN_WIDTH,
            fitted_window.MIN_HEIGHT,
        )
        fitted_window.window.update()
        fitted_window.window.winfo_screenwidth = lambda: 800
        fitted_window.window.winfo_screenheight = lambda: 800
        fitted_window.window.maxsize = lambda: (5000, 5000)

        fitted_window._center()
        fitted_window.window.update()

        self.assertEqual(fitted_window._layout_mode, "narrow")
        bounds = fitted_window.scroll_canvas.bbox("all")
        self.assertIsNotNone(bounds)
        assert bounds is not None
        actual_height = fitted_window.window.winfo_height()
        viewport_height = fitted_window.scroll_canvas.winfo_height()
        content_height = bounds[3] - bounds[1]
        available_height = 800 - fitted_window.SCREEN_VERTICAL_MARGIN

        self.assertGreaterEqual(actual_height, 600)
        self.assertLessEqual(actual_height, available_height)
        if content_height > viewport_height:
            self.assertTrue(fitted_window.scrollbar.winfo_ismapped())
        else:
            self.assertFalse(fitted_window.scrollbar.winfo_ismapped())

    def test_opening_measures_after_reducing_minimum_for_small_screen(
        self,
    ) -> None:
        self.root.tk.call("tk", "scaling", 1.0)
        with patch.object(SettingsWindow, "PREFERRED_HEIGHT", 600):
            fitted_window = SettingsWindow(
                self.root,
                AppSettings(),
                Mock(),
                update_status="Status " * 100,
            )
        self.addCleanup(fitted_window.close)
        fitted_window.window.geometry("920x600")
        fitted_window.window.minsize(
            fitted_window.MIN_WIDTH,
            fitted_window.MIN_HEIGHT,
        )
        fitted_window.window.update()
        fitted_window.window.winfo_screenwidth = lambda: 660
        fitted_window.window.winfo_screenheight = lambda: 800
        fitted_window.window.maxsize = lambda: (5000, 5000)

        original_fitted_height = SettingsWindow._content_fitted_height
        with patch.object(
            SettingsWindow,
            "_content_fitted_height",
            wraps=original_fitted_height,
        ) as fitted_height:
            fitted_window._center()
        fitted_window.window.update()

        bounds = fitted_window.scroll_canvas.bbox("all")
        self.assertIsNotNone(bounds)
        assert bounds is not None
        self.assertEqual(fitted_window.window.winfo_width(), 620)
        actual_height = fitted_window.window.winfo_height()
        available_height = 800 - fitted_window.SCREEN_VERTICAL_MARGIN
        self.assertGreaterEqual(actual_height, 600)
        self.assertLessEqual(actual_height, available_height)
        self.assertLess(
            fitted_window.window.winfo_width(),
            fitted_window.MIN_WIDTH,
        )
        measured_content_heights = {
            measurement.args[2]
            for measurement in fitted_height.call_args_list
        }
        self.assertIn(
            bounds[3] - bounds[1],
            measured_content_heights,
        )
        # The compact Settings page can now fit outright; the scrollbar
        # shows exactly when the measured content still overflows.
        self.assertEqual(
            bounds[3] - bounds[1] > fitted_window.scroll_canvas.winfo_height(),
            bool(fitted_window.scrollbar.winfo_ismapped()),
        )

    def test_opening_remeasures_after_scrollbar_changes_layout_mode(
        self,
    ) -> None:
        self.root.tk.call("tk", "scaling", 0.5)
        original_center = SettingsWindow._center
        with (
            patch.object(SettingsWindow, "PREFERRED_HEIGHT", 300),
            patch.object(SettingsWindow, "MIN_HEIGHT", 200),
            patch.object(SettingsWindow, "_center"),
        ):
            fitted_window = SettingsWindow(
                self.root,
                AppSettings(),
                Mock(),
            )
            self.addCleanup(fitted_window.close)
            for section in fitted_window.columns.winfo_children():
                section.pack_forget()
            # Give the remeasure pass enough virtual screen height to hide
            # the scrollbar after the content grows; native runner displays
            # otherwise disagree about the available desktop height.
            fitted_window.window.winfo_screenwidth = lambda: 2000
            fitted_window.window.winfo_screenheight = lambda: 2000
            fitted_window.window.maxsize = lambda: (5000, 5000)
            scrollbar_width = fitted_window.scrollbar.winfo_reqwidth()
            opening_width = fitted_window.TWO_COLUMN_BREAKPOINT + scrollbar_width - 1
            fitted_window.window.geometry(f"{opening_width}x300")
            fitted_window.window.update()
            frame_inset = max(
                0,
                fitted_window.window.winfo_width()
                - fitted_window.scroll_canvas.winfo_width()
                - scrollbar_width,
            )
            opening_width = fitted_window.TWO_COLUMN_BREAKPOINT + frame_inset + 1
            fitted_window.window.geometry(f"{opening_width}x300")
            fitted_window.window.update()
            self.assertEqual(fitted_window.window.winfo_height(), 300)
            self.assertTrue(fitted_window.scrollbar.winfo_ismapped())
            self.assertEqual(fitted_window._layout_mode, "narrow")
            self.assertLess(
                fitted_window.scroll_canvas.winfo_width(),
                fitted_window.TWO_COLUMN_BREAKPOINT,
            )

            original_center(fitted_window)
            fitted_window.window.update()

        bounds = fitted_window.scroll_canvas.bbox("all")
        self.assertIsNotNone(bounds)
        assert bounds is not None
        actual_height = fitted_window.window.winfo_height()
        viewport_height = fitted_window.scroll_canvas.winfo_height()
        content_height = bounds[3] - bounds[1]
        non_scroll_height = actual_height - viewport_height
        canvas_width = fitted_window.scroll_canvas.winfo_width()
        expected_mode = (
            "wide"
            if canvas_width >= fitted_window.TWO_COLUMN_BREAKPOINT
            else "narrow"
        )
        self.assertEqual(fitted_window._layout_mode, expected_mode)
        self.assertGreaterEqual(actual_height, 300)
        if fitted_window.scrollbar.winfo_ismapped():
            self.assertLess(canvas_width, fitted_window.TWO_COLUMN_BREAKPOINT)
            self.assertGreater(content_height, viewport_height)
        else:
            self.assertGreaterEqual(canvas_width, fitted_window.TWO_COLUMN_BREAKPOINT)
            self.assertGreaterEqual(
                actual_height,
                content_height + non_scroll_height,
            )

    def test_footer_shows_version_status_and_invokes_callbacks_once(
        self,
    ) -> None:
        self.assertEqual(
            self.settings_window.footer_version_label.cget("text"),
            f"· v{APP_VERSION}" + (" · Beta" if IS_BETA_BUILD else ""),
        )
        self.assertEqual(
            self.settings_window.update_status_text.get(),
            "Ready to check.",
        )
        self.assertEqual(
            self.settings_window.footer_update_link.cget("text"),
            "Check for updates",
        )

        self.settings_window.footer_update_link.invoke()
        self.settings_window.set_update_status("Cat Type 9.9.9 is available.")
        self.assertTrue(self.settings_window.footer_release_link.winfo_manager())
        self.settings_window.footer_release_link.invoke()

        self.on_check_for_updates.assert_called_once_with()
        self.on_open_release_page.assert_called_once_with()

    def test_macos_footer_keeps_direct_download_controls(self) -> None:
        macos_window = SettingsWindow(
            self.root,
            AppSettings(),
            Mock(),
            requires_input_monitoring=True,
            on_check_for_updates=self.on_check_for_updates,
            on_open_release_page=self.on_open_release_page,
        )
        self.addCleanup(macos_window.close)

        texts = self._widget_texts(macos_window.window)

        self.assertIn("Check for updates", texts)
        self.assertIn("Open release page", texts)
        self.assertEqual(
            macos_window.launch_at_startup_toggle.winfo_manager(),
            "pack",
        )
        macos_window.set_update_status("Cat Type 9.9.9 is available.")
        self.assertTrue(macos_window.footer_release_link.winfo_manager())
        macos_window.footer_update_link.invoke()
        macos_window.footer_release_link.invoke()
        self.on_check_for_updates.assert_called_once_with()
        self.on_open_release_page.assert_called_once_with()

    def test_macos_permission_control_opens_the_setup_guide(self) -> None:
        open_guide = Mock()
        macos_window = SettingsWindow(
            self.root,
            AppSettings(enabled=False),
            Mock(),
            requires_input_monitoring=True,
            input_monitoring_granted=False,
            on_request_input_monitoring=open_guide,
        )
        self.addCleanup(macos_window.close)

        texts = self._widget_texts(macos_window.window)
        self.assertIn(
            "Your cat needs this to notice your typing.",
            texts,
        )
        self.assertEqual(
            macos_window.input_monitoring_button.cget("text"),
            "Set Up…",
        )

        macos_window.input_monitoring_button.invoke()

        open_guide.assert_called_once_with()
        self.assertFalse(macos_window.enabled.get())

        macos_window.set_input_monitoring_status(False, request_attempted=True)
        self.assertEqual(
            macos_window.input_monitoring_button.cget("text"),
            "Show Setup Steps",
        )
        macos_window.input_monitoring_button.invoke()
        self.assertEqual(open_guide.call_count, 2)

        macos_window.set_input_monitoring_status(True)
        self.assertEqual(macos_window.input_monitoring_badge.cget("text"), "On")
        macos_window.input_monitoring_button.invoke()
        self.assertEqual(open_guide.call_count, 2)

    def test_update_state_drives_the_footer_link(self) -> None:
        link = self.settings_window.footer_update_link
        release = self.settings_window.footer_release_link
        cases = [
            # state, link text, link state, release link shown
            (UpdateUiState("idle", "Ready to check for updates."), "Check for updates", "normal", False),
            (UpdateUiState("checking", "Checking for updates…"), "Checking for updates…", "disabled", False),
            (UpdateUiState("available", "Cat Type 1.1.0 is available.", "1.1.0"), "Update to 1.1.0", "normal", True),
            (UpdateUiState("downloading", "Downloading update… 42%", "1.1.0"), "Downloading update… 42%", "disabled", False),
            (UpdateUiState("ready", "Cat Type 1.1.0 is ready. Restart to finish updating.", "1.1.0"), "Restart to update", "normal", False),
            (UpdateUiState("idle", "Ready to check for updates."), "Check for updates", "normal", False),
        ]
        for state, text, enabled, offers_release in cases:
            with self.subTest(phase=state.phase, text=text):
                self.settings_window.set_update_state(state)

                self.assertEqual(self.settings_window.update_status_text.get(), state.status)
                self.assertEqual(link.cget("text"), text)
                self.assertEqual(str(link.cget("state")), enabled)
                self.assertEqual(bool(release.winfo_manager()), offers_release)

    def test_failed_download_says_so_on_the_link(self) -> None:
        self.settings_window.set_update_state(
            UpdateUiState("downloading", "Downloading update… 40%", "1.1.0"))
        self.settings_window.set_update_state(
            UpdateUiState("available", "Update failed: checksum mismatch", "1.1.0"))

        link = self.settings_window.footer_update_link
        self.assertEqual(link.cget("text"), "Update failed. Try again")
        self.assertEqual(str(link.cget("state")), "normal")
        self.assertEqual(self.settings_window.update_status_text.get(),
                         "Update failed: checksum mismatch")

    def test_footer_link_runs_the_primary_update_action(self) -> None:
        link = self.settings_window.footer_update_link
        for state in (
            UpdateUiState("available", "Cat Type 1.1.0 is available.", "1.1.0"),
            UpdateUiState("ready", "Cat Type 1.1.0 is ready. Restart to finish updating.", "1.1.0"),
        ):
            with self.subTest(phase=state.phase):
                self.on_check_for_updates.reset_mock()
                self.settings_window.set_update_state(state)
                link.invoke()
                self.on_check_for_updates.assert_called_once_with()

    def test_offers_and_progress_never_fade_back_to_check_for_updates(self) -> None:
        with patch.object(self.settings_window.window, "after") as after:
            for state in (
                UpdateUiState("available", "Cat Type 1.1.0 is available.", "1.1.0"),
                UpdateUiState("downloading", "Downloading update… 1%", "1.1.0"),
                UpdateUiState("downloading", "Downloading update… 2%", "1.1.0"),
                UpdateUiState("ready", "Cat Type 1.1.0 is ready. Restart to finish updating.", "1.1.0"),
            ):
                self.settings_window.set_update_state(state)
            self.settings_window.set_update_state(
                UpdateUiState("idle", "Update failed: network down"))
        fades = [c for c in after.call_args_list if c.args[0] == 5000]
        self.assertEqual(len(fades), 1)

    def test_same_phase_rewording_leaves_the_link_alone(self) -> None:
        ready = "Cat Type 1.1.0 is ready. Restart to finish updating."
        self.settings_window.set_update_state(UpdateUiState("ready", ready, "1.1.0"))
        link = self.settings_window.footer_update_link

        with patch.object(link, "configure", wraps=link.configure) as configure:
            self.settings_window.set_update_state(
                UpdateUiState("ready", ready + " ", "1.1.0"))

        self.assertEqual(configure.call_args_list, [])
        self.assertEqual(link.cget("text"), "Restart to update")

    def test_update_state_given_at_construction_is_shown(self) -> None:
        view = SettingsWindow(
            self.root,
            AppSettings(),
            Mock(),
            on_check_for_updates=Mock(),
            update_state=UpdateUiState(
                "ready", "Cat Type 1.1.0 is ready. Restart to finish updating.", "1.1.0"
            ),
        )
        self.addCleanup(view.close)

        self.assertEqual(view.footer_update_link.cget("text"), "Restart to update")
        self.assertEqual(
            view.update_status_text.get(),
            "Cat Type 1.1.0 is ready. Restart to finish updating.",
        )

    def test_update_status_changes_live_and_disables_link_while_checking(
        self,
    ) -> None:
        self.settings_window.set_update_status(
            "Checking for updates…",
            checking=True,
        )

        self.assertEqual(
            self.settings_window.update_status_text.get(),
            "Checking for updates…",
        )
        self.assertEqual(
            str(self.settings_window.footer_update_link.cget("state")),
            "disabled",
        )

        self.settings_window.set_update_status("Cat Type is up to date.")

        self.assertEqual(
            self.settings_window.update_status_text.get(),
            "Cat Type is up to date.",
        )
        self.assertEqual(
            str(self.settings_window.footer_update_link.cget("state")),
            "normal",
        )

    def test_persistent_keystroke_counter_updates_live(self) -> None:
        self.assertFalse(hasattr(self.settings_window, "keystroke_count_title"))
        self.assertEqual(
            self.settings_window.keystroke_count_text.get(),
            "1,234",
        )

        self.settings_window.update_keystroke_count(5_678)

        self.assertEqual(
            self.settings_window.keystroke_count_text.get(),
            "5,678",
        )

    def test_metrics_screen_shows_aggregate_activity_and_switches_ranges(
        self,
    ) -> None:
        today = datetime.now().astimezone().date()
        yesterday = today - timedelta(days=1)
        metrics = UsageMetrics(
            total_keystrokes=3_000,
            daily={
                yesterday.isoformat(): 1_000,
                today.isoformat(): 2_000,
            },
            hourly={f"{today.isoformat()}T09": 2_000},
        )

        self.settings_window.update_usage_metrics(metrics)
        self.settings_window.active_page.set("Metrics")
        self.settings_window._switch_page()
        self.settings_window.window.update()

        self.assertTrue(self.settings_window.metrics_page.winfo_ismapped())
        self.assertFalse(self.settings_window.columns.winfo_ismapped())
        self.assertEqual(self.settings_window.metrics_today_text.get(), "2,000")
        self.assertEqual(self.settings_window.metrics_week_text.get(), "3,000")
        self.assertEqual(self.settings_window.metrics_total_text.get(), "3,000")
        self.assertGreater(
            len(self.settings_window.metrics_chart.find_all()),
            0,
        )
        self.assertFalse(hasattr(self.settings_window, "daily_metrics_chart"))
        self.assertFalse(hasattr(self.settings_window, "hourly_metrics_chart"))
        self.assertEqual(
            set(self.settings_window.metrics_range_buttons),
            {1, 7, 30},
        )

        self.settings_window.metrics_range_days.set(1)
        self.settings_window._change_metrics_range()

        self.assertEqual(self.settings_window.metrics_range_days.get(), 1)
        self.assertEqual(
            self.settings_window.metrics_range_buttons[1].cget("background"),
            self.settings_window.ACCENT,
        )
        self.assertEqual(
            self.settings_window.metrics_range_buttons[1].cget("foreground"),
            self.settings_window.ACCENT_DARK,
        )

        self.settings_window.metrics_range_days.set(30)
        self.settings_window._change_metrics_range()

        self.assertEqual(self.settings_window.metrics_range_days.get(), 30)
        self.assertEqual(
            self.settings_window.metrics_range_buttons[30].cget("background"),
            self.settings_window.ACCENT,
        )

    def test_metrics_view_switches_without_resetting_range(self) -> None:
        now = datetime.now().astimezone()
        today = now.date()
        self.settings_window.update_usage_metrics(
            UsageMetrics(
                total_keystrokes=30,
                daily={today.isoformat(): 30},
                hourly={f"{today.isoformat()}T{now.hour:02d}": 30},
            )
        )
        self.settings_window.active_page.set("Metrics")
        self.settings_window._switch_page()
        self.settings_window.window.update()

        self.assertEqual(self.settings_window.metrics_view.get(), "line")
        self.assertEqual(
            set(self.settings_window.metrics_view_buttons),
            {"line", "columns"},
        )
        self.assertTrue(self.settings_window.metrics_interval_text.get())
        line_ids = self.settings_window.metrics_chart.find_withtag(
            "metric-line"
        )
        self.assertEqual(len(line_ids), 1)
        self.assertEqual(
            self.settings_window.metrics_chart.itemcget(
                line_ids[0],
                "smooth",
            ),
            "0",
        )
        self.on_save.assert_not_called()

        self.settings_window.metrics_range_days.set(1)
        self.settings_window.metrics_view.set("columns")
        self.settings_window._change_metrics_view()

        self.assertEqual(self.settings_window.metrics_range_days.get(), 1)
        self.assertEqual(self.on_save.call_count, 1)
        self.assertEqual(self.on_save.call_args.args[0].metrics_view, "columns")
        self.assertTrue(
            self.settings_window.metrics_chart.find_withtag("metric-column")
        )
        self.assertFalse(
            self.settings_window.metrics_chart.find_withtag("metric-line")
        )

        self.settings_window.metrics_range_days.set(30)
        self.settings_window._change_metrics_range()

        self.assertEqual(self.settings_window.metrics_view.get(), "columns")
        self.assertEqual(self.on_save.call_count, 1)

    def test_metrics_navigation_shows_previous_days_and_weeks(self) -> None:
        today = datetime.now().astimezone().date()
        yesterday = today - timedelta(days=1)
        previous_week_start = today - timedelta(days=13)
        previous_week_end = today - timedelta(days=7)
        previous_week = {
            (previous_week_start + timedelta(days=offset)).isoformat(): offset + 1
            for offset in range(7)
        }
        yesterday_hours = {
            f"{yesterday.isoformat()}T{hour:02d}": hour + 1
            for hour in range(24)
        }
        self.settings_window.update_usage_metrics(
            UsageMetrics(
                daily=previous_week,
                hourly=yesterday_hours,
            )
        )
        self.settings_window.active_page.set("Metrics")
        self.settings_window._switch_page()
        self.settings_window.window.update()

        self.settings_window.metrics_range_days.set(1)
        self.settings_window._change_metrics_range()
        self.assertEqual(
            str(self.settings_window.metrics_next_button.cget("state")),
            "disabled",
        )

        self.settings_window._navigate_metrics_period(-1)

        self.assertEqual(self.settings_window.metrics_period_offset, -1)
        self.assertIn(
            self.settings_window.metrics_interval_text.get(),
            {f"{yesterday.strftime('%a')} · {yesterday.day} {yesterday.strftime(month)}"
             for month in ("%b %Y", "%b")} if yesterday.year == date.today().year
            else {f"{yesterday.strftime('%a')} · {yesterday.day} {yesterday.strftime('%b %Y')}"},
        )
        self.assertEqual(self.settings_window._metrics_values, list(range(1, 25)))
        self.assertEqual(len(self.settings_window._metrics_positions), 24)
        self.assertFalse(
            self.settings_window.metrics_chart.find_withtag("metric-partial")
        )
        self.assertEqual(
            str(self.settings_window.metrics_next_button.cget("state")),
            "normal",
        )

        self.settings_window._navigate_metrics_period(1)

        self.assertEqual(self.settings_window.metrics_period_offset, 0)
        self.assertEqual(
            str(self.settings_window.metrics_next_button.cget("state")),
            "disabled",
        )

        self.settings_window.metrics_range_days.set(7)
        self.settings_window._change_metrics_range()
        self.settings_window._navigate_metrics_period(-1)

        self.assertEqual(self.settings_window.metrics_period_offset, -1)
        self.assertEqual(self.settings_window._metrics_values, list(range(1, 8)))
        self.assertIn(
            str(previous_week_start.day),
            self.settings_window.metrics_interval_text.get(),
        )
        self.assertIn(
            str(previous_week_end.day),
            self.settings_window.metrics_interval_text.get(),
        )
        self.assertFalse(
            self.settings_window.metrics_chart.find_withtag("metric-partial")
        )

        self.settings_window.metrics_range_days.set(30)
        self.settings_window._change_metrics_range()

        self.assertEqual(self.settings_window.metrics_period_offset, 0)

    def test_columns_cover_observed_buckets_with_exact_scaled_bounds(self) -> None:
        today = datetime.now().astimezone().date()
        daily = {
            (today - timedelta(days=offset)).isoformat(): offset + 1
            for offset in range(30)
        }
        hourly = {
            f"{today.isoformat()}T{hour:02d}": hour + 1
            for hour in range(24)
        }
        metrics = UsageMetrics(
            total_keystrokes=sum(daily.values()) + sum(hourly.values()),
            daily=daily,
            hourly=hourly,
        )
        self.settings_window.update_usage_metrics(metrics)
        self.settings_window.active_page.set("Metrics")
        self.settings_window._switch_page()
        self.settings_window.window.update()
        canvas = self.settings_window.metrics_chart

        observed_hours = datetime.now().astimezone().hour + 1
        for days, expected_count in (
            (1, observed_hours),
            (7, 7),
            (30, 30),
        ):
            with self.subTest(days=days):
                self.settings_window.metrics_range_days.set(days)
                self.settings_window.metrics_view.set("columns")
                self.settings_window._draw_metrics()

                width = max(320, canvas.winfo_width())
                height = max(180, canvas.winfo_height())
                values = (
                    metrics.hourly_series(today)
                    if days == 1
                    else [
                        count
                        for _day, count in metrics.daily_series(
                            days,
                            ending_on=today,
                        )
                    ]
                )
                visible_values = values[:expected_count]
                axis_maximum, _ticks = SettingsWindow._metric_axis(
                    max(visible_values, default=0)
                )
                expected_positions = SettingsWindow._metric_column_positions(
                    values,
                    width,
                    height,
                    left=46,
                    right=14,
                    top=24,
                    bottom=34,
                    maximum=axis_maximum,
                )
                expected_width = max(
                    3,
                    min(22, ((width - 46 - 14) / len(values)) * 0.56),
                )
                column_ids = canvas.find_withtag("metric-column")

                self.assertEqual(len(column_ids), expected_count)
                for item_id, (x, baseline, value_y) in zip(
                    column_ids,
                    expected_positions,
                ):
                    self.assertEqual(canvas.type(item_id), "polygon")
                    coordinates = canvas.coords(item_id)
                    x_coordinates = coordinates[::2]
                    y_coordinates = coordinates[1::2]
                    self.assertAlmostEqual(
                        min(x_coordinates),
                        x - expected_width / 2,
                    )
                    self.assertAlmostEqual(
                        max(x_coordinates),
                        x + expected_width / 2,
                    )
                    self.assertAlmostEqual(min(y_coordinates), value_y)
                    self.assertAlmostEqual(max(y_coordinates), baseline)

    def test_line_points_and_columns_share_each_range_scale(self) -> None:
        today = datetime.now().astimezone().date()
        daily = {
            (today - timedelta(days=offset)).isoformat(): offset + 1
            for offset in range(30)
        }
        hourly = {
            f"{today.isoformat()}T{hour:02d}": hour + 1
            for hour in range(24)
        }
        self.settings_window.update_usage_metrics(
            UsageMetrics(
                total_keystrokes=sum(daily.values()) + sum(hourly.values()),
                daily=daily,
                hourly=hourly,
            )
        )
        self.settings_window.active_page.set("Metrics")
        self.settings_window._switch_page()
        self.settings_window.window.update()
        canvas = self.settings_window.metrics_chart

        observed_hours = datetime.now().astimezone().hour + 1
        for days, expected_count in (
            (1, observed_hours),
            (7, 7),
            (30, 30),
        ):
            with self.subTest(days=days):
                self.settings_window.metrics_range_days.set(days)
                self.settings_window.metrics_view.set("line")
                self.settings_window._draw_metrics()
                if expected_count == 1:
                    point_id = canvas.find_withtag("metric-single-point")[0]
                    x0, y0, x1, y1 = canvas.coords(point_id)
                    line_points = [((x0 + x1) / 2, (y0 + y1) / 2)]
                else:
                    line_id = canvas.find_withtag("metric-line")[0]
                    line_coordinates = canvas.coords(line_id)
                    line_points = list(
                        zip(line_coordinates[::2], line_coordinates[1::2])
                    )
                    self.assertEqual(canvas.itemcget(line_id, "width"), "2.0")
                self.assertEqual(len(line_points), expected_count)
                self.assertFalse(canvas.find_withtag("metric-point"))

                self.settings_window.metrics_view.set("columns")
                self.settings_window._draw_metrics()
                column_tops = []
                column_baselines = []
                for column_id in canvas.find_withtag("metric-column"):
                    coordinates = canvas.coords(column_id)
                    column_tops.append(min(coordinates[1::2]))
                    column_baselines.append(max(coordinates[1::2]))

                self.assertEqual(column_tops, [y for _x, y in line_points])
                self.assertEqual(len(set(column_baselines)), 1)

    def test_line_chart_reveals_exact_values_on_hover_and_keyboard_focus(
        self,
    ) -> None:
        today = datetime.now().astimezone().date()
        daily = {
            (today - timedelta(days=offset)).isoformat(): (offset + 1) * 100
            for offset in range(7)
        }
        self.settings_window.update_usage_metrics(
            UsageMetrics(
                total_keystrokes=sum(daily.values()),
                daily=daily,
            )
        )
        self.settings_window.active_page.set("Metrics")
        self.settings_window._switch_page()
        self.settings_window.window.update()
        canvas = self.settings_window.metrics_chart

        self.assertFalse(canvas.find_withtag("metric-point"))
        self.assertTrue(canvas.find_withtag("metric-partial"))
        self.assertEqual(
            canvas.itemcget(canvas.find_withtag("metric-partial-label")[0], "text"),
            "so far",
        )

        self.settings_window._show_metrics_inspection(6)

        self.assertTrue(canvas.find_withtag("metric-crosshair"))
        self.assertTrue(canvas.find_withtag("metric-active-point"))
        tooltip_id = canvas.find_withtag("metric-tooltip-text")[0]
        tooltip_text = canvas.itemcget(tooltip_id, "text")
        self.assertIn(
            f"{today.strftime('%a')}, {today.day} {today.strftime('%b %Y')}",
            tooltip_text,
        )
        self.assertIn(f"{daily[today.isoformat()]:,} keystrokes", tooltip_text)
        self.assertIn("so far", tooltip_text)

        canvas.focus_force()
        self.settings_window._move_metrics_inspection(
            SimpleNamespace(),
            -1,
        )

        self.assertEqual(self.settings_window._metrics_selected_index, 5)
        tooltip_id = canvas.find_withtag("metric-tooltip-text")[0]
        self.assertNotIn("so far", canvas.itemcget(tooltip_id, "text"))

    def test_one_day_line_stops_at_the_current_partial_hour(self) -> None:
        now = datetime.now().astimezone()
        today = now.date()
        hourly = {
            f"{today.isoformat()}T{hour:02d}": hour + 1
            for hour in range(24)
        }
        self.settings_window.update_usage_metrics(
            UsageMetrics(
                total_keystrokes=sum(hourly.values()),
                hourly=hourly,
            )
        )
        self.settings_window.active_page.set("Metrics")
        self.settings_window._switch_page()
        self.settings_window.metrics_range_days.set(1)
        self.settings_window._change_metrics_range()
        self.settings_window.window.update()

        if now.hour == 0:
            self.assertTrue(
                self.settings_window.metrics_chart.find_withtag(
                    "metric-single-point"
                )
            )
        else:
            line_id = self.settings_window.metrics_chart.find_withtag(
                "metric-line"
            )[0]
            line_coordinates = self.settings_window.metrics_chart.coords(line_id)
            self.assertEqual(len(line_coordinates) // 2, now.hour + 1)
        self.settings_window._show_metrics_inspection(now.hour)
        tooltip_id = self.settings_window.metrics_chart.find_withtag(
            "metric-tooltip-text"
        )[0]
        self.assertIn(
            "so far",
            self.settings_window.metrics_chart.itemcget(tooltip_id, "text"),
        )

    def test_both_views_keep_empty_labels_resize_and_live_refresh(self) -> None:
        today = datetime.now().astimezone().date()
        self.settings_window.active_page.set("Metrics")
        self.settings_window._switch_page()
        self.settings_window.window.update()
        canvas = self.settings_window.metrics_chart

        for days, empty_message in (
            (1, "No activity recorded today yet"),
            (7, "Start typing to see your daily rhythm"),
            (30, "Start typing to see your daily rhythm"),
        ):
            texts_by_view: dict[str, set[str]] = {}
            for view in ("line", "columns"):
                with self.subTest(days=days, view=view):
                    self.settings_window.update_usage_metrics(UsageMetrics())
                    self.settings_window.metrics_range_days.set(days)
                    self.settings_window.metrics_view.set(view)
                    self.settings_window._draw_metrics()

                    self.assertFalse(canvas.find_withtag("metric-line"))
                    self.assertFalse(canvas.find_withtag("metric-point"))
                    self.assertFalse(canvas.find_withtag("metric-column"))
                    self.assertFalse(canvas.find_withtag("metric-partial"))
                    texts = {
                        canvas.itemcget(item_id, "text")
                        for item_id in canvas.find_all()
                        if canvas.type(item_id) == "text"
                    }
                    self.assertIn(empty_message, texts)
                    texts_by_view[view] = texts

                    previous_item_ids = set(canvas.find_all())
                    canvas.event_generate("<Configure>")
                    self.settings_window.window.update()
                    self.assertTrue(
                        set(canvas.find_all()).isdisjoint(previous_item_ids)
                    )
                    self.assertEqual(
                        self.settings_window.metrics_range_days.get(),
                        days,
                    )
                    self.assertEqual(self.settings_window.metrics_view.get(), view)

                    now = datetime.now().astimezone()
                    updated = UsageMetrics(
                        total_keystrokes=9,
                        daily={today.isoformat(): 9},
                        hourly={f"{today.isoformat()}T{now.hour:02d}": 9},
                    )
                    self.settings_window.update_usage_metrics(updated)
                    self.assertEqual(
                        self.settings_window.metrics_range_days.get(),
                        days,
                    )
                    self.assertEqual(self.settings_window.metrics_view.get(), view)
                    expected_tag = "metric-column"
                    if view == "line":
                        expected_tag = (
                            "metric-single-point"
                            if days == 1 and now.hour == 0
                            else "metric-line"
                        )
                    self.assertTrue(canvas.find_withtag(expected_tag))

            self.assertEqual(texts_by_view["line"], texts_by_view["columns"])

    def test_saved_metrics_view_is_restored_and_included_on_save(self) -> None:
        on_save = Mock()
        saved_window = SettingsWindow(
            self.root,
            AppSettings(metrics_view="columns"),
            on_save,
        )
        self.addCleanup(saved_window.close)

        self.assertEqual(saved_window.metrics_view.get(), "columns")
        self.assertEqual(
            saved_window.metrics_view_buttons["columns"].cget("background"),
            saved_window.ACCENT,
        )
        on_save.assert_not_called()

        saved_window.enabled.set(False)

        saved_settings = on_save.call_args.args[0]
        self.assertEqual(saved_settings.metrics_view, "columns")

    def test_footer_is_outside_scrollable_content(self) -> None:
        self.assertTrue(hasattr(self.settings_window, "footer"))
        self.assertTrue(hasattr(self.settings_window, "scroll_host"))
        self.assertTrue(hasattr(self.settings_window, "scroll_content"))
        self.assertTrue(hasattr(self.settings_window, "scroll_canvas"))
        self.settings_window.window.geometry("700x480")
        self.settings_window.window.update()

        self.assertIs(
            self.settings_window.footer.master,
            self.settings_window.body,
        )
        self.assertIs(
            self.settings_window.scroll_host.master,
            self.settings_window.body,
        )
        self.assertIs(
            self.settings_window.scroll_content.master,
            self.settings_window.scroll_canvas,
        )
        self.assertIsNot(
            self.settings_window.footer.master,
            self.settings_window.scroll_content,
        )
        content_bounds = self.settings_window.scroll_canvas.bbox("all")
        self.assertIsNotNone(content_bounds)
        assert content_bounds is not None
        self.assertGreater(
            content_bounds[3] - content_bounds[1],
            self.settings_window.scroll_canvas.winfo_height(),
        )

    def test_narrow_footer_keeps_actions_fully_visible(self) -> None:
        self.settings_window.window.minsize(1, 1)
        self.settings_window.window.geometry("600x480")
        self.settings_window.window.update()
        self.settings_window.set_update_status("Cat Type 9.9.9 is available.")
        self.settings_window.window.update()
        buttons = [
            button
            for button in self.settings_window.footer.winfo_children()
            if button.winfo_ismapped()
        ]
        self.assertEqual(len(buttons), 3)

        for button in buttons:
            with self.subTest(button=button.cget("text")):
                self.assertEqual(
                    button.winfo_width(),
                    button.winfo_reqwidth(),
                )
                self.assertGreaterEqual(
                    button.winfo_rootx(),
                    self.settings_window.window.winfo_rootx(),
                )
                self.assertLessEqual(
                    button.winfo_rootx() + button.winfo_width(),
                    self.settings_window.window.winfo_rootx()
                    + self.settings_window.window.winfo_width(),
                )

        self.assertFalse(hasattr(self.settings_window, "footer_message"))
        self.assertFalse(hasattr(self.settings_window, "_on_footer_configure"))

    def test_narrow_layout_keeps_the_studio_shelves_in_one_column(self) -> None:
        self.settings_window.window.geometry("700x480")
        self.settings_window.window.update()

        self.assertEqual(self.settings_window._layout_mode, "narrow")
        panels = [child for child in self.settings_window.columns.winfo_children()
                  if isinstance(child, RoundedPanel)]
        self.assertEqual(len(panels), 3)
        self.assertEqual(len({panel.winfo_rootx() for panel in panels}), 1)
        self.assertFalse(hasattr(self.settings_window, "preview_canvas"))
        self.assertFalse(hasattr(self.settings_window, "hero_headline"))

    def test_narrow_layout_can_scroll_to_the_last_setting(self) -> None:
        self.settings_window.window.geometry("700x480")
        self.settings_window.window.update()
        last_control = self.settings_window.sound_volume_scale
        fully_visible = False
        for step in range(21):
            self.settings_window.scroll_canvas.yview_moveto(step / 20)
            self.settings_window.window.update()
            viewport_top = self.settings_window.scroll_canvas.winfo_rooty()
            viewport_bottom = (
                viewport_top + self.settings_window.scroll_canvas.winfo_height()
            )
            control_top = last_control.winfo_rooty()
            control_bottom = control_top + last_control.winfo_height()
            if control_top >= viewport_top and control_bottom <= viewport_bottom:
                fully_visible = True
                break
        self.assertTrue(fully_visible)

    def test_wide_layout_keeps_the_studio_shelves_in_one_column(self) -> None:
        self.settings_window.window.geometry("920x800")
        self.settings_window.window.update()

        self.assertEqual(self.settings_window._layout_mode, "wide")
        panels = [child for child in self.settings_window.columns.winfo_children()
                  if isinstance(child, RoundedPanel)]
        self.assertEqual(len(panels), 3)
        self.assertEqual(len({panel.winfo_rootx() for panel in panels}), 1)
        self.assertFalse(hasattr(self.settings_window, "preview_canvas"))

    def test_shelf_content_fits_when_window_is_resized(self) -> None:
        from settings_window import RoundedPanel

        for width in (920, 700, 600):
            self.settings_window.window.minsize(1, 1)
            self.settings_window.window.geometry(f"{width}x600")
            self.settings_window.window.update()
            for shelf in self.settings_window.columns.winfo_children():
                if isinstance(shelf, RoundedPanel):
                    with self.subTest(width=width, shelf=shelf):
                        self.assertLessEqual(
                            shelf.content.winfo_x() + shelf.content.winfo_width(),
                            shelf.winfo_width() - shelf._insets[2],
                        )

    def test_rounded_shelf_reuses_image_when_geometry_is_unchanged(self) -> None:
        shelf = next(child for child in self.settings_window.columns.winfo_children()
                     if isinstance(child, RoundedPanel))
        self.settings_window.window.update()
        first_image = shelf._shelf_images
        shelf._draw()
        self.assertIs(first_image, shelf._shelf_images)

    def test_custom_toggles_are_keyboard_focusable_and_title_only(self) -> None:
        # Each switch is bare: its row carries the label, its ⓘ the description.
        cases = (
            (self.settings_window.enabled_toggle, self.settings_window.enabled),
            (self.settings_window.animations_toggle, self.settings_window.animations),
            (self.settings_window.launch_at_startup_toggle,
             self.settings_window.launch_at_startup),
        )

        for toggle, variable in cases:
            with self.subTest(toggle=toggle):
                self.assertEqual(
                    [child for child in toggle.winfo_children() if child.winfo_manager()],
                    [toggle.switch],
                )
                self.assertTrue(bool(int(toggle.cget("takefocus"))))

                value_before = variable.get()
                toggle.focus_force()
                self.settings_window.window.update()
                toggle.event_generate("<space>")
                self.settings_window.window.update()

                self.assertEqual(variable.get(), not value_before)

    def test_soft_pill_focus_highlight_tracks_pressed_face(self) -> None:
        button = self.settings_window.preview_retry_button
        button._focused = True
        button._pressed = False
        button._draw()
        normal_surface = button._pill_image

        button._pressed = True
        button._draw()
        pressed_surface = button._pill_image

        self.assertIsNot(normal_surface, pressed_surface)

    def test_soft_pill_actions_do_not_draw_a_dark_lower_rail(self) -> None:
        button = self.settings_window.preview_retry_button
        button._focused = False
        button._pressed = False
        button._draw()

        polygon_fills = [
            str(button.itemcget(item, "fill"))
            for item in button.find_all()
            if button.type(item) == "polygon"
        ]

        self.assertNotIn(self.settings_window.INK, polygon_fills)

    def test_soft_pill_corners_are_rounded_without_becoming_capsules(self) -> None:
        radius = soft_pill_radius(35)
        self.assertGreater(radius, 0)
        self.assertLess(radius, 35 // 2)

    def test_soft_pill_style_switch_keeps_primary_and_secondary_faces_consistent(
        self,
    ) -> None:
        button = self.settings_window.preview_retry_button

        button.configure(style=self.settings_window.primary_button_style)
        self.assertEqual(button._fill, self.settings_window.ACCENT)

        button.configure(style=self.settings_window.secondary_button_style)
        self.assertEqual(button._fill, self.settings_window.CARD)

    def test_cat_scale_uses_the_full_clickable_range(self) -> None:
        scales: list[CatScale] = []

        def collect(widget: tk.Misc) -> None:
            for child in widget.winfo_children():
                if isinstance(child, CatScale):
                    scales.append(child)
                collect(child)

        collect(self.settings_window.window)
        # Preview scale, Hang around, and Sound volume.
        self.assertEqual(len(scales), 3)
        scale = scales[0]
        self.settings_window.window.update()

        scale.event_generate(
            "<Button-1>",
            x=scale.winfo_width() - 1,
            y=12,
        )
        self.settings_window.window.update()

        self.assertEqual(self.settings_window.size_percent.get(), 175)

    def test_preview_loader_includes_every_cat_variant(self) -> None:
        icon_path = (
            Path(__file__).resolve().parents[1] / "assets" / "cat-type.png"
        )
        self.settings_window._preview_frames.clear()

        self.settings_window._load_preview_frames(str(icon_path))

        self.assertEqual(
            set(self.settings_window._preview_frames),
            set(CAT_VARIANTS),
        )
        for variant, frames in self.settings_window._preview_frames.items():
            with self.subTest(variant=variant):
                self.assertEqual(
                    set(frames),
                    {"idle", "tap-left", "tap-right", "excited"},
                )

    def test_all_cats_have_four_real_148_pixel_svg_previews(self) -> None:
        icon_path = (
            Path(__file__).resolve().parents[1] / "assets" / "cat-type.png"
        )
        self.settings_window._preview_frames.clear()

        self.settings_window._load_preview_frames(str(icon_path))

        for variant in CAT_VARIANTS:
            frames = self.settings_window._preview_frames[variant]
            self.assertEqual(
                set(frames),
                {"idle", "tap-left", "tap-right", "excited"},
            )
            for name, frame in frames.items():
                with self.subTest(variant=variant, name=name):
                    self.assertEqual((frame.width(), frame.height()), (148, 148))

    def test_settings_offer_six_cats_and_mix_it_up(self) -> None:
        self.assertEqual(
            tuple(self.settings_window.cat_style_menu.cget("values")),
            (
                "Mix it up",
                "Mushroom",
                "Donut",
                "Peanut",
                "Leo",
                "Maru",
                "Allie",
            ),
        )

    def test_non_white_cat_choice_is_applied_automatically(self) -> None:
        self.settings_window.cat_style_menu.set("Allie")

        saved_settings = self.on_save.call_args.args[0]
        self.assertEqual(saved_settings.cat_style, "black-white")

    def test_settings_are_persisted_on_change_without_closing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory) / "settings.json")
            self.settings_window._on_save = lambda settings: store.save(settings)
            self.assertFalse(store.path.exists())
            cases = (
                ("enabled", False, False),
                ("cat_style", "Allie", "black-white"),
                ("size_percent", 125, 125),
                ("hold_seconds", 2.0, 2.0),
                ("hold_seconds", 0.5, 0.5),
                ("placement", "Below · left", "below-left"),
                ("launch_at_startup", True, True),
                ("animations", False, False),
                ("sounds", True, True),
                ("sound_volume", 80, 80),
            )
            for field, value, expected in cases:
                with self.subTest(field=field, value=value):
                    getattr(self.settings_window, field).set(value)
                    if field in ("size_percent", "sound_volume"):
                        self.root.after(300, self.root.quit)
                        self.root.mainloop()
                    self.assertTrue(store.path.exists())
                    self.assertEqual(getattr(store.load(), field), expected)
                    self.assertTrue(self.settings_window.window.winfo_exists())
            self.settings_window.close()
            self.assertEqual(store.load().placement, "below-left")
            self.assertTrue(store.load().launch_at_startup)

    def test_opening_or_reselecting_settings_does_not_save(self) -> None:
        self.settings_window.enabled.set(True)
        self.settings_window.cat_style_menu.set("Mix it up")
        self.settings_window.size_percent.set(100)
        self.on_save.assert_not_called()

    def test_metrics_view_autosaves_with_other_settings(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory) / "settings.json")
            self.settings_window._on_save = store.save
            self.settings_window.size_percent.set(125)
            self.settings_window.metrics_view_buttons["columns"].invoke()
            self.assertEqual(store.load().metrics_view, "columns")
            self.assertEqual(store.load().size_percent, 125)
            self.assertTrue(self.settings_window.window.winfo_exists())

    def test_metrics_autosave_failure_is_retried_on_close(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory) / "settings.json")
            self.settings_window._on_save = lambda settings: store.save(settings)
            with patch.object(store, "save", side_effect=OSError("disk full")):
                self.settings_window.metrics_view_buttons["columns"].invoke()
                self.assertTrue(self.settings_window._save_failed)
            self.settings_window.close()
            self.assertEqual(store.load().metrics_view, "columns")

    def test_size_drag_saves_latest_value_after_a_short_pause(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory) / "settings.json")
            self.settings_window._on_save = store.save
            for size in (110, 120, 125):
                self.settings_window.size_percent.set(size)
            self.assertFalse(store.path.exists())
            self.root.after(300, self.root.quit)
            self.root.mainloop()
            self.assertEqual(store.load().size_percent, 125)
            self.assertTrue(self.settings_window.window.winfo_exists())

    def test_closing_immediately_after_a_size_change_saves_it(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory) / "settings.json")
            self.settings_window._on_save = store.save
            self.settings_window.size_percent.set(140)
            self.settings_window.close()
            self.assertEqual(store.load().size_percent, 140)
            self.assertFalse(self.settings_window.window.winfo_exists())

    def test_failed_autosave_is_retried_once_then_closes_anyway(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory) / "settings.json")
            self.settings_window._on_save = lambda settings: store.save(settings)
            with patch.object(store, "save", side_effect=OSError("disk full")) as save, \
                    patch("sys.stderr") as err:
                self.settings_window.enabled.set(False)
                self.assertTrue(self.settings_window._save_failed)
                attempts = save.call_count
                err.write.reset_mock()
                self.settings_window.close()
                self.assertEqual(save.call_count, attempts + 1)
                self.assertTrue(err.write.called)
            self.assertFalse(store.path.exists())
            self.assertFalse(self.settings_window.window.winfo_exists())

    def test_failed_autosave_recovers_on_the_next_save(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory) / "settings.json")
            self.settings_window._on_save = lambda settings: store.save(settings)
            with patch.object(store, "save", side_effect=OSError("disk full")):
                self.settings_window.enabled.set(False)
                self.assertTrue(self.settings_window._save_failed)
            self.settings_window._on_save = lambda settings: store.save(settings)
            self.assertTrue(self.settings_window._save())
            self.assertFalse(self.settings_window._save_failed)
            self.assertFalse(store.load().enabled)

    def test_a_change_saves_silently(self) -> None:
        self.on_save.assert_not_called()
        self.settings_window.enabled.set(not self.settings_window.enabled.get())
        self.settings_window.window.update()
        self.on_save.assert_called_once()
        self.assertFalse(hasattr(self.settings_window, "save_status"))

    @unittest.skipUnless(sys.platform == "darwin", "macOS native title bar")
    def test_macos_title_bar_stays_light_in_dark_mode(self) -> None:
        view = self.settings_window
        view.window.deiconify()
        view.window.update()
        appearance = view.window.tk.call(
            "::tk::unsupported::MacWindowStyle", "appearance", view.window._w,
        )
        self.assertEqual(appearance, "aqua")

    @unittest.skipUnless(sys.platform == "win32", "Windows custom frame")
    def test_window_edges_show_resize_cursor_and_start_native_resize(self) -> None:
        view = self.settings_window
        view.window.update()
        chrome = view._window_chrome
        self.assertTrue(chrome.hwnd)
        right = view.window.winfo_rootx() + view.window.winfo_width() - 2
        middle_y = view.window.winfo_rooty() + view.window.winfo_height() // 2
        # The body reaches the right edge; the border must still work over it.
        self.assertGreaterEqual(view.body.winfo_rootx() + view.body.winfo_width(), right)
        event = SimpleNamespace(x_root=right, y_root=middle_y)
        view._show_resize_cursor(event)
        self.assertEqual(str(view.window.cget("cursor")), "size_we")
        with patch.object(chrome, "begin_resize") as resize:
            self.assertEqual(view._begin_window_resize(event), "break")
        resize.assert_called_once_with(11, event)
        inside = SimpleNamespace(x_root=right - 60, y_root=middle_y)
        view._show_resize_cursor(inside)
        self.assertEqual(str(view.window.cget("cursor")), "")
        self.assertIsNone(view._begin_window_resize(inside))
        # The title bar's top edge resizes instead of moving the window.
        top = SimpleNamespace(x_root=right - 200, y_root=view.window.winfo_rooty() + 1)
        with patch.object(chrome, "begin_drag") as drag:
            view._begin_window_drag(top)
            drag.assert_not_called()
            view._begin_window_drag(SimpleNamespace(x_root=right - 200, y_root=top.y_root + 15))
            drag.assert_called_once()

    def test_nav_rows_share_one_width_with_the_stage_at_high_scaling(self) -> None:
        root_scaling = float(self.root.tk.call("tk", "scaling"))
        for scaling in (2.0, 2.5):
            with self.subTest(scaling=scaling):
                scaled_root = tk.Tk()
                scaled_root.withdraw()
                previous_scaling = float(scaled_root.tk.call("tk", "scaling"))
                scaled_root.tk.call("tk", "scaling", scaling)
                try:
                    scaled = SettingsWindow(scaled_root, AppSettings(), Mock())
                    scaled.window.geometry("720x600")
                    scaled.window.update()
                    buttons = list(scaled.page_buttons.values())
                    faces = {button._size[0] for button in buttons}
                    widths = {button.winfo_width() for button in buttons}
                    self.assertEqual(len(faces), 1, faces)
                    self.assertEqual(len(widths), 1, widths)
                    stage = scaled.rail_preview
                    self.assertEqual(int(stage.cget("width")), widths.pop())
                    self.assertEqual(stage.winfo_rootx(), buttons[0].winfo_rootx())
                    for label, button in scaled.page_buttons.items():
                        # No row clips its label in the selected (widest) face.
                        line = scaled.fonts["control"].measure(button._icon_pad + label)
                        self.assertLessEqual(line + button._text_padding * 2, button._size[0], label)
                finally:
                    if "scaled" in locals():
                        scaled.close()
                        del scaled
                    self.root.tk.call("tk", "scaling", root_scaling)
                    scaled_root.tk.call("tk", "scaling", previous_scaling)
                    scaled_root.destroy()

    def test_selected_nav_row_is_bold_and_the_others_regular(self) -> None:
        view = self.settings_window
        view.show_page("Wardrobe")
        for label, button in view.page_buttons.items():
            expected = view.fonts["control" if label == "Wardrobe" else "nav"]
            self.assertEqual(str(button.cget("font")), str(expected), label)
        self.assertNotEqual(view.fonts["control"].actual("family") + view.fonts["control"].actual("weight"),
                            view.fonts["nav"].actual("family") + view.fonts["nav"].actual("weight"))

    def test_custom_actions_expose_button_accessibility_metadata(self) -> None:
        button = self.settings_window.footer_update_link
        self.assertEqual(button.cget("accessible_role"), "button")
        self.assertEqual(button.cget("accessible_name"), "Check for updates")
        self.assertEqual(button.cget("accessible_state"), "normal")
        button.configure(state="disabled")
        self.assertEqual(button.cget("accessible_state"), "disabled")

    def test_save_failure_is_remembered_for_the_next_save(self) -> None:
        self.on_save.side_effect = OSError("disk full")
        self.settings_window.enabled.set(not self.settings_window.enabled.get())
        self.assertFalse(self.settings_window._save())
        self.assertTrue(self.settings_window._save_failed)
        # The failed change is retried even though nothing changed since.
        self.on_save.side_effect = None
        self.on_save.reset_mock()
        self.assertTrue(self.settings_window._save())
        self.on_save.assert_called_once()

    def test_window_close_saves_pending_changes(self) -> None:
        self.settings_window.window.update()
        self.settings_window.enabled.set(False)
        self.settings_window._close_from_chrome()
        self.assertFalse(self.on_save.call_args.args[0].enabled)
        self.assertFalse(self.settings_window.window.winfo_exists())


@unittest.skipUnless(sys.platform == "win32", "the transparent build is Windows-only")
class SettingsWindowLoaderTests(unittest.TestCase):
    def setUp(self) -> None:
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk display is unavailable: {error}")
        self.root.withdraw()

        def destroy_root():
            for callback in self.root.tk.call("after", "info"):
                self.root.tk.call("after", "cancel", callback)
            self.root.destroy()
        self.addCleanup(destroy_root)
        self.view = SettingsWindow(self.root, AppSettings(), Mock())
        self.addCleanup(self.view.close)

    def loader_visible(self) -> bool:
        return bool(self.view.settings_loader.winfo_manager())

    def alpha(self) -> float:
        return float(self.view.window.attributes("-alpha"))

    def settle(self) -> None:
        settle_settings_window(self.view)

    def test_window_opens_transparent_and_appears_whole_without_loader(self) -> None:
        self.assertEqual(self.alpha(), 0.0)
        self.assertFalse(self.view._settings_built)

        self.settle()

        self.assertTrue(self.view._settings_built)
        self.assertTrue(self.view._window_revealed)
        self.assertFalse(self.loader_visible())
        self.assertIsNone(self.view._loader_delay_after_id)

    def test_window_fade_in_ends_fully_opaque(self) -> None:
        self.settle()
        while self.view._window_fade_after_id is not None:
            self.view._fade_window_in()
        self.assertEqual(self.alpha(), 1.0)

    def test_slow_load_reveals_window_early_with_loader(self) -> None:
        self.view._reveal_window_with_loader()

        self.assertTrue(self.view._window_revealed)
        self.assertTrue(self.loader_visible())

        self.settle()
        self.assertIsNotNone(self.view._loader_reveal_after_id)
        self.view._reveal_settings()
        self.assertFalse(self.loader_visible())
        self.assertIsNone(self.view._loader_after_id)

    def test_late_fallback_stands_down_once_cards_are_built(self) -> None:
        self.view.window.update()
        self.assertTrue(self.view._settings_loaded)
        revealed = self.view._window_revealed

        self.view._reveal_window_with_loader()

        self.assertEqual(self.view._window_revealed, revealed)

    def test_loader_steps_aside_for_other_pages_and_returns_mid_load(self) -> None:
        self.view.active_page.set("Metrics")
        self.view._switch_page()
        self.assertFalse(self.loader_visible())

        self.view.active_page.set("Settings")
        self.view._switch_page()
        self.assertTrue(self.loader_visible())

    def test_leaving_settings_before_it_appears_reveals_the_window(self) -> None:
        self.view.active_page.set("Metrics")
        self.view._switch_page()

        self.assertTrue(self.view._window_revealed)
        self.assertFalse(self.view._preview_hydration_paused)

    def test_loader_stays_away_once_settings_have_loaded(self) -> None:
        self.settle()
        for page in ("Metrics", "Settings"):
            self.view.active_page.set(page)
            self.view._switch_page()
        self.assertFalse(self.loader_visible())


@unittest.skipIf(sys.platform == "win32", "covers the visible build used off Windows")
class SettingsWindowVisibleLoaderTests(unittest.TestCase):
    def setUp(self) -> None:
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk display is unavailable: {error}")
        self.root.withdraw()

        def destroy_root():
            for callback in self.root.tk.call("after", "info"):
                self.root.tk.call("after", "cancel", callback)
            self.root.destroy()
        self.addCleanup(destroy_root)
        self.view = SettingsWindow(self.root, AppSettings(), Mock())
        self.addCleanup(self.view.close)

    def test_window_shows_at_once_with_loader_until_settled(self) -> None:
        self.assertTrue(self.view._window_revealed)
        self.assertTrue(self.view.settings_loader.winfo_manager())
        self.assertIsNone(self.view._loader_delay_after_id)

        settle_settings_window(self.view)
        self.assertTrue(self.view._settings_built)
        # The loader keeps its minimum on-screen time, then clears itself.
        deadline = time.monotonic() + 3
        while (self.view._loader_reveal_after_id is not None
               and time.monotonic() < deadline):
            self.view.window.update()
        self.assertFalse(self.view.settings_loader.winfo_manager())
