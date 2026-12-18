"""Load the SwiftUI window library on macOS and talk to it.

Python owns all logic; the library (``libCatTypeUI.dylib``) only draws
windows. Python sends each window a JSON snapshot and partial updates, and
the library calls back with JSON events.

The callback arrives while AppKit delivers an event inside Tk's own event
loop, when ``_tkinter`` holds its non-reentrant Tcl lock: calling any Tk
API from it (``root.after`` included) deadlocks. So the callback only
appends to a queue, and a Tk timer drains that queue while a window is open.

Anything that goes wrong falls back to the Tk windows with one log line.
"""

from __future__ import annotations

import collections
import ctypes
import json
import os
import platform as platform_module
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

BRIDGE_VERSION = 1
MARKER_NAME = "swiftui-window.open"
LIBRARY_NAME = "libCatTypeUI.dylib"
MINIMUM_MACOS = (14, 0)

Schedule = Callable[[Callable[[], None]], object]
EventHandler = Callable[[dict], None]

_EVENT_CALLBACK = ctypes.CFUNCTYPE(None, ctypes.c_int64, ctypes.c_char_p)
_UNSET = object()
_cached: object = _UNSET


def _log(message: str) -> None:
    print(f"Cat Type: {message}", file=sys.stderr)


def library_candidates(*, frozen_root: Path | None, project_root: Path) -> list[Path]:
    if frozen_root is not None:
        return [frozen_root / LIBRARY_NAME]
    return [project_root / "build" / "macos-ui" / LIBRARY_NAME]


