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
