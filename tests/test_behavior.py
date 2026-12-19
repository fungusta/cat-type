import io
import queue
import sys
import unittest
from dataclasses import fields
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch

import cat_type
from cat_settings import AppSettings
from cat_type import (
    AppEvent,
    AnimationState,
    CaretSnapshot,
    CatTypeApp,
    KeyboardMonitor,
    MonitorArea,
    PointerLocator,
    ScreenRect,
    classify_portable_key,
    classify_windows_key,
    choose_overlay_position,
    overlay_window_position,
    burst_direction,
)
from cat_animation import AnimationDirector, FrameState
from overlay_frames import FrameCache
from cat_artwork import overlay_geometry
from cat_settings import VALID_PLACEMENTS
from usage_metrics import UsageMetrics


class FakePortableKey:
    def __init__(
        self,
        char: str | None = None,
        name: str | None = None,
        vk: int | None = None,
    ) -> None:
        self.char = char
        self.name = name
        self.vk = vk


class KeyboardClassificationTests(unittest.TestCase):
    def test_windows_keys_follow_the_physical_keyboard_split(self) -> None:
        cases = (
            ((0x51, 0, 0), "left"),       # Q
            ((0x54, 0, 0), "left"),       # T
            ((0x59, 0, 0), "right"),      # Y
            ((0x4D, 0, 0), "right"),      # M
            ((0x20, 0, 0), "both"),       # Space
            ((0x70, 0, 0), "left"),       # F1
            ((0x76, 0, 0), "right"),      # F7
            ((0x10, 0x2A, 0), "left"),    # Generic left Shift
            ((0x10, 0x36, 0), "right"),   # Generic right Shift
            ((0x11, 0, 0), "left"),       # Generic left Ctrl
            ((0x11, 0, 1), "right"),      # Extended right Ctrl
            ((0x25, 0, 0), "right"),      # Left-arrow key cluster
            ((0x60, 0, 0), "right"),      # Numpad 0
            ((0xAD, 0, 0), "alternate"),  # Media mute
        )

        for arguments, expected in cases:
            with self.subTest(arguments=arguments):
                self.assertEqual(classify_windows_key(*arguments), expected)

    def test_portable_keys_follow_the_physical_keyboard_split(self) -> None:
        cases = (
            (FakePortableKey(char="q"), "left"),
            (FakePortableKey(char="!"), "left"),
            (FakePortableKey(char="y"), "right"),
            (FakePortableKey(char="^"), "right"),
            (FakePortableKey(char=" "), "both"),
            (FakePortableKey(name="space"), "both"),
            (FakePortableKey(name="shift_l"), "left"),
            (FakePortableKey(name="shift_r"), "right"),
            (FakePortableKey(name="alt_gr"), "right"),
            (FakePortableKey(name="f6"), "left"),
            (FakePortableKey(name="f7"), "right"),
            (FakePortableKey(name="left"), "right"),
            (FakePortableKey(name="media_volume_up"), "alternate"),
        )

        with patch("cat_type.IS_MACOS", False):
            for key, expected in cases:
                with self.subTest(key=vars(key)):
                    self.assertEqual(classify_portable_key(key), expected)

    def test_enter_and_backspace_are_gestures_not_key_names(self) -> None:
        self.assertEqual(classify_windows_key(0x0D), "stomp")
        self.assertEqual(classify_windows_key(0x08), "erase")
        self.assertEqual(classify_portable_key(FakePortableKey(name="enter")), "stomp")
        self.assertEqual(classify_portable_key(FakePortableKey(name="backspace")), "erase")
        with patch("cat_type.IS_MACOS", False):
            self.assertEqual(
                classify_portable_key(FakePortableKey(char="\r")), "stomp"
            )

    def test_gestures_map_onto_existing_poses(self) -> None:
        state = AnimationState()
        state.record_key(1.0, "stomp")
        self.assertEqual(state.frame_name(1.01), "excited")
        state.record_key(2.0, "erase")
        self.assertEqual(state.frame_name(2.01), "tap-right")

    def test_shifted_semicolon_stays_on_the_right(self) -> None:
        with patch("cat_type.IS_MACOS", False):
            self.assertEqual(
                classify_portable_key(FakePortableKey(char=":")),
                "right",
            )

    def test_macos_keypad_metadata_takes_precedence_over_characters(self) -> None:
        keypad_keys = {
            0x41: ".",
            0x43: "*",
            0x45: "+",
            0x47: None,
            0x4B: "/",
            0x4C: "\r",
            0x4E: "-",
            0x51: "=",
            0x52: "0",
            0x53: "1",
            0x54: "2",
            0x55: "3",
            0x56: "4",
            0x57: "5",
            0x58: "6",
            0x59: "7",
            0x5B: "8",
            0x5C: "9",
        }

        with patch("cat_type.IS_MACOS", True):
            for vk, char in keypad_keys.items():
                with self.subTest(vk=vk, char=char):
                    self.assertEqual(
                        classify_portable_key(FakePortableKey(char=char, vk=vk)),
                        "right",
                    )

    def test_macos_paws_follow_key_position_on_the_keyboard(self) -> None:
        left = {
            "`": 0x32, "1": 0x12, "2": 0x13, "3": 0x14, "4": 0x15, "5": 0x17,
            "q": 0x0C, "w": 0x0D, "e": 0x0E, "r": 0x0F, "t": 0x11,
            "a": 0x00, "s": 0x01, "d": 0x02, "f": 0x03, "g": 0x05,
            "z": 0x06, "x": 0x07, "c": 0x08, "v": 0x09, "b": 0x0B,
            "ISO section": 0x0A,
        }
        right = {
            "6": 0x16, "7": 0x1A, "8": 0x1C, "9": 0x19, "0": 0x1D,
            "-": 0x1B, "=": 0x18,
            "y": 0x10, "u": 0x20, "i": 0x22, "o": 0x1F, "p": 0x23,
            "[": 0x21, "]": 0x1E, "\\": 0x2A,
            "h": 0x04, "j": 0x26, "k": 0x28, "l": 0x25, ";": 0x29, "'": 0x27,
            "n": 0x2D, "m": 0x2E, ",": 0x2B, ".": 0x2F, "/": 0x2C,
            "JIS yen": 0x5D, "JIS underscore": 0x5E,
        }

        with patch("cat_type.IS_MACOS", True):
            for paw, keys in (("left", left), ("right", right)):
                for label, vk in keys.items():
                    with self.subTest(key=label):
                        self.assertEqual(
                            classify_portable_key(FakePortableKey(vk=vk)), paw
                        )

    def test_macos_paws_never_read_the_typed_character(self) -> None:
        class CharacterlessKey:
            def __init__(self, vk: int) -> None:
                self.vk = vk
                self.name = None

            @property
            def char(self) -> str:
                raise AssertionError("the typed character was read")

        with patch("cat_type.IS_MACOS", True):
            # Y position, whatever character the layout would make of it.
            self.assertEqual(classify_portable_key(CharacterlessKey(0x10)), "right")
            self.assertEqual(classify_portable_key(CharacterlessKey(0x0C)), "left")
            self.assertEqual(
                classify_portable_key(CharacterlessKey(0x53)), "right"
            )  # keypad 1

    @unittest.skipUnless(sys.platform == "darwin", "macOS-only listener")
    def test_macos_listener_hands_over_key_positions_without_characters(
        self,
    ) -> None:
        import Quartz
        from pynput import keyboard
        from pynput.keyboard import _darwin

        listener_type = KeyboardMonitor._portable_listener_type(keyboard.Listener)
        self.assertIsNot(listener_type, keyboard.Listener)
        listener = listener_type.__new__(listener_type)

        def no_characters(*_args: object) -> object:
            raise AssertionError("pynput was asked for the typed character")

        cases = (
            (0x0C, None),  # Q position
            (0x10, None),  # Y position
            (0x31, keyboard.Key.space),
            (0x24, keyboard.Key.enter),
            (0x33, keyboard.Key.backspace),
        )
        with patch.object(_darwin, "CGEventKeyboardGetUnicodeString", no_characters):
            for vk, special in cases:
                with self.subTest(vk=vk):
                    event = Quartz.CGEventCreateKeyboardEvent(None, vk, True)
                    key = listener._event_to_key(event)
                    if special is not None:
                        self.assertIs(key, special)
                    else:
                        self.assertEqual(key.vk, vk)
                        self.assertIsNone(key.char)

    def test_macos_top_row_digits_keep_the_qwerty_split(self) -> None:
        with patch("cat_type.IS_MACOS", True):
            self.assertEqual(
                classify_portable_key(FakePortableKey(char="1", vk=0x12)),
                "left",
            )
            self.assertEqual(
                classify_portable_key(FakePortableKey(char="6", vk=0x16)),
                "right",
            )

    def test_app_event_carries_a_paw_action_but_no_key_identity(self) -> None:
        event = AppEvent("key", 12.5, "left")

        self.assertEqual(event.paw, "left")
        self.assertEqual(
            {field.name for field in fields(event)},
            {"kind", "happened_at", "paw"},
        )


