from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import macos_ui_bridge
from macos_ui_bridge import BRIDGE_VERSION, Bridge, CrashMarker, library_candidates, load_bridge


class FakeFunction:
    """Stands in for a ctypes function: callable, and accepts argtypes/restype."""

    def __init__(self, implementation) -> None:
        self._implementation = implementation
        self.argtypes = None
        self.restype = None

    def __call__(self, *args):
        return self._implementation(*args)


class FakeLibrary:
    def __init__(self, version: int = BRIDGE_VERSION) -> None:
        self.calls: list[tuple] = []
        self.handler = None
        self._next = 1
        self.open_handles: set[int] = set()
        self.catui_version = FakeFunction(lambda: version)
        self.catui_set_event_handler = FakeFunction(self._set_handler)
        self.catui_open = FakeFunction(self._open)
        self.catui_update = FakeFunction(lambda handle, data: self.calls.append(("update", handle, data)))
        self.catui_show = FakeFunction(lambda handle, activate: self.calls.append(("show", handle, activate)))
        self.catui_close = FakeFunction(self._close)

    def _set_handler(self, handler) -> None:
        self.handler = handler

    def _open(self, kind: bytes, data: bytes) -> int:
        handle = self._next
        self._next += 1
        self.open_handles.add(handle)
        self.calls.append(("open", kind, data))
        return handle

    def _close(self, handle: int) -> None:
        self.calls.append(("close", handle))
        if handle in self.open_handles:
            self.open_handles.discard(handle)
            self.emit(handle, {"event": "closed"})

    def emit(self, handle: int, event: dict) -> None:
        self.handler(handle, json.dumps(event).encode())


class Scheduler:
    def __init__(self) -> None:
        self.pending: list = []

    def __call__(self, callback) -> None:
        self.pending.append(callback)

    def run(self) -> None:
        """Run one round: what is scheduled now, not what that schedules."""
        batch, self.pending = self.pending, []
        for callback in batch:
            callback()


class LoaderTestCase(unittest.TestCase):
    def setUp(self) -> None:
        macos_ui_bridge.reset_cache()
        self.addCleanup(macos_ui_bridge.reset_cache)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.library_path = self.root / "libCatTypeUI.dylib"
        self.library_path.write_bytes(b"fake")
        self.marker = CrashMarker(self.root / macos_ui_bridge.MARKER_NAME)
        self.library = FakeLibrary()
        self.scheduler = Scheduler()

    def load(self, **overrides):
        options = dict(
            platform="darwin",
            mac_version=(14, 5),
            environ={},
            candidates=[self.library_path],
            marker=self.marker,
            cdll=lambda path: self.library,
        )
        options.update(overrides)
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            bridge = load_bridge(self.scheduler, **options)
        return bridge, stderr.getvalue()


class LoadBridgeTests(LoaderTestCase):
    def assert_falls_back(self, **overrides) -> str:
        bridge, log = self.load(**overrides)
        self.assertIsNone(bridge)
        self.assertTrue(log.startswith("Cat Type: using Tk windows: "), log)
        self.assertEqual(log.count("\n"), 1)
        return log

    def test_loads_on_macos_14(self) -> None:
        bridge, log = self.load()
        self.assertIsInstance(bridge, Bridge)
        self.assertEqual(log, "")

    def test_not_darwin_falls_back(self) -> None:
        self.assert_falls_back(platform="win32")

    def test_macos_13_falls_back(self) -> None:
        self.assert_falls_back(mac_version=(13, 6))

    def test_env_forces_tk(self) -> None:
        self.assert_falls_back(environ={"CAT_TYPE_TK_WINDOWS": "1"})

    def test_missing_library_falls_back(self) -> None:
        self.assert_falls_back(candidates=[self.root / "missing.dylib"])

    def test_unloadable_library_falls_back(self) -> None:
        def broken(_path):
            raise OSError("wrong architecture")

        self.assert_falls_back(cdll=broken)
        self.assertFalse(self.marker.path.exists())

    def test_version_mismatch_falls_back(self) -> None:
        self.library = FakeLibrary(version=BRIDGE_VERSION + 1)
        self.assert_falls_back()

    def test_leftover_marker_falls_back_once(self) -> None:
        self.marker.path.write_text("")

        log = self.assert_falls_back()
        self.assertIn("previous", log)
        self.assertFalse(self.marker.path.exists())

        macos_ui_bridge.reset_cache()
        bridge, _log = self.load()
        self.assertIsInstance(bridge, Bridge)

    def test_result_is_cached(self) -> None:
        first, _ = self.load()
        second, _ = self.load(platform="win32")
        self.assertIs(first, second)

    def test_library_candidates(self) -> None:
        self.assertEqual(
            library_candidates(frozen_root=Path("/app/Contents/Frameworks"), project_root=Path("/src")),
            [Path("/app/Contents/Frameworks/libCatTypeUI.dylib")],
        )
        self.assertEqual(
            library_candidates(frozen_root=None, project_root=Path("/src")),
            [Path("/src/build/macos-ui/libCatTypeUI.dylib")],
        )


