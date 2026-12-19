from __future__ import annotations

import unittest
from unittest.mock import Mock, patch

import cat_type
from cat_type import CatTypeApp
from macos_ui_windows import MacPermissionGuideWindow, guide_payload
from permission_guide import PRIMARY_LABELS, STATUS_COPY, STEPS


class FakeBridge:
    """Records what a window asks of the library, and plays back its events."""

    def __init__(self) -> None:
        self.opened: list[tuple[str, dict]] = []
        self.updates: list[tuple[int, dict]] = []
        self.shown: list[tuple[int, bool]] = []
        self.closed: list[int] = []
        self.handlers: dict[int, object] = {}
        self._next = 1

    def open(self, kind: str, payload: dict, on_event) -> int:
        handle = self._next
        self._next += 1
        self.opened.append((kind, payload))
        self.handlers[handle] = on_event
        return handle

    def update(self, handle: int, patch: dict) -> None:
        self.updates.append((handle, patch))

    def show(self, handle: int, *, activate: bool) -> None:
        self.shown.append((handle, activate))

    def close(self, handle: int) -> None:
        self.closed.append(handle)
        self.deliver({"event": "closed"}, handle)

    def deliver(self, event: dict, handle: int = 1) -> None:
        handler = self.handlers.get(handle)
        if handler is not None:
            if event.get("event") == "closed":
                self.handlers.pop(handle)
            handler(event)


class GuidePayloadTests(unittest.TestCase):
    def test_guide_payload_start(self) -> None:
        payload = guide_payload(granted=False, opened=False)

        self.assertEqual(payload["title"], "Set Up Cat Type")
        self.assertEqual(payload["heading"], "Let your cat see you type")
        self.assertEqual(payload["stage"], "start")
        self.assertEqual(payload["status"], STATUS_COPY["start"])
        self.assertEqual(payload["primary_label"], PRIMARY_LABELS["start"])
        self.assertEqual(payload["secondary_label"], "Not Now")
        self.assertEqual(payload["help_label"], "Having trouble?")
        self.assertEqual(
            [(step["title"], step["body"]) for step in payload["steps"]],
            [(title, body) for title, body in STEPS],
        )
        self.assertEqual([step["state"] for step in payload["steps"]], ["current", "todo", "todo"])

    def test_guide_payload_waiting(self) -> None:
        payload = guide_payload(granted=False, opened=True)

        self.assertEqual([step["state"] for step in payload["steps"]], ["done", "current", "todo"])
        self.assertEqual(payload["primary_label"], "Open System Settings Again")
        self.assertEqual(payload["status"], STATUS_COPY["waiting"])

    def test_guide_payload_granted_has_no_secondary(self) -> None:
        payload = guide_payload(granted=True, opened=True)

        self.assertEqual(payload["primary_label"], "Done")
        self.assertIsNone(payload["secondary_label"])


class MacPermissionGuideWindowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.bridge = FakeBridge()
        self.on_open_settings = Mock()
        self.on_help = Mock()
        self.on_close = Mock()

    def guide(self, *, granted: bool = False, opened: bool = False) -> MacPermissionGuideWindow:
        return MacPermissionGuideWindow(
            self.bridge,
            granted=granted,
            opened=opened,
            on_open_settings=self.on_open_settings,
            on_help=self.on_help,
            on_close=self.on_close,
        )

    def test_opens_a_guide_window(self) -> None:
        guide = self.guide()

        self.assertEqual(self.bridge.opened, [("guide", guide_payload(granted=False, opened=False))])
        self.assertTrue(guide.exists())

    def test_guide_primary_routes(self) -> None:
        guide = self.guide()

        self.bridge.deliver({"event": "open-system-settings"})
        self.on_open_settings.assert_called_once_with()
        self.bridge.deliver({"event": "help"})
        self.on_help.assert_called_once_with()
        self.bridge.deliver({"event": "closed"})
        self.on_close.assert_called_once_with()
        self.assertFalse(guide.exists())

    def test_done_and_not_now_close_the_window(self) -> None:
        guide = self.guide(granted=True, opened=True)

        self.bridge.deliver({"event": "done"})

        self.assertEqual(self.bridge.closed, [1])
        self.on_close.assert_called_once_with()
        self.assertFalse(guide.exists())

        other = MacPermissionGuideWindow(
            self.bridge, granted=False, opened=False,
            on_open_settings=Mock(), on_help=Mock(), on_close=Mock(),
        )
        self.bridge.deliver({"event": "not-now"}, handle=2)
        self.assertFalse(other.exists())

    def test_guide_set_status_sends_patch(self) -> None:
        guide = self.guide()

        guide.set_status(granted=True, opened=True)

        handle, patch = self.bridge.updates[-1]
        self.assertEqual(handle, 1)
        self.assertEqual(patch["stage"], "granted")
        self.assertEqual(patch["primary_label"], "Done")
        self.assertIn((1, True), self.bridge.shown)

    def test_set_status_with_same_stage_sends_nothing(self) -> None:
        guide = self.guide()

        guide.set_status(granted=False, opened=False)

        self.assertEqual(self.bridge.updates, [])

    def test_close_marks_gone_at_once_and_ignores_later_calls(self) -> None:
        guide = self.guide()

        guide.close()
        guide.close()
        guide.show(activate=True)
        guide.set_status(granted=True, opened=True)

        self.assertFalse(guide.exists())
        self.assertEqual(self.bridge.closed, [1])
        self.assertEqual(self.bridge.updates, [])
        self.assertEqual(self.bridge.shown, [])
        self.on_close.assert_called_once_with()