class KeyboardMonitorEventTests(unittest.TestCase):
    def test_emitted_key_event_contains_only_time_and_paw(self) -> None:
        events: queue.SimpleQueue[AppEvent] = queue.SimpleQueue()
        monitor = KeyboardMonitor(events)

        monitor._emit_key("left", happened_at=12.5)

        self.assertEqual(events.get_nowait(), AppEvent("key", 12.5, "left"))

    @unittest.skipUnless(sys.platform.startswith("linux"), "Xorg-only behavior")
    def test_xorg_listener_replaces_every_keypad_keysym_with_one_marker(
        self,
    ) -> None:
        from pynput import keyboard
        from pynput.keyboard import _xorg

        if keyboard.Listener.__module__ != "pynput.keyboard._xorg":
            self.skipTest("pynput Xorg backend is not active")
        listener_type = KeyboardMonitor._portable_listener_type(keyboard.Listener)
        listener = listener_type.__new__(listener_type)

        markers = set()
        required_names = {
            "KP_1",
            "KP_Add",
            "KP_Begin",
            "KP_Down",
            "KP_Enter",
            "KP_F1",
            "KP_F2",
            "KP_F3",
            "KP_F4",
            "KP_Separator",
            "KP_Space",
            "KP_Tab",
        }
        self.assertLessEqual(required_names, _xorg.KEYPAD_KEYS.keys())
        keypad_keysyms = frozenset(_xorg.KEYPAD_KEYS.values())
        for keysym in keypad_keysyms:
            display = FakeXorgDisplay(keysym, keysym)
            event = SimpleNamespace(detail=87, state=0)

            with self.subTest(keysym=keysym):
                key = listener._event_to_key(display, event)
                self.assertTrue(key._cat_type_keypad)
                self.assertFalse(hasattr(key, "__dict__"))
                self.assertFalse(hasattr(key, "char"))
                self.assertFalse(hasattr(key, "name"))
                self.assertFalse(hasattr(key, "vk"))
                self.assertNotIn(
                    key,
                    {
                        keyboard.Key.ctrl,
                        keyboard.Key.ctrl_l,
                        keyboard.Key.ctrl_r,
                        keyboard.Key.alt,
                        keyboard.Key.alt_l,
                        keyboard.Key.alt_r,
                        keyboard.Key.alt_gr,
                    },
                )
                markers.add(key)
                self.assertEqual(classify_portable_key(key), "right")
        self.assertEqual(len(markers), 1)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Xorg-only behavior")
    def test_xorg_keypad_marker_survives_numlock_and_center_mapping(
        self,
    ) -> None:
        from pynput import keyboard
        from pynput.keyboard import _xorg

        if keyboard.Listener.__module__ != "pynput.keyboard._xorg":
            self.skipTest("pynput Xorg backend is not active")
        listener_type = KeyboardMonitor._portable_listener_type(keyboard.Listener)
        listener = listener_type.__new__(listener_type)
        numlock_mask = 0x02
        key_pairs = (
            ("KP_End", "KP_1"),
            ("KP_Begin", "KP_5"),
        )

        for off_name, on_name in key_pairs:
            display = FakeXorgDisplay(
                _xorg.KEYPAD_KEYS[off_name],
                _xorg.KEYPAD_KEYS[on_name],
                numlock_mask=numlock_mask,
            )
            for state in (0, numlock_mask):
                event = SimpleNamespace(detail=87, state=state)

                with self.subTest(
                    off_name=off_name,
                    on_name=on_name,
                    numlock=bool(state),
                ):
                    key = listener._event_to_key(display, event)
                    self.assertTrue(key._cat_type_keypad)
                    self.assertEqual(classify_portable_key(key), "right")

    @unittest.skipUnless(sys.platform.startswith("linux"), "Xorg-only behavior")
    def test_xorg_ordinary_qwerty_keys_keep_the_physical_split(self) -> None:
        from pynput import keyboard

        if keyboard.Listener.__module__ != "pynput.keyboard._xorg":
            self.skipTest("pynput Xorg backend is not active")
        listener_type = KeyboardMonitor._portable_listener_type(keyboard.Listener)
        listener = listener_type.__new__(listener_type)
        cases = (
            (ord("1"), "left"),
            (ord("6"), "right"),
            (ord("q"), "left"),
            (ord("y"), "right"),
        )
        for keysym, expected in cases:
            display = FakeXorgDisplay(keysym, keysym)
            event = SimpleNamespace(detail=10, state=0)

            with self.subTest(keysym=keysym):
                key = listener._event_to_key(display, event)
                self.assertEqual(classify_portable_key(key), expected)

    def test_ctrl_alt_q_is_ordinary_typing_not_quit(self) -> None:
        from pynput import keyboard

        events: queue.SimpleQueue[AppEvent] = queue.SimpleQueue()
        monitor = KeyboardMonitor(events)

        class PlaybackListener:
            def __init__(self, on_press: object) -> None:
                self.on_press = on_press

            def run(self) -> None:
                self.on_press(keyboard.Key.ctrl)
                self.on_press(keyboard.Key.alt_gr)
                self.on_press(keyboard.KeyCode.from_char("q"))

        with (
            patch.object(keyboard, "Listener", PlaybackListener),
            patch("cat_type.IS_MACOS", False),
        ):
            monitor._run_portable()

        emitted = []
        while not events.empty():
            event = events.get_nowait()
            emitted.append((event.kind, event.paw))
        self.assertEqual(
            emitted,
            [("key", "left"), ("key", "right"), ("key", "left")],
        )