class CrashMarker:
    """A file that exists while a SwiftUI window is open.

    Left behind, it means the last run ended with a SwiftUI window open, so
    the next launch uses Tk once instead of crashing again.
    """

    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    def left_behind(self) -> bool:
        return self.path.exists()

    def arm(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text("")
        except OSError as error:
            _log(f"couldn't write {self.path}: {error}")

    def disarm(self) -> None:
        try:
            self.path.unlink(missing_ok=True)
        except OSError as error:
            _log(f"couldn't remove {self.path}: {error}")


class Bridge:
    """Open, update and close SwiftUI windows in the loaded library."""

    def __init__(self, library: object, schedule: Schedule, marker: CrashMarker) -> None:
        self._library = library
        self._schedule = schedule
        self._marker = marker
        self._handlers: dict[int, EventHandler] = {}
        self._pending: collections.deque[tuple[int, bytes]] = collections.deque()
        self._polling = False
        self._shut_down = False
        self._configure()
        # Kept on the instance: ctypes must not free the callback.
        self._callback = _EVENT_CALLBACK(self._receive)
        library.catui_set_event_handler(self._callback)

    def _configure(self) -> None:
        library = self._library
        signatures = {
            "catui_version": ([], ctypes.c_int32),
            "catui_set_event_handler": ([_EVENT_CALLBACK], None),
            "catui_open": ([ctypes.c_char_p, ctypes.c_char_p], ctypes.c_int64),
            "catui_update": ([ctypes.c_int64, ctypes.c_char_p], None),
            "catui_show": ([ctypes.c_int64, ctypes.c_int32], None),
            "catui_close": ([ctypes.c_int64], None),
        }
        for name, (argtypes, restype) in signatures.items():
            function = getattr(library, name)
            function.argtypes = argtypes
            function.restype = restype

    @property
    def open_count(self) -> int:
        return len(self._handlers)

    def open(self, kind: str, payload: dict, on_event: EventHandler) -> int:
        if self._shut_down:
            raise RuntimeError("the SwiftUI bridge has shut down")
        self._marker.arm()
        handle = int(self._library.catui_open(kind.encode(), _encode(payload)))
        if handle <= 0:
            if not self._handlers:
                self._marker.disarm()
            raise RuntimeError(f"the SwiftUI library couldn't open a {kind} window")
        self._handlers[handle] = on_event
        self._start_polling()
        return handle

    def update(self, handle: int, patch: dict) -> None:
        if handle in self._handlers:
            self._library.catui_update(handle, _encode(patch))

    def show(self, handle: int, *, activate: bool) -> None:
        if handle in self._handlers:
            self._library.catui_show(handle, 1 if activate else 0)

    def close(self, handle: int) -> None:
        if handle in self._handlers:
            self._library.catui_close(handle)

    def shutdown(self) -> None:
        """Close every window, deliver their ``closed`` events, and stop."""
        for handle in list(self._handlers):
            self._library.catui_close(handle)
        self._drain_once()
        self._handlers.clear()
        self._shut_down = True
        self._marker.disarm()

    # The library calls this inside Tk's event loop: queue only, never Tk.
    def _receive(self, handle: int, data: bytes) -> None:
        self._pending.append((int(handle), bytes(data or b"")))

    def _start_polling(self) -> None:
        if not self._polling:
            self._polling = True
            self._schedule(self._poll)

    def _poll(self) -> None:
        self._polling = False
        if self._shut_down:
            return
        self._drain_once()
        if self._handlers:
            self._start_polling()

    def _drain_once(self) -> None:
        while self._pending:
            handle, data = self._pending.popleft()
            handler = self._handlers.get(handle)
            if handler is None:
                continue
            try:
                event = json.loads(data.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as error:
                _log(f"ignored a malformed SwiftUI event: {error}")
                continue
            if not isinstance(event, dict):
                continue
            if event.get("event") == "closed":
                self._handlers.pop(handle, None)
                if not self._handlers:
                    self._marker.disarm()
            try:
                handler(event)
            except Exception as error:  # one window's bug must not stop the rest
                _log(f"SwiftUI event handler failed: {error!r}")


def _encode(value: dict) -> bytes:
    return json.dumps(value).encode("utf-8")


def _mac_version() -> tuple[int, int] | None:
    release = platform_module.mac_ver()[0]
    try:
        parts = [int(part) for part in release.split(".")[:2]]
    except ValueError:
        return None
    if not parts:
        return None
    return (parts[0], parts[1] if len(parts) > 1 else 0)


def _default_marker() -> CrashMarker:
    from cat_settings import default_settings_path

    return CrashMarker(default_settings_path().parent / MARKER_NAME)


def _default_candidates() -> list[Path]:
    frozen = getattr(sys, "_MEIPASS", None) if getattr(sys, "frozen", False) else None
    return library_candidates(
        frozen_root=Path(frozen) if frozen else None,
        project_root=Path(__file__).resolve().parent,
    )


def loaded_bridge() -> Bridge | None:
    """The bridge if one was already loaded; never loads it."""
    return _cached if isinstance(_cached, Bridge) else None


def reset_cache() -> None:
    global _cached
    _cached = _UNSET


def load_bridge(
    schedule: Schedule,
    *,
    platform: str = sys.platform,
    mac_version: tuple[int, int] | None = None,
    environ: Mapping[str, str] = os.environ,
    candidates: Sequence[Path] | None = None,
    marker: CrashMarker | None = None,
    cdll: Callable[[str], object] = ctypes.CDLL,
) -> Bridge | None:
    """The bridge, or None (logged once) when the Tk windows should be used.

    Decided once per process: later calls return the same answer.
    """
    global _cached
    if _cached is not _UNSET:
        return _cached  # type: ignore[return-value]
    bridge, reason = _load(schedule, platform, mac_version, environ, candidates, marker, cdll)
    if bridge is None:
        _log(f"using Tk windows: {reason}")
    _cached = bridge
    return bridge


def _load(schedule, platform, mac_version, environ, candidates, marker, cdll):
    if platform != "darwin":
        return None, "SwiftUI windows are only on macOS"
    if environ.get("CAT_TYPE_TK_WINDOWS") == "1":
        return None, "CAT_TYPE_TK_WINDOWS=1"
    version = mac_version if mac_version is not None else _mac_version()
    if version is None or version < MINIMUM_MACOS:
        return None, f"macOS {version} is older than 14"
    marker = marker or _default_marker()
    if marker.left_behind():
        marker.disarm()
        return None, "the previous run ended with a SwiftUI window open"
    candidates = list(candidates) if candidates is not None else _default_candidates()
    path = next((candidate for candidate in candidates if candidate.is_file()), None)
    if path is None:
        names = ", ".join(str(candidate) for candidate in candidates)
        return None, f"no {LIBRARY_NAME} at {names} (build it with: python scripts/build_macos_ui.py)"
    try:
        library = cdll(str(path))
        library.catui_version.restype = ctypes.c_int32
        version_found = int(library.catui_version())
    except (OSError, AttributeError) as error:
        return None, f"couldn't load {path}: {error}"
    if version_found != BRIDGE_VERSION:
        return None, f"{path} speaks bridge version {version_found}, expected {BRIDGE_VERSION}"
    try:
        return Bridge(library, schedule, marker), ""
    except (OSError, AttributeError) as error:
        return None, f"couldn't start {path}: {error}"