class GuideFactoryTests(unittest.TestCase):
    def make_app(self, bridge) -> CatTypeApp:
        app = CatTypeApp.__new__(CatTypeApp)
        app.root = Mock()
        app._swiftui_bridge = lambda: bridge
        return app

    def guide_options(self) -> dict:
        return dict(
            granted=False,
            opened=False,
            on_open_settings=Mock(),
            on_help=Mock(),
            on_close=Mock(),
            icon_path=None,
        )

    def test_factory_falls_back_to_tk(self) -> None:
        app = self.make_app(None)
        options = self.guide_options()
        with patch.object(cat_type, "PermissionGuideWindow") as tk_guide:
            guide = app._create_permission_guide(**options)

        tk_guide.assert_called_once_with(app.root, **options)
        self.assertIs(guide, tk_guide.return_value)

    def test_factory_picks_mac_when_bridge(self) -> None:
        bridge = FakeBridge()
        app = self.make_app(bridge)
        with patch.object(cat_type, "PermissionGuideWindow") as tk_guide:
            guide = app._create_permission_guide(**self.guide_options())

        tk_guide.assert_not_called()
        self.assertIsInstance(guide, MacPermissionGuideWindow)
        self.assertEqual(bridge.opened[0][0], "guide")

    def test_factory_falls_back_when_open_fails(self) -> None:
        bridge = FakeBridge()
        bridge.open = Mock(side_effect=RuntimeError("couldn't open"))
        app = self.make_app(bridge)
        options = self.guide_options()
        with patch.object(cat_type, "PermissionGuideWindow") as tk_guide, \
                patch("sys.stderr"):
            guide = app._create_permission_guide(**options)

        self.assertIs(guide, tk_guide.return_value)


if __name__ == "__main__":
    unittest.main()


from dataclasses import asdict  # noqa: E402

from auto_update import UpdateUiState  # noqa: E402
from cat_settings import AppSettings  # noqa: E402
from macos_ui_windows import MacSettingsWindow, settings_payload, update_action  # noqa: E402
from settings_copy import ROWS, SECTIONS  # noqa: E402
from usage_metrics import UsageMetrics  # noqa: E402


class UpdateActionTests(unittest.TestCase):
    def test_update_action_labels(self) -> None:
        def action(label, tone, *, enabled=True, busy=False, release_link=False):
            return {"label": label, "enabled": enabled, "busy": busy,
                    "tone": tone, "release_link": release_link}

        cases = [
            (None, "Ready", action("Check for updates", "link")),
            (UpdateUiState("idle", "Up to date"), "Up to date", action("Check for updates", "link")),
            (UpdateUiState("checking", "Checking"), "Checking",
             action("Checking for updates…", "busy", enabled=False, busy=True)),
            (UpdateUiState("available", "New", "1.2.3"), "New",
             action("Update to 1.2.3", "prominent", release_link=True)),
            (UpdateUiState("available", "Update failed: x", "1.2.3"), "Update failed: x",
             action("Update failed. Try again", "failed", release_link=True)),
            (UpdateUiState("downloading", "Downloading"), "Downloading",
             action("Downloading update…", "busy", enabled=False, busy=True)),
            (UpdateUiState("ready", "Ready", "1.2.3"), "Ready", action("Restart to update", "prominent")),
        ]
        for state, status, expected in cases:
            with self.subTest(phase=state.phase if state else None, status=status):
                self.assertEqual(update_action(state, status), expected)


class SettingsPayloadTests(unittest.TestCase):
    def test_payload_shape(self) -> None:
        payload = settings_payload(
            settings=AppSettings(),
            page="Settings",
            input_monitoring=None,
            update=update_action(None, ""),
            update_status="Ready",
            stage={},
            metrics={},
            wardrobe={},
        )

        self.assertEqual(payload["page"], "Settings")
        self.assertEqual(payload["settings"], asdict(AppSettings()))
        self.assertEqual(payload["sections"][0]["title"], SECTIONS[0][0])
        first_row = payload["sections"][0]["rows"][0]
        self.assertEqual(
            first_row,
            {"key": "enabled", "title": ROWS["enabled"][0], "subtitle": ROWS["enabled"][1]},
        )
        self.assertIn(["Mix it up", "alternate"], payload["options"]["cat_style"])
        self.assertIn(["Above · right", "above-right"], payload["options"]["placement"])
        self.assertIn("app_version", payload)
        self.assertIn("beta", payload)
        self.assertTrue(payload["privacy"].startswith("Privacy:"))


class MacSettingsWindowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.bridge = FakeBridge()
        self.on_save = Mock()
        self.on_close = Mock()
        self.on_check = Mock()
        self.on_release = Mock()
        self.on_request = Mock()

    def window(self, **options) -> MacSettingsWindow:
        defaults = dict(
            keystroke_count=10,
            usage_metrics=UsageMetrics(total_keystrokes=10),
            on_check_for_updates=self.on_check,
            on_open_release_page=self.on_release,
            update_status="Ready",
            on_close=self.on_close,
            requires_input_monitoring=True,
            input_monitoring_granted=False,
            on_request_input_monitoring=self.on_request,
        )
        defaults.update(options)
        return MacSettingsWindow(self.bridge, AppSettings(), self.on_save, **defaults)

    def test_opens_a_settings_window(self) -> None:
        window = self.window()

        kind, payload = self.bridge.opened[0]
        self.assertEqual(kind, "settings")
        self.assertEqual(payload["page"], "Settings")
        self.assertEqual(
            payload["input_monitoring"],
            {"granted": False, "hint": "Your cat needs this to notice your typing.",
             "action_label": "Set Up…", "action_enabled": True},
        )
        self.assertTrue(window.exists())

    def test_no_input_monitoring_row_when_not_required(self) -> None:
        self.window(requires_input_monitoring=False)
        self.assertIsNone(self.bridge.opened[0][1]["input_monitoring"])

    def test_settings_changed_saves_normalized(self) -> None:
        self.window()
        fields = asdict(AppSettings())
        fields["size_percent"] = 999
        fields["unknown"] = "ignored"

        self.bridge.deliver({"event": "settings-changed", "settings": fields})

        saved = self.on_save.call_args.args[0]
        self.assertEqual(saved.size_percent, 175)

    def test_save_oserror_is_logged_not_raised(self) -> None:
        self.on_save.side_effect = OSError("disk full")
        self.window()
        with patch("sys.stderr") as stderr:
            self.bridge.deliver({"event": "settings-changed", "settings": asdict(AppSettings())})
        self.assertTrue(stderr.write.called)

    def test_failed_save_is_retried_once_on_close(self) -> None:
        self.on_save.side_effect = [OSError("disk full"), None]
        self.window()
        fields = asdict(AppSettings())
        fields["sounds"] = True
        with patch("sys.stderr"):
            self.bridge.deliver({"event": "settings-changed", "settings": fields})

        self.bridge.deliver({"event": "closed"})

        self.assertEqual(self.on_save.call_count, 2)
        self.assertTrue(self.on_save.call_args.args[0].sounds)
        self.on_close.assert_called_once_with()

    def test_retry_on_close_never_raises(self) -> None:
        self.on_save.side_effect = OSError("disk full")
        self.window()
        with patch("sys.stderr"):
            self.bridge.deliver({"event": "settings-changed", "settings": asdict(AppSettings())})
            self.bridge.deliver({"event": "closed"})

        self.assertEqual(self.on_save.call_count, 2)
        self.on_close.assert_called_once_with()

    def test_close_reaches_on_close_whatever_the_retry_raises(self) -> None:
        # At quit the retry runs after the tray and sounds have stopped.
        self.on_save.side_effect = [OSError("disk full"), RuntimeError("tray stopped")]
        self.window()
        with patch("sys.stderr"):
            self.bridge.deliver({"event": "settings-changed", "settings": asdict(AppSettings())})
            self.bridge.deliver({"event": "closed"})

        self.on_close.assert_called_once_with()

    def test_no_retry_after_successful_save(self) -> None:
        self.window()
        self.bridge.deliver({"event": "settings-changed", "settings": asdict(AppSettings())})
        self.bridge.deliver({"event": "closed"})
        self.assertEqual(self.on_save.call_count, 1)

    def test_malformed_settings_event_is_ignored(self) -> None:
        self.window()
        with patch("sys.stderr"):
            self.bridge.deliver({"event": "settings-changed", "settings": {"size_percent": "big"}})
        self.on_save.assert_not_called()

    def test_set_enabled_sends_patch(self) -> None:
        window = self.window()

        window.set_enabled(False)

        handle, patch_ = self.bridge.updates[-1]
        # Only the changed key: a whole-settings patch would reset a slider
        # the person is still dragging.
        self.assertEqual(patch_, {"settings": {"enabled": False}})
        self.on_save.assert_not_called()

    def test_actions_route_to_callbacks(self) -> None:
        self.window()
        self.bridge.deliver({"event": "check-updates"})
        self.bridge.deliver({"event": "open-release-page"})
        self.bridge.deliver({"event": "request-input-monitoring"})
        self.on_check.assert_called_once_with()
        self.on_release.assert_called_once_with()
        self.on_request.assert_called_once_with()

    def test_set_update_state_sends_action(self) -> None:
        window = self.window()

        window.set_update_state(UpdateUiState("available", "New version", "2.0.0"))

        _handle, patch_ = self.bridge.updates[-1]
        self.assertEqual(patch_["update"]["label"], "Update to 2.0.0")
        self.assertEqual(patch_["update_status"], "New version")

    def test_set_update_status_checking(self) -> None:
        window = self.window()

        window.set_update_status("Checking for updates…", checking=True)

        _handle, patch_ = self.bridge.updates[-1]
        self.assertEqual(patch_["update"], {
            "label": "Checking for updates…", "enabled": False, "busy": True,
            "tone": "busy", "release_link": False,
        })

    def test_set_input_monitoring_status(self) -> None:
        window = self.window()

        window.set_input_monitoring_status(False, request_attempted=True)
        _handle, patch_ = self.bridge.updates[-1]
        self.assertEqual(patch_["input_monitoring"]["action_label"], "Show Setup Steps")

        window.set_input_monitoring_status(True)
        _handle, patch_ = self.bridge.updates[-1]
        self.assertTrue(patch_["input_monitoring"]["granted"])

    def test_show_page_and_show(self) -> None:
        window = self.window()

        window.show_page("Wardrobe")
        window.show()

        self.assertEqual(self.bridge.updates[-1][1]["page"], "Wardrobe")
        self.assertEqual(self.bridge.shown[-1], (1, True))

    def test_closed_calls_on_close_and_exists_false(self) -> None:
        window = self.window()

        self.bridge.deliver({"event": "closed"})

        self.on_close.assert_called_once_with()
        self.assertFalse(window.exists())
        window.set_enabled(True)
        window.show()
        self.assertEqual(self.bridge.updates, [])
        self.assertEqual(self.bridge.shown, [])


class MacAboutPageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.bridge = FakeBridge()

    def window(self, **options) -> MacSettingsWindow:
        return MacSettingsWindow(self.bridge, AppSettings(), Mock(), **options)

    def test_about_is_a_page_of_links(self) -> None:
        self.window(on_redeem_code=Mock())
        payload = self.bridge.opened[0][1]
        self.assertEqual(payload["pages"], ["Settings", "Metrics", "Wardrobe", "About"])
        about = payload["about_page"]
        # The title bar and footer already give the name and version.
        self.assertTrue({"heading", "version", "text"}.isdisjoint(about))
        self.assertEqual([link["icon"] for link in about["links"]], ["website", "help", "privacy", "news"])
        self.assertTrue(all(link["url"].startswith("https://") for link in about["links"]))
        self.assertTrue(about["codes_enabled"])

    def test_codes_are_offered_only_when_the_app_can_redeem_them(self) -> None:
        self.window()
        self.assertFalse(self.bridge.opened[0][1]["about_page"]["codes_enabled"])
        self.bridge.deliver({"event": "redeem-code", "code": "ANYTHING"})
        self.assertEqual(self.bridge.updates, [])

    def test_redeeming_reports_what_the_code_did(self) -> None:
        from achievements import Redemption
        from cat_accessories import ACCESSORY_BY_ID

        redeem = Mock(return_value=Redemption("unlocked", (ACCESSORY_BY_ID["monocle"],)))
        self.window(on_redeem_code=redeem)
        self.bridge.deliver({"event": "redeem-code", "code": "  some code "})
        redeem.assert_called_once_with("  some code ")
        self.assertEqual(self.bridge.updates[-1][1]["code_result"], {
            "status": "unlocked", "message": "Unlocked: Monocle. It's waiting in the Wardrobe.",
        })
        redeem.return_value = Redemption("unknown")
        self.bridge.deliver({"event": "redeem-code", "code": "nope"})
        self.assertEqual(self.bridge.updates[-1][1]["code_result"]["status"], "unknown")
        self.bridge.deliver({"event": "redeem-code", "code": 42})
        self.assertEqual(redeem.call_count, 2)

    def test_the_page_can_be_shown_by_name(self) -> None:
        window = self.window()
        window.show_page("About")
        self.assertEqual(self.bridge.updates[-1][1], {"page": "About"})


class RedeemFromAppTests(unittest.TestCase):
    def test_a_redeemed_gift_reaches_the_open_wardrobe(self) -> None:
        import tempfile
        from pathlib import Path
        from unittest.mock import patch as patch_
        import unlock_codes
        from achievements import AchievementStore, AchievementTracker

        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        app = CatTypeApp.__new__(CatTypeApp)
        app.achievement_tracker = AchievementTracker(
            AchievementStore(Path(directory.name) / "achievements.json"), UsageMetrics())
        app._settings_window = Mock()
        app._settings_window.exists.return_value = True
        with patch_.dict(unlock_codes.CODES, {unlock_codes.code_hash("MEWMEW"): ("monocle",)}):
            result = app.redeem_unlock_code("mew-mew")
            self.assertEqual(result.status, "unlocked")
            app._settings_window.update_unlocks.assert_called_once_with(
                app.achievement_tracker.unlocked, result.items)
            app._settings_window.update_unlocks.reset_mock()
            self.assertEqual(app.redeem_unlock_code("mewmew").status, "owned")
            app._settings_window.update_unlocks.assert_not_called()