class FakeXorgDisplay:
    def __init__(
        self,
        unshifted_keysym: int,
        shifted_keysym: int,
        numlock_mask: int = 0,
    ) -> None:
        self._keysyms = (unshifted_keysym, shifted_keysym)
        setattr(self, "__altgr_mask", 0)
        setattr(self, "__numlock_mask", numlock_mask)

    def keycode_to_keysym(self, _keycode: int, index: int) -> int:
        return self._keysyms[index & 1]


class CatTypeKeyActivityTests(unittest.TestCase):
    @staticmethod
    def make_app(enabled: bool = True) -> CatTypeApp:
        app = CatTypeApp.__new__(CatTypeApp)
        app.settings = AppSettings(enabled=enabled)
        app.animation = Mock()
        app.animation.is_visible.return_value = False
        app.tracker = Mock()
        app._anchor_position = (20, 30)
        app._last_key_at = 0.0
        app.keystroke_count = 0
        app._settings_window = None
        metrics = UsageMetrics()
        app.usage_tracker = Mock()
        app.usage_tracker.metrics = metrics

        def record_usage() -> UsageMetrics:
            metrics.record(
                datetime(2026, 8, 25, 10, tzinfo=timezone.utc)
            )
            return metrics

        app.usage_tracker.record.side_effect = record_usage
        return app

    def test_enabled_key_updates_animation_and_persistent_count(self) -> None:
        app = self.make_app()

        app._handle_key_activity(10.0, "left")

        self.assertEqual(app.keystroke_count, 1)
        self.assertIsNone(app._anchor_position)
        self.assertEqual(app._last_key_at, 10.0)
        app.animation.record_key.assert_called_once_with(10.0, "left")
        app.tracker.notify_activity.assert_called_once_with(10.0)
        self.assertEqual(app.usage_tracker.metrics.daily["2026-08-25"], 1)

    def test_disabled_key_does_not_increment_or_animate(self) -> None:
        app = self.make_app(enabled=False)

        app._handle_key_activity(10.0, "right")

        self.assertEqual(app.keystroke_count, 0)
        app.animation.record_key.assert_not_called()
        app.tracker.notify_activity.assert_not_called()

    def test_open_settings_counter_updates_live(self) -> None:
        app = self.make_app()
        settings_window = Mock()
        settings_window.window.winfo_exists.return_value = True
        app._settings_window = settings_window

        app._handle_key_activity(10.0, "both")

        settings_window.update_usage_metrics.assert_called_once()
        self.assertEqual(
            settings_window.update_usage_metrics.call_args.args[0].total_keystrokes,
            1,
        )

    def test_repeated_keydowns_count_individually(self) -> None:
        app = self.make_app()

        app._handle_key_activity(10.0, "right")
        app._handle_key_activity(10.1, "right")

        self.assertEqual(app.keystroke_count, 2)

    def test_open_settings_with_new_items_opens_the_wardrobe(self) -> None:
        app = self.make_app()
        app.root = Mock()
        app._unseen_achievements = {"round-glasses"}
        with (
            patch("cat_type.SettingsWindow") as settings_window,
            patch("cat_type.APP_ICON") as app_icon,
            patch("cat_type._macos_activation_policy_accessors_for_app", return_value=None),
        ):
            app_icon.exists.return_value = False
            app.open_settings()
        window = settings_window.return_value
        window.show_page.assert_called_once_with("Wardrobe")
        self.assertEqual(
            [item.id for item in settings_window.call_args.kwargs["newly_unlocked"]],
            ["round-glasses"],
        )
        self.assertEqual(app._unseen_achievements, set())

        # An open window is switched to the Wardrobe with the new items marked.
        window.reset_mock()
        window.window.winfo_exists.return_value = True
        app._unseen_achievements = {"crown"}
        app.open_settings()
        window.set_new_unlocks.assert_called_once()
        window.show_page.assert_called_once_with("Wardrobe")
        self.assertEqual(app._unseen_achievements, set())

        # Without unseen items the window keeps its current page.
        window.reset_mock()
        app.open_settings()
        window.show_page.assert_not_called()

    def test_open_settings_receives_the_persistent_metrics(self) -> None:
        app = self.make_app()
        app.root = Mock()
        app.keystroke_count = 42
        app.usage_tracker.metrics = UsageMetrics(total_keystrokes=42)

        with (
            patch("cat_type.SettingsWindow") as settings_window,
            patch("cat_type.APP_ICON") as app_icon,
            patch(
                "cat_type._macos_activation_policy_accessors_for_app",
                return_value=None,
            ) as activation_policy,
        ):
            app_icon.exists.return_value = False
            app.open_settings()

        activation_policy.assert_called_once_with()
        settings_window.assert_called_once()
        arguments, keywords = settings_window.call_args
        self.assertEqual(
            arguments,
            (app.root, app.settings, app.apply_settings, None),
        )
        self.assertEqual(keywords["keystroke_count"], 42)
        self.assertEqual(keywords["usage_metrics"].total_keystrokes, 42)
        self.assertEqual(
            keywords["update_status"],
            "Ready to check for updates.",
        )
        self.assertTrue(callable(keywords["on_check_for_updates"]))
        self.assertTrue(callable(keywords["on_open_release_page"]))
        with patch("cat_type.webbrowser.open") as open_browser:
            keywords["on_open_release_page"]()
        open_browser.assert_called_once_with(
            "https://github.com/fungusta/cat-type/releases/latest"
        )

    def test_run_uses_startup_feedback_without_recording_a_key(self) -> None:
        app = CatTypeApp.__new__(CatTypeApp)
        app._start_tray = Mock()
        app.keyboard = Mock()
        app.tracker = Mock()
        app.animation = Mock()
        app.root = Mock()
        app._tick = Mock()
        app._first_run = False
        app._platform_name = "linux"
        app.settings = AppSettings()
        app.usage_tracker = Mock()

        with patch("cat_type.time.monotonic", return_value=12.5):
            app.run()

        app.animation.show_startup.assert_called_once_with(12.5)
        app.animation.record_key.assert_not_called()
        app.tracker.notify_activity.assert_called_once_with(12.5)
        app.root.after.assert_any_call(
            app.USAGE_FLUSH_INTERVAL_MS,
            app._flush_usage_periodically,
        )

    def test_tray_settings_label_supports_pystray_and_updates_live(self) -> None:
        import pystray

        app = CatTypeApp.__new__(CatTypeApp)
        app._unseen_achievements = set()
        item = pystray.MenuItem(
            app._settings_menu_label,
            lambda _icon, _item: None,
        )

        self.assertEqual(item.text, "Settings…")
        app._unseen_achievements.add("ribbon-clip")
        self.assertEqual(item.text, "Settings… · New item")
        app._unseen_achievements.clear()
        self.assertEqual(item.text, "Settings…")

    def test_tray_labels_mark_unseen_unlocks_as_new_items(self) -> None:
        app = CatTypeApp.__new__(CatTypeApp)
        app._unseen_achievements = {"ribbon-clip"}
        self.assertEqual(app._settings_menu_label(None), "Settings… · New item")
        self.assertEqual(app._tray_title(), "Cat Type · New item")

    def test_macos_tray_visibility_is_initialized_on_the_main_thread(
        self,
    ) -> None:
        app = CatTypeApp.__new__(CatTypeApp)
        app.events = queue.SimpleQueue()
        app.settings = AppSettings(enabled=False)
        app._tray_icon = None
        app._tray_thread = None
        shared_application = object()
        ns_application = Mock()
        ns_application.sharedApplication.return_value = shared_application
        appkit = SimpleNamespace(NSApplication=ns_application)
        created_icons = []

        class FakeIcon:
            def __init__(self, *args: object, **options: object) -> None:
                self.args = args
                self.options = options
                self.visible = False
                self.detached_setup = None
                self.visible_during_setup = None
                created_icons.append(self)

            def run_detached(self, setup: object = None) -> None:
                self.detached_setup = setup
                if callable(setup):
                    setup(self)
                self.visible_during_setup = self.visible

        with (
            patch.object(cat_type, "IS_MACOS", True),
            patch.object(cat_type.Image, "open") as image_open,
            patch("pystray.Icon", FakeIcon),
            patch.dict(sys.modules, {"AppKit": appkit}),
        ):
            converted_image = (
                image_open.return_value.__enter__.return_value.convert.return_value
            )
            converted_image.copy.return_value = Mock()
            app._start_tray()

        self.assertEqual(len(created_icons), 1)
        icon = created_icons[0]
        self.assertIs(
            icon.options["darwin_nsapplication"],
            shared_application,
        )
        self.assertIsNotNone(icon.detached_setup)
        self.assertFalse(icon.visible_during_setup)
        self.assertTrue(icon.visible)

    def _run_app(self, *, granted: bool, first_run: bool = False) -> CatTypeApp:
        app = CatTypeApp.__new__(CatTypeApp)
        app._start_tray = Mock()
        app._ensure_activity_monitoring = Mock()
        app.tracker = Mock()
        app.animation = Mock()
        app.root = Mock()
        app._tick = Mock()
        app._first_run = first_run
        app._platform_name = "darwin"
        app._requires_input_monitoring = True
        app._input_monitoring_preflight = Mock(return_value=granted)
        app.settings = AppSettings(enabled=granted)
        app.usage_tracker = Mock()
        app.run()
        return app

    def test_macos_run_opens_setup_guide_until_access_is_granted(self) -> None:
        app = self._run_app(granted=False, first_run=True)

        app._ensure_activity_monitoring.assert_called_once_with()
        app.root.after.assert_any_call(400, app.open_permission_guide)
        self.assertNotIn(
            (400, app.open_settings),
            [call.args for call in app.root.after.call_args_list],
        )

    def test_macos_run_skips_setup_guide_once_access_is_granted(self) -> None:
        app = self._run_app(granted=True, first_run=True)

        app.root.after.assert_any_call(400, app.open_settings)
        self.assertNotIn(
            (400, app.open_permission_guide),
            [call.args for call in app.root.after.call_args_list],
        )

    def test_macos_setup_registers_then_opens_input_monitoring_pane(self) -> None:
        app = CatTypeApp.__new__(CatTypeApp)
        app._request_input_monitoring_access = Mock(return_value=False)
        app._open_input_monitoring_settings = Mock(return_value=True)

        app._start_input_monitoring_setup()

        app._request_input_monitoring_access.assert_called_once_with()
        app._open_input_monitoring_settings.assert_called_once_with()

    def test_macos_setup_skips_system_settings_when_already_granted(self) -> None:
        app = CatTypeApp.__new__(CatTypeApp)
        app._request_input_monitoring_access = Mock(return_value=True)
        app._open_input_monitoring_settings = Mock()

        app._start_input_monitoring_setup()

        app._open_input_monitoring_settings.assert_not_called()

    def test_macos_permission_updates_reach_the_setup_guide(self) -> None:
        app = CatTypeApp.__new__(CatTypeApp)
        app._input_monitoring_requested = True
        app._permission_guide = Mock()
        app._permission_guide.exists.return_value = True
        app._settings_window = None

        app._update_input_monitoring_ui(True)

        app._permission_guide.set_status.assert_called_once_with(
            granted=True,
            opened=True,
        )

    def test_closing_setup_guide_on_first_run_opens_settings(self) -> None:
        app = CatTypeApp.__new__(CatTypeApp)
        app._permission_guide = Mock()
        app._shutting_down = False
        app._first_run = True
        app.open_settings = Mock()

        app._permission_guide_closed()

        self.assertIsNone(app._permission_guide)
        self.assertFalse(app._first_run)
        app.open_settings.assert_called_once_with()

    def test_windows_and_linux_preserve_disabled_global_hotkey_listener(self) -> None:
        app = CatTypeApp.__new__(CatTypeApp)
        app.settings = AppSettings(enabled=False)
        app._requires_input_monitoring = False
        app._activity_monitoring_started = False
        app._tray_icon = None
        app.keyboard = Mock()
        app.tracker = Mock()

        app._ensure_activity_monitoring()

        app.keyboard.start.assert_called_once_with()
        app.tracker.start.assert_called_once_with()

    def test_macos_permission_request_enables_after_access(self) -> None:
        app = CatTypeApp.__new__(CatTypeApp)
        app.settings = AppSettings(enabled=False)
        app.settings_store = Mock()
        app.settings_store.save.side_effect = lambda value: value.normalized()
        app._requires_input_monitoring = True
        app._platform_name = "darwin"
        app._activity_monitoring_started = False
        app._input_monitoring_requested = False
        app._monitoring_permission_poll_id = None
        app._input_monitoring_preflight = Mock(return_value=False)
        app._input_monitoring_request = Mock(return_value=True)
        app._ensure_activity_monitoring = Mock()
        app._tray_icon = None
        app.root = Mock()
        app._settings_window = None
        app._hide = Mock()
        app._shutting_down = False

        self.assertTrue(app._request_input_monitoring_access())

        app._input_monitoring_request.assert_called_once_with()
        self.assertTrue(app.settings.enabled)
        app._ensure_activity_monitoring.assert_called_once_with()

    def test_macos_permission_denial_stays_disabled_and_polls(self) -> None:
        app = CatTypeApp.__new__(CatTypeApp)
        app.settings = AppSettings(enabled=False)
        app.settings_store = Mock()
        app.settings_store.save.side_effect = lambda value: value.normalized()
        app._requires_input_monitoring = True
        app._platform_name = "darwin"
        app._input_monitoring_requested = False
        app._monitoring_permission_poll_id = None
        app._input_monitoring_preflight = Mock(return_value=False)
        app._input_monitoring_request = Mock(return_value=False)
        app._ensure_activity_monitoring = Mock()
        app._tray_icon = None
        app.root = Mock()
        app.root.after.return_value = "permission-poll"
        app._settings_window = Mock()
        app._settings_window.window.winfo_exists.return_value = True
        app._hide = Mock()
        app._shutting_down = False

        self.assertFalse(app._request_input_monitoring_access())

        self.assertFalse(app.settings.enabled)
        app.root.after.assert_called_once_with(
            1000,
            app._poll_input_monitoring_permission,
        )
        app._settings_window.set_input_monitoring_status.assert_called_once_with(
            False,
            request_attempted=True,
        )
        app._ensure_activity_monitoring.assert_not_called()

    def test_macos_permission_poll_enables_after_system_settings(self) -> None:
        app = CatTypeApp.__new__(CatTypeApp)
        app.settings = AppSettings(enabled=False)
        app.settings_store = Mock()
        app.settings_store.save.side_effect = lambda value: value.normalized()
        app._requires_input_monitoring = True
        app._platform_name = "darwin"
        app._input_monitoring_requested = True
        app._monitoring_permission_poll_id = "permission-poll"
        app._input_monitoring_preflight = Mock(return_value=True)
        app._ensure_activity_monitoring = Mock()
        app._tray_icon = None
        app.root = Mock()
        app._settings_window = None
        app._hide = Mock()
        app._shutting_down = False

        app._poll_input_monitoring_permission()

        self.assertTrue(app.settings.enabled)
        self.assertFalse(app._input_monitoring_requested)
        app._ensure_activity_monitoring.assert_called_once_with()

    def test_macos_tray_title_indicates_monitoring_status(self) -> None:
        app = CatTypeApp.__new__(CatTypeApp)
        app._requires_input_monitoring = True
        app._activity_monitoring_started = False
        app.settings = AppSettings(enabled=True)

        self.assertEqual(
            app._tray_title(),
            "Cat Type — Input monitoring paused",
        )

        app._activity_monitoring_started = True

        self.assertEqual(
            app._tray_title(),
            "Cat Type — Input monitoring active",
        )

    def test_macos_enabled_menu_opens_setup_guide_without_access(self) -> None:
        app = CatTypeApp.__new__(CatTypeApp)
        app.settings = AppSettings(enabled=False)
        app._requires_input_monitoring = True
        app._platform_name = "darwin"
        app._input_monitoring_preflight = Mock(return_value=False)
        app.open_permission_guide = Mock()
        app.apply_settings = Mock()

        app._set_enabled(True)

        app.open_permission_guide.assert_called_once_with()
        app.apply_settings.assert_not_called()

    def test_periodic_usage_flush_reschedules_while_app_is_running(self) -> None:
        app = CatTypeApp.__new__(CatTypeApp)
        app.usage_tracker = Mock()
        app.root = Mock()
        app.root.winfo_exists.return_value = True
        app._shutting_down = False

        app._flush_usage_periodically()

        app.usage_tracker.flush.assert_called_once_with()
        app.root.after.assert_called_once_with(
            app.USAGE_FLUSH_INTERVAL_MS,
            app._flush_usage_periodically,
        )