class BridgeTests(LoaderTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.bridge, _ = self.load()
        self.events: list[dict] = []

    def test_open_sends_kind_and_json(self) -> None:
        self.bridge.open("guide", {"a": 1}, self.events.append)
        self.assertEqual(self.library.calls[0], ("open", b"guide", b'{"a": 1}'))

    def test_open_arms_and_last_close_disarms(self) -> None:
        first = self.bridge.open("guide", {}, self.events.append)
        second = self.bridge.open("settings", {}, self.events.append)
        self.assertTrue(self.marker.path.exists())

        self.bridge.close(first)
        self.scheduler.run()
        self.assertTrue(self.marker.path.exists())
        self.assertEqual(self.bridge.open_count, 1)

        self.bridge.close(second)
        self.scheduler.run()
        self.assertFalse(self.marker.path.exists())
        self.assertEqual(self.bridge.open_count, 0)

    def test_events_are_queued_not_run_inline(self) -> None:
        handle = self.bridge.open("guide", {}, self.events.append)

        self.library.emit(handle, {"event": "help"})
        self.assertEqual(self.events, [])

        self.scheduler.run()
        self.assertEqual(self.events, [{"event": "help"}])

    def test_events_after_close_are_dropped(self) -> None:
        handle = self.bridge.open("guide", {}, self.events.append)
        self.bridge.close(handle)
        self.scheduler.run()
        self.events.clear()

        self.library.emit(handle, {"event": "help"})
        self.scheduler.run()
        self.assertEqual(self.events, [])

        other = self.bridge.open("guide", {}, self.events.append)
        self.bridge.shutdown()
        self.library.emit(other, {"event": "help"})
        self.scheduler.run()
        self.assertEqual(self.events, [{"event": "closed"}])
        self.assertFalse(self.marker.path.exists())

    def test_handler_error_does_not_stop_other_events(self) -> None:
        def explode(_event):
            raise RuntimeError("boom")

        broken = self.bridge.open("guide", {}, explode)
        working = self.bridge.open("guide", {}, self.events.append)
        self.library.emit(broken, {"event": "help"})
        self.library.emit(working, {"event": "help"})
        with contextlib.redirect_stderr(io.StringIO()):
            self.scheduler.run()
        self.assertEqual(self.events, [{"event": "help"}])

    def test_update_sends_json_bytes(self) -> None:
        handle = self.bridge.open("guide", {}, self.events.append)
        self.bridge.update(handle, {"a": 1})
        self.assertIn(("update", handle, b'{"a": 1}'), self.library.calls)

    def test_show_passes_activate_flag(self) -> None:
        handle = self.bridge.open("guide", {}, self.events.append)
        self.bridge.show(handle, activate=True)
        self.assertIn(("show", handle, 1), self.library.calls)

    def test_failed_open_raises_and_disarms(self) -> None:
        self.library.catui_open = FakeFunction(lambda kind, data: 0)
        with self.assertRaises(RuntimeError):
            self.bridge.open("guide", {}, self.events.append)
        self.assertFalse(self.marker.path.exists())


class CrashMarkerTests(unittest.TestCase):
    def test_arm_and_disarm_never_raise(self) -> None:
        marker = CrashMarker(Path("/nonexistent-dir/for-sure/marker"))
        with contextlib.redirect_stderr(io.StringIO()):
            marker.arm()
            marker.disarm()
        self.assertFalse(marker.left_behind())


if __name__ == "__main__":
    unittest.main()


REAL_LIBRARY = Path(__file__).resolve().parent.parent / "build" / "macos-ui" / "libCatTypeUI.dylib"


@unittest.skipUnless(
    REAL_LIBRARY.is_file() and macos_ui_bridge._mac_version() is not None
    and macos_ui_bridge._mac_version() >= macos_ui_bridge.MINIMUM_MACOS,
    "needs the built SwiftUI library on macOS 14+",
)
class RealLibraryTests(unittest.TestCase):
    def test_real_library_round_trip(self) -> None:
        import tkinter as tk

        macos_ui_bridge.reset_cache()
        self.addCleanup(macos_ui_bridge.reset_cache)
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        marker = CrashMarker(Path(directory.name) / macos_ui_bridge.MARKER_NAME)
        bridge = load_bridge(
            lambda callback: root.after(16, callback),
            environ={},
            candidates=[REAL_LIBRARY],
            marker=marker,
        )
        self.assertIsInstance(bridge, Bridge)
        events: list[dict] = []
        handle = bridge.open("probe", {"title": "Probe"}, events.append)
        self.assertGreater(handle, 0)
        self.assertTrue(marker.left_behind())
        bridge.update(handle, {"title": "Probe 2"})
        bridge.show(handle, activate=False)
        root.after(100, lambda: bridge.close(handle))
        root.after(400, root.quit)
        root.mainloop()
        self.assertEqual(events, [{"event": "closed"}])
        self.assertFalse(marker.left_behind())
        self.assertEqual(bridge.open_count, 0)

    def test_unknown_kind_fails_to_open(self) -> None:
        import tkinter as tk

        macos_ui_bridge.reset_cache()
        self.addCleanup(macos_ui_bridge.reset_cache)
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        bridge = load_bridge(
            lambda callback: root.after(16, callback),
            environ={},
            candidates=[REAL_LIBRARY],
            marker=CrashMarker(Path(directory.name) / "m"),
        )
        with self.assertRaises(RuntimeError):
            bridge.open("no-such-kind", {}, lambda _event: None)