class SwiftUIBridgeSelectionTests(unittest.TestCase):
    def test_app_doubles_never_load_the_library(self) -> None:
        app = CatTypeApp.__new__(CatTypeApp)
        app.root = Mock()
        with patch("macos_ui_bridge.load_bridge") as load:
            self.assertIsNone(app._swiftui_bridge())
        load.assert_not_called()

    def test_running_app_on_mac_loads_the_library(self) -> None:
        app = CatTypeApp.__new__(CatTypeApp)
        app.root = Mock()
        app._swiftui_windows = True
        with patch("macos_ui_bridge.load_bridge") as load:
            self.assertIs(app._swiftui_bridge(), load.return_value)


class MacQuitTests(unittest.TestCase):
    def test_system_quit_goes_through_the_apps_own_shutdown(self) -> None:
        # Log out, restart and Activity Monitor's Quit send a quit Apple event.
        # Tk's default is Tcl exit, which skips shutdown(), so the SwiftUI
        # crash marker stays behind and the next launch drops to Tk.
        import queue

        app = CatTypeApp.__new__(CatTypeApp)
        app.root = Mock()
        app.events = queue.Queue()

        app._install_macos_quit_handler()

        name, callback = app.root.createcommand.call_args.args
        self.assertEqual(name, "::tk::mac::Quit")
        callback()
        self.assertEqual(app.events.get_nowait().kind, "quit")


class SettingsFactoryTests(unittest.TestCase):
    def make_app(self, bridge) -> CatTypeApp:
        app = CatTypeApp.__new__(CatTypeApp)
        app.root = Mock()
        app._swiftui_bridge = lambda: bridge
        return app

    def test_factory_picks_mac_when_bridge(self) -> None:
        bridge = FakeBridge()
        app = self.make_app(bridge)
        app._ui_image_cache = FakeImageCache()
        with patch.object(cat_type, "SettingsWindow") as tk_window:
            window = app._create_settings_window(AppSettings(cat_style="gray"), Mock(), None)

        tk_window.assert_not_called()
        self.assertIsInstance(window, MacSettingsWindow)
        self.assertTrue(bridge.opened[0][1]["stage"]["frames"]["gray"])
        app.root.after_idle.assert_called()

    def test_factory_builds_image_cache_once(self) -> None:
        app = self.make_app(FakeBridge())
        with patch("ui_image_cache.StageImageCache") as cache_class:
            first = app._stage_image_cache()
            second = app._stage_image_cache()

        cache_class.assert_called_once_with(cat_type.ASSETS_ROOT)
        self.assertIs(first, second)

    def test_image_cache_failure_gives_no_art(self) -> None:
        app = self.make_app(FakeBridge())
        with patch("ui_image_cache.StageImageCache", side_effect=OSError("read-only")), \
                patch("sys.stderr"):
            self.assertIsNone(app._stage_image_cache())

    def test_any_error_building_the_mac_window_falls_back_to_tk(self) -> None:
        app = self.make_app(FakeBridge())
        app._ui_image_cache = FakeImageCache()
        with patch.object(cat_type, "SettingsWindow") as tk_window, \
                patch("macos_ui_windows.MacSettingsWindow", side_effect=KeyError("tooltip")), \
                patch("sys.stderr"):
            window = app._create_settings_window(AppSettings(), Mock(), None)

        self.assertIs(window, tk_window.return_value)

    def test_any_error_building_the_mac_guide_falls_back_to_tk(self) -> None:
        app = self.make_app(FakeBridge())
        with patch.object(cat_type, "PermissionGuideWindow") as tk_guide, \
                patch("macos_ui_windows.MacPermissionGuideWindow", side_effect=TypeError("payload")), \
                patch("sys.stderr"):
            guide = app._create_permission_guide(granted=False)

        self.assertIs(guide, tk_guide.return_value)

    def test_factory_falls_back_to_tk(self) -> None:
        app = self.make_app(None)
        save = Mock()
        with patch.object(cat_type, "SettingsWindow") as tk_window:
            window = app._create_settings_window(AppSettings(), save, None, keystroke_count=3)

        tk_window.assert_called_once_with(app.root, AppSettings(), save, None, keystroke_count=3)
        self.assertIs(window, tk_window.return_value)


from datetime import datetime, timedelta, timezone  # noqa: E402

from metrics_chart import chart_period, to_payload, totals  # noqa: E402

METRICS_NOW = datetime(2026, 12, 18, 9, 30, tzinfo=timezone(timedelta(hours=8)))