class OverlayAnimationWiringTests(unittest.TestCase):
    @staticmethod
    def make_app(animations: bool = True) -> CatTypeApp:
        app = CatTypeApp.__new__(CatTypeApp)
        app.settings = AppSettings(animations=animations)
        app.animation = AnimationState(hide_after=1.5)
        app.director = AnimationDirector({})
        return app

    def test_the_cat_pops_out_with_the_pop_in_backwards_then_hides(self) -> None:
        app = self.make_app()
        app.director.appear(10.0)
        app.animation.record_key(10.0, "left")
        # Seen until 11.5; the 0.09s pop-out starts at 11.41.
        self.assertEqual(app._frame_state(11.40).squash, 0)
        self.assertEqual(
            [app._frame_state(t).squash for t in (11.42, 11.45, 11.48)],
            [3, 2, 1],
        )
        self.assertTrue(app.animation.is_visible(11.49))
        self.assertFalse(app.animation.is_visible(11.5))

    def test_a_key_during_the_pop_out_brings_the_cat_back(self) -> None:
        app = self.make_app()
        app.director.appear(10.0)
        app.animation.record_key(10.0, "left")
        self.assertEqual(app._frame_state(11.45).squash, 2)
        app.animation.record_key(11.46, "left")
        self.assertIsNone(app.animation.leaving(11.47))
        self.assertEqual(app._frame_state(11.47).squash, 0)

    def test_without_animations_the_cat_leaves_without_a_pop_out(self) -> None:
        app = self.make_app(animations=False)
        self.assertEqual(app._pop_out_seconds(), 0.0)
        app.animation = AnimationState(hide_after=1.5, pop_out_seconds=0.0)
        app.animation.record_key(10.0, "left")
        self.assertIsNone(app.animation.leaving(11.49))
        self.assertFalse(app.animation.is_visible(11.5))

    def test_frame_state_follows_the_director(self) -> None:
        app = self.make_app()
        app.director.appear(10.0)
        app.animation.record_key(11.0, "stomp")
        app.director.record_key(11.0, "stomp")
        self.assertEqual(
            app._frame_state(11.01), FrameState(pose="excited", squash=4)
        )

    def test_the_cat_stays_up_until_a_started_burst_finishes(self) -> None:
        app = self.make_app()
        app.animation = AnimationState(hide_after=0.3, pop_out_seconds=0.2)
        app.director = AnimationDirector({"hat": "wizard-hat"})
        app.director.appear(10.0)
        app.animation.record_key(11.6, "stomp")
        app.director.record_key(11.6, "stomp")
        self.assertEqual(app._frame_state(11.6).burst, "wizard-hat")
        # Without a keep the cat pops out at 11.7 and hides at 11.9; the
        # sparkles (6 frames at 12 fps) end at 12.1.
        self.assertIsNone(app.animation.leaving(12.05))
        self.assertTrue(app.animation.is_visible(12.2))
        self.assertFalse(app.animation.is_visible(12.35))

    def test_frame_state_is_still_when_animations_are_off(self) -> None:
        app = self.make_app(animations=False)
        app.director.appear(10.0)
        app.animation.record_key(10.0, "stomp")
        app.director.record_key(10.0, "stomp")
        self.assertEqual(app._frame_state(10.01), FrameState(pose="excited"))

    def test_key_activity_reaches_the_director(self) -> None:
        app = CatTypeKeyActivityTests.make_app()
        app.director = Mock()
        app._handle_key_activity(10.0, "erase")
        app.director.record_key.assert_called_once_with(10.0, "erase")

    def test_warming_renders_bytes_without_holding_pictures(self) -> None:
        import cat_artwork
        from overlay_frames import FrameCache

        app = self.make_app()
        app.director = AnimationDirector({"back": "dragon-wings"})
        app.director.appear(10.0)
        app.cat_size = 30
        app._active_variant = "gray"
        app._shutting_down = False
        app._macos_overlay_surface = None
        app.root = Mock()
        app.animated_frames = FrameCache(lambda variant, state: object(), capacity=4)
        cat_artwork._cached_vector_png.cache_clear()
        app._warm_animated_frames()
        while app.root.after_idle.called:
            app.root.after_idle.reset_mock()
            app._warm_step()
        self.assertEqual(app.animated_frames.renders, 0, "no decoded pictures to evict")
        likely = [s for s in app.director.likely_states() if not s.still]
        self.assertGreaterEqual(cat_artwork._cached_vector_png.cache_info().currsize, len(likely))

    def test_bursts_point_away_from_the_caret(self) -> None:
        caret = ScreenRect(400, 300, 402, 320)
        area = ScreenRect(0, 0, 1920, 1080)
        expected = {
            "above-right": ("right", False),
            "above-left": ("left", False),
            "below-right": ("right", True),
            "below-left": ("left", True),
        }
        for placement, direction in expected.items():
            with self.subTest(placement=placement):
                x, y = overlay_window_position(caret, 120, area, placement)
                self.assertEqual(burst_direction(caret, (x, y), 120), direction)