def sample_metrics() -> UsageMetrics:
    return UsageMetrics(
        total_keystrokes=5000,
        daily={"2026-12-18": 40, "2026-12-15": 300, "2026-11-20": 900},
        hourly={"2026-12-18T08": 40},
    )


class MacSettingsMetricsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.bridge = FakeBridge()

    def window(self, metrics: UsageMetrics) -> MacSettingsWindow:
        return MacSettingsWindow(
            self.bridge, AppSettings(), Mock(),
            usage_metrics=metrics, now=lambda: METRICS_NOW,
        )

    def test_initial_metrics_payload(self) -> None:
        metrics = sample_metrics()
        self.window(metrics)

        payload = self.bridge.opened[0][1]["metrics"]
        self.assertEqual(payload["range_days"], 7)
        self.assertEqual(payload["offset"], 0)
        self.assertEqual(payload["view"], "line")
        self.assertEqual(payload["totals"], totals(metrics, METRICS_NOW.date()))
        self.assertEqual(payload["chart"], to_payload(chart_period(metrics, 7, 0, METRICS_NOW)))

    def test_metrics_period_event_recomputes(self) -> None:
        metrics = sample_metrics()
        self.window(metrics)

        self.bridge.deliver({"event": "metrics-period", "range_days": 30, "offset": -1})

        _handle, patch_ = self.bridge.updates[-1]
        self.assertEqual(patch_["metrics"]["range_days"], 30)
        self.assertEqual(patch_["metrics"]["offset"], -1)
        self.assertEqual(
            patch_["metrics"]["chart"], to_payload(chart_period(metrics, 30, -1, METRICS_NOW))
        )

    def test_positive_offset_clamped_to_zero(self) -> None:
        self.window(sample_metrics())

        self.bridge.deliver({"event": "metrics-period", "range_days": 1, "offset": 3})

        self.assertEqual(self.bridge.updates[-1][1]["metrics"]["offset"], 0)

    def test_unknown_range_is_ignored(self) -> None:
        self.window(sample_metrics())

        self.bridge.deliver({"event": "metrics-period", "range_days": 5, "offset": 0})
        self.bridge.deliver({"event": "metrics-period", "range_days": "7", "offset": None})
        self.bridge.deliver({"event": "metrics-period", "range_days": True, "offset": 0})

        self.assertEqual(self.bridge.updates, [])

    def test_update_usage_metrics_sends_totals(self) -> None:
        window = self.window(UsageMetrics(total_keystrokes=1))
        newer = sample_metrics()

        window.update_usage_metrics(newer)

        _handle, patch_ = self.bridge.updates[-1]
        self.assertEqual(patch_["metrics"]["totals"], totals(newer, METRICS_NOW.date()))
        self.assertEqual(patch_["metrics"]["chart"], to_payload(chart_period(newer, 7, 0, METRICS_NOW)))

    def test_view_follows_saved_metrics_view(self) -> None:
        self.window(sample_metrics())
        fields = asdict(AppSettings())
        fields["metrics_view"] = "columns"

        self.bridge.deliver({"event": "settings-changed", "settings": fields})

        self.assertEqual(self.bridge.updates[-1][1]["metrics"]["view"], "columns")


from pathlib import Path  # noqa: E402

from achievements import progress  # noqa: E402
from cat_accessories import ACCESSORY_BY_ID, visible_accessories  # noqa: E402
from cat_settings import CAT_VARIANTS  # noqa: E402
from ui_image_cache import STAGE_POSES, STAGE_SEQUENCE  # noqa: E402
from wardrobe_view import tile_tooltip  # noqa: E402


class FakeImageCache:
    def __init__(self) -> None:
        self.rendered: set[tuple] = set()
        self.renders: list[tuple] = []

    @staticmethod
    def _key(variant, outfit, pose):
        return ("frame", variant, tuple(sorted(outfit.items())), pose)

    @staticmethod
    def _path(key) -> Path:
        return Path("/cache") / ("-".join(str(part) for part in key).replace("/", "_") + ".png")

    def frame(self, variant, outfit, pose):
        key = self._key(variant, outfit, pose)
        if key not in self.rendered:
            self.rendered.add(key)
            self.renders.append(key)
        return self._path(key)

    def cached_frame(self, variant, outfit, pose):
        key = self._key(variant, outfit, pose)
        return self._path(key) if key in self.rendered else None

    def thumbnail(self, item_id):
        key = ("item", item_id)
        if key not in self.rendered:
            self.rendered.add(key)
            self.renders.append(key)
        return self._path(key)

    def cached_thumbnail(self, item_id):
        key = ("item", item_id)
        return self._path(key) if key in self.rendered else None


class IdleQueue:
    def __init__(self) -> None:
        self.jobs: list = []

    def __call__(self, job) -> None:
        self.jobs.append(job)

    def run_one(self) -> None:
        self.jobs.pop(0)()

    def run_all(self, limit: int = 10_000) -> None:
        while self.jobs and limit:
            self.run_one()
            limit -= 1