class OpaqueRunTests(unittest.TestCase):
    def test_runs_match_a_pixel_by_pixel_scan(self) -> None:
        from PIL import Image

        from cat_type import ASSETS_ROOT, opaque_runs
        from cat_artwork import load_frame
        from cat_animation import FrameState as State

        frame = load_frame(
            ASSETS_ROOT, "gray", "tap-left", 150, color_key_safe=True, margin=True,
            state=State(pose="tap-left", eyes="blink"), back="dragon-wings", hat="crown",
        )
        alpha = frame.getchannel("A")
        expected, pixels = [], alpha.load()
        for y in range(alpha.height):
            start = None
            for x in range(alpha.width + 1):
                opaque = x < alpha.width and pixels[x, y] > 0
                if opaque and start is None:
                    start = x
                elif not opaque and start is not None:
                    expected.append((start, y, x - start, 1))
                    start = None
        self.assertEqual(opaque_runs(alpha), expected)
        self.assertEqual(opaque_runs(Image.new("L", (5, 3))), [])
        self.assertEqual(opaque_runs(Image.new("L", (5, 2), 9)), [(0, 0, 5, 1), (0, 1, 5, 1)])


class CatTypeTickRenderingTests(unittest.TestCase):
    @staticmethod
    def make_app(
        *,
        overlay_visible: bool,
        snapshot: CaretSnapshot,
    ) -> CatTypeApp:
        app = CatTypeApp.__new__(CatTypeApp)
        app._shutdown_signal = None
        app.root = Mock()
        app.root.winfo_exists.return_value = True
        app._drain_update_events = Mock()
        app._shutting_down = False
        app._hook_failed = False
        app.settings = AppSettings(
            enabled=True,
            hold_seconds=1.5,
        )
        app.animation = AnimationState(
            hide_after=1.5,
        )
        app.animation.record_key(10.0, "left")
        app.events = queue.SimpleQueue()
        app.events.put(AppEvent("key", 10.10, "right"))
        app.keystroke_count = 1
        app._last_key_at = 10.0
        app._anchor_position = (100, 100) if overlay_visible else None
        app._overlay_visible = overlay_visible
        app._settings_window = None
        app.tracker = Mock()
        app.tracker.snapshot.return_value = snapshot
        app._show = Mock()
        app._hide = Mock()
        return app

    def test_visible_overlay_survives_briefly_stale_snapshot(self) -> None:
        snapshot = CaretSnapshot(
            captured_at=10.04,
            rect=ScreenRect(500, 300, 502, 320),
            source="test",
        )
        app = self.make_app(overlay_visible=True, snapshot=snapshot)

        with patch("cat_type.time.monotonic", return_value=10.11):
            app._tick()

        app._show.assert_called_once_with(snapshot, 10.11)
        app._hide.assert_not_called()

    def test_visible_overlay_without_anchor_waits_for_fresh_snapshot(self) -> None:
        snapshot = CaretSnapshot(
            captured_at=10.04,
            rect=ScreenRect(500, 300, 502, 320),
            source="test",
        )
        app = self.make_app(overlay_visible=True, snapshot=snapshot)
        app._anchor_position = None

        with patch("cat_type.time.monotonic", return_value=10.11):
            app._tick()

        app._show.assert_not_called()
        app._hide.assert_called_once_with(reset_anchor=False)

    def test_visible_overlay_rejects_stalled_old_snapshot(self) -> None:
        snapshot = CaretSnapshot(
            captured_at=9.0,
            rect=ScreenRect(500, 300, 502, 320),
            source="test",
        )
        app = self.make_app(overlay_visible=True, snapshot=snapshot)

        with patch("cat_type.time.monotonic", return_value=10.11):
            app._tick()

        app._show.assert_not_called()
        app._hide.assert_called_once_with(reset_anchor=False)

    def test_hidden_overlay_still_waits_for_fresh_snapshot(self) -> None:
        snapshot = CaretSnapshot(
            captured_at=10.04,
            rect=ScreenRect(500, 300, 502, 320),
            source="test",
        )
        app = self.make_app(overlay_visible=False, snapshot=snapshot)

        with patch("cat_type.time.monotonic", return_value=10.11):
            app._tick()

        app._show.assert_not_called()
        app._hide.assert_called_once_with(reset_anchor=False)

    def test_password_snapshot_hides_visible_overlay(self) -> None:
        snapshot = CaretSnapshot(
            captured_at=10.04,
            rect=None,
            is_password=True,
            source="uia-password",
        )
        app = self.make_app(overlay_visible=True, snapshot=snapshot)

        with patch("cat_type.time.monotonic", return_value=10.11):
            app._tick()

        app._show.assert_not_called()
        app._hide.assert_called_once_with(reset_anchor=True)