UNLOCKED = {"ribbon-clip", "round-glasses", "beanie", "angel-wings"}


class MacSettingsWardrobeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.bridge = FakeBridge()
        self.cache = FakeImageCache()
        self.idle = IdleQueue()
        self.on_save = Mock()

    def window(self, settings: AppSettings | None = None, **options) -> MacSettingsWindow:
        defaults = dict(
            usage_metrics=UsageMetrics(total_keystrokes=600),
            unlocked_accessories=set(UNLOCKED),
            image_cache=self.cache,
            defer=self.idle,
            now=lambda: METRICS_NOW,
        )
        defaults.update(options)
        return MacSettingsWindow(
            self.bridge, settings or AppSettings(glasses="round-glasses"), self.on_save, **defaults
        )

    def payload(self) -> dict:
        return self.bridge.opened[0][1]

    def last(self, key: str):
        for _handle, patch_ in reversed(self.bridge.updates):
            if key in patch_:
                return patch_[key]
        return self.payload()[key]

    def test_stage_payload_for_one_style(self) -> None:
        self.window(AppSettings(cat_style="white", glasses="round-glasses", animations=False))

        stage = self.payload()["stage"]
        self.assertEqual(stage["variants"], ["white"])
        self.assertEqual(stage["sequence"], list(STAGE_SEQUENCE))
        self.assertFalse(stage["animate"])
        self.assertIsNone(stage["try_on"])
        outfit = AppSettings(glasses="round-glasses").outfit()
        self.assertEqual(
            stage["frames"]["white"],
            {pose: str(self.cache.frame("white", outfit, pose)) for pose in STAGE_POSES},
        )

    def test_alternate_style_fills_other_variants_when_idle(self) -> None:
        self.window()

        stage = self.payload()["stage"]
        self.assertEqual(stage["variants"], list(CAT_VARIANTS))
        self.assertEqual(list(stage["frames"]), [CAT_VARIANTS[0]], "only the first cat renders up front")

        self.idle.run_all()

        self.assertEqual(list(self.last("stage")["frames"]), list(CAT_VARIANTS))

    def test_stage_uses_only_unlocked_items(self) -> None:
        self.window(AppSettings(cat_style="gray", hat="crown", glasses="round-glasses"))

        outfit_hats = {key[2] for key in self.cache.renders if key[0] == "frame"}
        self.assertTrue(all(dict(outfit)["hat"] == "none" for outfit in outfit_hats))

    def test_wardrobe_payload_hides_secret_locked_items(self) -> None:
        self.window()

        ids = [item["id"] for slot in self.payload()["wardrobe"]["slots"] for item in slot["items"]]
        self.assertEqual(sorted(ids), sorted(item.id for item in visible_accessories(UNLOCKED)))
        self.assertIn("angel-wings", ids)
        self.assertNotIn("butterfly-wings", ids)

    def test_wardrobe_payload_states_and_tooltip(self) -> None:
        metrics = UsageMetrics(total_keystrokes=600)
        self.window(usage_metrics=metrics)

        slots = {slot["slot"]: slot for slot in self.payload()["wardrobe"]["slots"]}
        self.assertEqual(slots["glasses"]["label"], "Glasses")
        items = {item["id"]: item for slot in slots.values() for item in slot["items"]}
        self.assertEqual(items["round-glasses"]["state"], "worn")
        self.assertEqual(items["beanie"]["state"], "unlocked")
        self.assertEqual(items["bell-collar"]["state"], "locked")
        self.assertEqual(items["round-glasses"]["tooltip"],
                         tile_tooltip(ACCESSORY_BY_ID["round-glasses"], "equipped", None))
        self.assertEqual(items["beanie"]["tooltip"],
                         tile_tooltip(ACCESSORY_BY_ID["beanie"], "unlocked", None))
        bell = ACCESSORY_BY_ID["bell-collar"]
        self.assertEqual(items["bell-collar"]["tooltip"],
                         tile_tooltip(bell, "locked", (progress(bell, metrics), bell.target)))
        self.assertEqual(items["beanie"]["name"], "Beanie")
        self.assertFalse(items["beanie"]["is_new"])

    def test_thumbnails_arrive_when_idle(self) -> None:
        self.window()
        items = [item for slot in self.payload()["wardrobe"]["slots"] for item in slot["items"]]
        self.assertTrue(all(item["thumbnail"] is None for item in items))

        self.idle.run_all()

        items = [item for slot in self.last("wardrobe")["slots"] for item in slot["items"]]
        self.assertTrue(all(item["thumbnail"] for item in items))

    def test_try_on_cached_frame_sends_at_once(self) -> None:
        self.window(AppSettings(cat_style="gray"))
        outfit = {**AppSettings().outfit(), "hat": "beanie"}
        path = self.cache.frame("gray", outfit, "idle")

        self.bridge.deliver({"event": "try-on", "slot": "hat", "item": "beanie", "variant": "gray"})

        self.assertEqual(self.bridge.updates[-1][1], {"stage": {"try_on": str(path)}})

    def test_try_on_miss_renders_when_idle(self) -> None:
        self.window(AppSettings(cat_style="gray"))
        self.idle.jobs.clear()

        self.bridge.deliver({"event": "try-on", "slot": "hat", "item": "crown", "variant": "gray"})
        self.assertEqual(self.bridge.updates, [])
        self.idle.run_one()

        try_on = self.bridge.updates[-1][1]["stage"]["try_on"]
        self.assertIn("crown", try_on, "locked items can be tried on too")

    def test_try_on_render_arrives_after_leave_is_ignored(self) -> None:
        self.window(AppSettings(cat_style="gray"))
        self.idle.jobs.clear()

        self.bridge.deliver({"event": "try-on", "slot": "hat", "item": "crown", "variant": "gray"})
        self.bridge.deliver({"event": "try-on-ended"})
        self.idle.run_all()

        stage_patches = [patch_["stage"] for _handle, patch_ in self.bridge.updates if "stage" in patch_]
        self.assertEqual(stage_patches[-1], {"try_on": None})
        self.assertEqual([p for p in stage_patches if p.get("try_on")], [])

    def test_try_on_rejects_unknown_or_mismatched_items(self) -> None:
        self.window(AppSettings(cat_style="gray"))
        self.idle.jobs.clear()

        self.bridge.deliver({"event": "try-on", "slot": "hat", "item": "round-glasses", "variant": "gray"})
        self.bridge.deliver({"event": "try-on", "slot": "hat", "item": "nope", "variant": "gray"})
        self.bridge.deliver({"event": "try-on", "slot": "hat", "item": "beanie", "variant": "dog"})

        self.assertEqual(self.idle.jobs, [])
        self.assertEqual(self.bridge.updates, [])

    def test_mix_it_up_saves_mixed_outfit(self) -> None:
        self.window(choice=lambda options: options[-1])

        self.bridge.deliver({"event": "mix-it-up"})

        saved = self.on_save.call_args.args[0]
        self.assertEqual(saved.ears, "ribbon-clip")
        self.assertEqual(saved.hat, "beanie")
        self.assertEqual(saved.back, "angel-wings")
        self.assertEqual(self.last("settings")["hat"], "beanie")

    def test_wearing_an_item_refreshes_stage_and_wardrobe(self) -> None:
        self.window(AppSettings(cat_style="gray"))
        fields = asdict(AppSettings(cat_style="gray"))
        fields["hat"] = "beanie"

        self.bridge.deliver({"event": "settings-changed", "settings": fields})

        items = {item["id"]: item for slot in self.last("wardrobe")["slots"] for item in slot["items"]}
        self.assertEqual(items["beanie"]["state"], "worn")
        outfit = {**AppSettings().outfit(), "hat": "beanie"}
        self.assertEqual(self.last("stage")["frames"]["gray"]["idle"],
                         str(self.cache.frame("gray", outfit, "idle")))

    def test_new_unlock_sets_focus_item(self) -> None:
        window = self.window(newly_unlocked=(ACCESSORY_BY_ID["beanie"], ACCESSORY_BY_ID["ribbon-clip"]))
        self.assertIsNone(self.payload()["wardrobe"]["focus_item"])

        window.show_page("Wardrobe")

        wardrobe = self.last("wardrobe")
        self.assertEqual(wardrobe["focus_item"], "ribbon-clip", "the first new item in wardrobe order")
        items = {item["id"]: item for slot in wardrobe["slots"] for item in slot["items"]}
        self.assertTrue(items["beanie"]["is_new"])

    def test_wardrobe_page_prerenders_try_on_frames(self) -> None:
        self.window(AppSettings(cat_style="gray"))
        self.idle.run_all()
        before = len(self.cache.renders)

        self.bridge.deliver({"event": "page-changed", "page": "Wardrobe"})
        self.idle.run_all()

        outfit = AppSettings().outfit()
        for item in visible_accessories(UNLOCKED):
            self.assertIsNotNone(
                self.cache.cached_frame("gray", {**outfit, item.slot: item.id}, "idle"), item.id
            )
        self.assertGreater(len(self.cache.renders), before)

    def test_idle_work_stops_after_close(self) -> None:
        self.window()
        self.bridge.deliver({"event": "closed"})
        count = len(self.bridge.updates)

        self.idle.run_all()

        self.assertEqual(len(self.bridge.updates), count)

    def test_synchronous_art_opens_with_every_cat(self) -> None:
        self.window(defer=None)

        self.assertEqual(list(self.payload()["stage"]["frames"]), list(CAT_VARIANTS))
        items = [item for slot in self.last("wardrobe")["slots"] for item in slot["items"]]
        self.assertTrue(all(item["thumbnail"] for item in items))

    def test_without_image_cache_stage_is_empty(self) -> None:
        MacSettingsWindow(self.bridge, AppSettings(), Mock())
        self.assertEqual(self.payload()["stage"]["frames"], {})