class AlreadyRunningMessageTests(unittest.TestCase):
    def test_points_to_the_menu_bar_on_macos(self):
        with patch("cat_type.IS_MACOS", True):
            message = cat_type.already_running_message()
        self.assertIn("in the menu bar", message)
        self.assertNotIn("system tray", message)

    def test_points_to_the_system_tray_elsewhere(self):
        with patch("cat_type.IS_MACOS", False):
            self.assertIn("in the system tray", cat_type.already_running_message())


class PointerLocatorTests(unittest.TestCase):
    def test_every_platform_anchors_at_the_live_pointer(self) -> None:
        platforms = (
            ("windows", True, False),
            ("macos", False, True),
            ("linux", False, False),
        )
        pointer = ScreenRect(320, 240, 322, 260)
        for name, is_windows, is_macos in platforms:
            locator = PointerLocator()
            with (
                self.subTest(platform=name),
                patch("cat_type.IS_WINDOWS", is_windows),
                patch("cat_type.IS_MACOS", is_macos),
                patch.object(
                    locator, "_focused_field_is_password", return_value=False
                ),
                patch.object(locator, "_locate_pointer", return_value=pointer),
            ):
                snapshot = locator.locate()

                self.assertEqual(snapshot.rect, pointer)
                self.assertEqual(snapshot.source, "pointer")
                self.assertFalse(snapshot.is_password)

    def test_windows_no_longer_reads_the_text_caret(self) -> None:
        self.assertFalse(hasattr(PointerLocator, "_locate_with_uia"))
        self.assertFalse(hasattr(PointerLocator, "_locate_with_win32"))
        self.assertFalse(hasattr(PointerLocator, "_rect_from_uia_range"))
        self.assertFalse(hasattr(cat_type, "GUITHREADINFO"))

    def test_windows_password_field_hides_the_cat(self) -> None:
        locator = PointerLocator()

        with (
            patch("cat_type.IS_WINDOWS", True),
            patch.object(
                locator, "_focused_field_is_password", return_value=True
            ),
            patch.object(locator, "_locate_pointer") as locate_pointer,
        ):
            snapshot = locator.locate()

        self.assertTrue(snapshot.is_password)
        self.assertIsNone(snapshot.rect)
        self.assertEqual(snapshot.source, "uia-password")
        locate_pointer.assert_not_called()

    def test_password_check_only_runs_on_windows(self) -> None:
        locator = PointerLocator()

        with (
            patch("cat_type.IS_WINDOWS", False),
            patch.object(locator, "_focused_field_is_password") as is_password,
            patch.object(
                locator,
                "_locate_pointer",
                return_value=ScreenRect(1, 2, 3, 22),
            ),
        ):
            locator.locate()

        is_password.assert_not_called()

    def test_password_check_reads_the_focused_element_flag(self) -> None:
        locator = PointerLocator()
        element = SimpleNamespace(CurrentIsPassword=1)
        locator._automation = Mock()
        locator._automation.GetFocusedElement.return_value = element

        self.assertTrue(locator._focused_field_is_password())
        element.CurrentIsPassword = 0
        self.assertFalse(locator._focused_field_is_password())

    def test_password_check_is_false_without_ui_automation(self) -> None:
        self.assertFalse(PointerLocator()._focused_field_is_password())

    def test_password_check_failure_is_treated_as_not_a_password(self) -> None:
        locator = PointerLocator()
        locator._automation = Mock()
        locator._automation.GetFocusedElement.side_effect = OSError("gone")

        self.assertFalse(locator._focused_field_is_password())

    def test_no_pointer_means_no_anchor(self) -> None:
        locator = PointerLocator()

        with (
            patch("cat_type.IS_WINDOWS", False),
            patch.object(locator, "_locate_pointer", return_value=None),
        ):
            snapshot = locator.locate()

        self.assertIsNone(snapshot.rect)
        self.assertEqual(snapshot.source, "none")

    def test_pointer_coordinates_are_rounded_to_a_small_anchor_rect(self) -> None:
        locator = PointerLocator()
        controller = Mock()
        controller.position = (123.6, 456.2)

        with patch("pynput.mouse.Controller", return_value=controller):
            rect = locator._locate_pointer()

        self.assertEqual(rect, ScreenRect(124, 456, 126, 476))

    def test_pointer_failure_returns_no_position(self) -> None:
        locator = PointerLocator()

        with patch(
            "pynput.mouse.Controller",
            side_effect=RuntimeError("pointer unavailable"),
        ):
            rect = locator._locate_pointer()

        self.assertIsNone(rect)

    def test_pointer_failure_logs_only_in_debug_mode(self) -> None:
        for debug, expected in ((False, ""), (True, "Pointer lookup failed")):
            locator = PointerLocator(debug=debug)
            error_output = io.StringIO()

            with (
                patch(
                    "pynput.mouse.Controller",
                    side_effect=RuntimeError("pointer unavailable"),
                ),
                patch("sys.stderr", error_output),
            ):
                locator._locate_pointer()

            with self.subTest(debug=debug):
                self.assertIn(expected, error_output.getvalue())
                if not debug:
                    self.assertEqual(error_output.getvalue(), "")


class PortableWorkAreaTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux-only check")
    def test_linux_provider_reads_host_monitor(self) -> None:
        areas = cat_type._linux_monitor_areas()

        self.assertTrue(areas)
        self.assertTrue(
            all(
                area.bounds.width > 0 and area.bounds.height > 0
                for area in areas
            )
        )

    @unittest.skipUnless(sys.platform == "darwin", "macOS-only check")
    def test_macos_provider_reads_each_connected_screen(self) -> None:
        from AppKit import NSScreen

        screens = NSScreen.screens()
        areas = cat_type._macos_monitor_areas()

        self.assertTrue(screens)
        self.assertEqual(len(areas), len(screens))

    def test_pointer_uses_its_secondary_monitor_bounds(self) -> None:
        primary = ScreenRect(0, 0, 1920, 1080)
        secondary = ScreenRect(-1280, 0, 0, 1024)

        with (
            patch("cat_type.IS_WINDOWS", False),
            patch("cat_type.IS_MACOS", False),
            patch("cat_type.IS_LINUX", True),
            patch(
                "cat_type._linux_monitor_areas",
                return_value=(
                    MonitorArea(primary, primary),
                    MonitorArea(secondary, secondary),
                ),
                create=True,
            ),
        ):
            area = cat_type.work_area_for(
                ScreenRect(-10, 500, -8, 520)
            )

        self.assertEqual(area, secondary)

    def test_shared_edge_belongs_to_monitor_starting_at_that_edge(self) -> None:
        primary = ScreenRect(0, 0, 1920, 1080)
        secondary = ScreenRect(1920, 0, 3200, 1024)

        area = cat_type._nearest_work_area(
            ScreenRect(1920, 500, 1922, 520),
            (
                MonitorArea(primary, primary),
                MonitorArea(secondary, secondary),
            ),
        )

        self.assertEqual(area, secondary)

    def test_macos_excluded_strip_still_belongs_to_its_screen(self) -> None:
        primary_bounds = ScreenRect(0, 0, 1920, 1080)
        primary_work = ScreenRect(0, 25, 1920, 1080)
        secondary_bounds = ScreenRect(1920, 0, 3200, 1024)
        secondary_work = ScreenRect(1920, 0, 3200, 1024)

        area = cat_type._nearest_work_area(
            ScreenRect(1919, 5, 1921, 25),
            (
                MonitorArea(primary_bounds, primary_work),
                MonitorArea(secondary_bounds, secondary_work),
            ),
        )

        self.assertEqual(area, primary_work)

    def test_linux_reads_active_xrandr_monitor_rectangles(self) -> None:
        monitors = (
            SimpleNamespace(
                x=0,
                y=0,
                width_in_pixels=1920,
                height_in_pixels=1080,
            ),
            SimpleNamespace(
                x=-1280,
                y=0,
                width_in_pixels=1280,
                height_in_pixels=1024,
            ),
        )
        connection = Mock()
        root = connection.screen.return_value.root
        request = root.xrandr_get_monitors.return_value
        request.monitors = monitors
        display_module = SimpleNamespace(
            Display=Mock(return_value=connection)
        )
        xlib_module = SimpleNamespace(display=display_module)

        with patch.dict(
            sys.modules,
            {"Xlib": xlib_module, "Xlib.display": display_module},
        ):
            areas = cat_type._linux_monitor_areas()

        self.assertEqual(
            areas,
            (
                MonitorArea(
                    ScreenRect(0, 0, 1920, 1080),
                    ScreenRect(0, 0, 1920, 1080),
                ),
                MonitorArea(
                    ScreenRect(-1280, 0, 0, 1024),
                    ScreenRect(-1280, 0, 0, 1024),
                ),
            ),
        )
        connection.close.assert_called_once_with()

    def test_macos_converts_visible_frames_to_pointer_coordinates(self) -> None:
        def frame(x: int, y: int, width: int, height: int) -> object:
            return SimpleNamespace(
                origin=SimpleNamespace(x=x, y=y),
                size=SimpleNamespace(width=width, height=height),
            )

        screens = (
            Mock(
                frame=Mock(return_value=frame(0, 0, 1920, 1080)),
                visibleFrame=Mock(return_value=frame(0, 0, 1920, 1055)),
            ),
            Mock(
                frame=Mock(return_value=frame(-1280, 0, 1280, 1024)),
                visibleFrame=Mock(
                    return_value=frame(-1280, 0, 1280, 1024)
                )
            ),
        )
        appkit = SimpleNamespace(
            NSScreen=SimpleNamespace(screens=Mock(return_value=screens))
        )
        quartz = SimpleNamespace(
            CGDisplayPixelsHigh=Mock(return_value=1080)
        )

        with patch.dict(
            sys.modules,
            {"AppKit": appkit, "Quartz": quartz},
        ):
            areas = cat_type._macos_monitor_areas()

        self.assertEqual(
            areas,
            (
                MonitorArea(
                    ScreenRect(0, 0, 1920, 1080),
                    ScreenRect(0, 25, 1920, 1080),
                ),
                MonitorArea(
                    ScreenRect(-1280, 56, 0, 1080),
                    ScreenRect(-1280, 56, 0, 1080),
                ),
            ),
        )
        quartz.CGDisplayPixelsHigh.assert_called_once_with(0)


class OverlayPositionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.work = ScreenRect(0, 0, 1920, 1040)

    def test_prefers_above_and_right_of_caret(self) -> None:
        caret = ScreenRect(100, 300, 102, 320)
        self.assertEqual(
            choose_overlay_position(caret, 88, 88, self.work),
            (108, 206),
        )

    def test_flips_left_near_right_edge_but_stays_above(self) -> None:
        caret = ScreenRect(1900, 1020, 1902, 1040)
        self.assertEqual(
            choose_overlay_position(caret, 88, 88, self.work),
            (1806, 926),
        )

    def test_flips_below_when_caret_is_near_top(self) -> None:
        work = ScreenRect(-1920, 0, 0, 1040)
        caret = ScreenRect(-1918, 5, -1916, 25)
        self.assertEqual(
            choose_overlay_position(caret, 88, 88, work),
            (-1910, 31),
        )

    def test_uses_work_area_top_when_deciding_to_flip_below(self) -> None:
        work = ScreenRect(0, 40, 1920, 1080)
        caret = ScreenRect(200, 100, 202, 120)
        self.assertEqual(
            choose_overlay_position(caret, 88, 88, work),
            (208, 126),
        )

    def test_margin_window_keeps_the_cat_where_it_was(self) -> None:
        area = ScreenRect(0, 0, 1920, 1080)
        carets = (
            ScreenRect(400, 300, 402, 320),
            ScreenRect(2, 4, 4, 24),
            ScreenRect(1915, 1060, 1917, 1078),
        )
        for caret in carets:
            for placement in VALID_PLACEMENTS:
                for size in (72, 120, 210):
                    with self.subTest(caret=caret, placement=placement, size=size):
                        g = overlay_geometry(size)
                        x, y = overlay_window_position(caret, size, area, placement)
                        self.assertEqual(
                            (x + g.left, y + g.top),
                            choose_overlay_position(
                                caret, size, size, area, placement=placement
                            ),
                        )


class AnimationStateTests(unittest.TestCase):
    def test_keep_visible_until_delays_the_pop_out_and_hide(self) -> None:
        animation = AnimationState(hide_after=0.9, pop_out_seconds=0.35)
        animation.record_key(10.0, "left")
        animation.keep_visible_until(11.5)
        self.assertIsNone(animation.leaving(11.4))
        self.assertTrue(animation.is_visible(11.8))
        self.assertAlmostEqual(animation.leaving(11.7), 0.2)
        self.assertFalse(animation.is_visible(11.86))

    def test_keep_visible_until_never_shortens_the_normal_hold(self) -> None:
        animation = AnimationState(hide_after=0.9, pop_out_seconds=0.35)
        animation.record_key(10.0, "left")
        animation.keep_visible_until(10.1)
        self.assertIsNone(animation.leaving(10.5))
        self.assertTrue(animation.is_visible(10.85))
        self.assertFalse(animation.is_visible(10.95))

    def test_startup_feedback_does_not_count_toward_rapid_typing(self) -> None:
        animation = AnimationState()
        animation.show_startup(1.0)
        self.assertTrue(animation.is_visible(1.01))
        self.assertEqual(animation.frame_name(1.01), "tap-left")

        for timestamp in (1.05, 1.1, 1.15, 1.2):
            animation.record_key(timestamp, "left")
        self.assertEqual(animation.frame_name(1.21), "tap-left")

        animation.record_key(1.25, "left")
        self.assertEqual(animation.frame_name(1.26), "excited")

    def test_explicit_keyboard_sides_choose_matching_paws(self) -> None:
        animation = AnimationState(hide_after=0.9)

        animation.record_key(10.0, "left")
        self.assertEqual(animation.frame_name(10.01), "tap-left")
        animation.record_key(10.2, "right")
        self.assertEqual(animation.frame_name(10.21), "tap-right")

    def test_spacebar_uses_both_paws_then_settles(self) -> None:
        animation = AnimationState()

        animation.record_key(1.0, "both")

        self.assertEqual(animation.frame_name(1.01), "excited")
        self.assertEqual(animation.frame_name(1.17), "idle")

    def test_unknown_keys_keep_the_alternating_fallback(self) -> None:
        animation = AnimationState()

        animation.record_key(2.0, "alternate")
        self.assertEqual(animation.frame_name(2.01), "tap-left")
        animation.record_key(2.2, "alternate")
        self.assertEqual(animation.frame_name(2.21), "tap-right")

    def test_fast_typing_overrides_latest_side_with_both_paws(self) -> None:
        animation = AnimationState()
        for index, timestamp in enumerate((1.0, 1.05, 1.1, 1.15, 1.2)):
            paw = "left" if index % 2 == 0 else "right"
            animation.record_key(timestamp, paw)

        self.assertEqual(animation.frame_name(1.21), "excited")
        self.assertEqual(animation.frame_name(1.37), "idle")

    def test_settles_and_hides_on_the_existing_timing(self) -> None:
        animation = AnimationState(hide_after=0.9)
        animation.record_key(10.0, "left")

        self.assertEqual(animation.frame_name(10.17), "idle")
        self.assertTrue(animation.is_visible(10.8))
        self.assertFalse(animation.is_visible(11.2))

    def test_pops_out_during_the_end_of_the_visible_period(self) -> None:
        animation = AnimationState(hide_after=1.5, pop_out_seconds=0.3)
        animation.record_key(10.0, "left")

        self.assertIsNone(animation.leaving(11.19))
        self.assertAlmostEqual(animation.leaving(11.35), 0.15)
        self.assertIsNone(animation.leaving(11.5))
        self.assertFalse(animation.is_visible(11.5))

        animation.record_key(11.6, "right")
        self.assertIsNone(animation.leaving(11.6))


if __name__ == "__main__":
    unittest.main()
