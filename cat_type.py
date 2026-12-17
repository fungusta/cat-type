from __future__ import annotations

import argparse
import ctypes
import gc
import os
import platform as runtime_platform
import queue
import re
import sys
import tempfile
import threading
import time
import tkinter as tk
import webbrowser
from collections import deque
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from tkinter import messagebox
from typing import Callable, Literal, Protocol
from ctypes import wintypes

from PIL import Image, ImageTk

from cat_animation import TIMINGS as ANIMATION_TIMINGS, AnimationDirector, FrameState

# The cat pops out over the last moment of its visible time.
POP_OUT_SECONDS = ANIMATION_TIMINGS["pop_out"][-1][0]
from overlay_frames import FrameCache, frame_capacity
from cat_artwork import (
    BASE_SIZE,
    frame_source_path,
    load_frame,
    overlay_geometry,
    vector_png,
)
from achievements import AchievementStore, AchievementTracker
from cat_accessories import ACCESSORY_BY_ID, ACCESSORY_SLOTS, Accessory
from app_version import APP_VERSION, IS_BETA_BUILD

from auto_update import (
    AvailableUpdate,
    RELEASES_URL,
    InstallerAvailability,
    UpdateCancelled,
    UpdateEvent,
    UpdateService,
    UpdateStateStore,
    is_newer_version,
)
from cat_settings import (
    CAT_VARIANTS,
    AppSettings,
    SettingsStore,
    set_launch_at_startup,
)
from macos_input_monitoring import (
    open_input_monitoring_settings,
    preflight_input_monitoring,
    request_input_monitoring,
)
from macos_notifications import post_notice
from macos_pointer import MacOSPointerMonitor, RecentPointerClick
from macos_secure_input import (
    SECURE_INPUT_OFF,
    SecureInputWatch,
    read_secure_input_state,
)
from permission_guide import (
    INPUT_MONITORING_HELP_URL,
    SECURE_KEYBOARD_ENTRY_HELP_URL,
    PermissionGuideWindow,
)
from platform_assets import icon_filename
from platform_updater import (
    LinuxControllerInstaller,
    WindowsControllerInstaller,
    WindowsShutdownSignal,
)
from settings_window import SettingsWindow
from typing_sounds import TypingSounds, create_sound_player
from usage_metrics import UsageMetrics, UsageStore, UsageTracker


IS_WINDOWS = sys.platform == "win32"
IS_MACOS = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")


APP_DIR = Path(
    getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)
)
ASSETS_ROOT = APP_DIR / "assets"
SOUNDS_ROOT = ASSETS_ROOT / "sounds"
APP_ICON = APP_DIR / "assets" / icon_filename(sys.platform)
FRAME_NAMES = ("idle", "tap-left", "tap-right", "excited")

WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105
WM_QUIT = 0x0012
WH_KEYBOARD_LL = 13
HC_ACTION = 0

VK_CONTROL = 0x11
VK_LCONTROL = 0xA2
VK_RCONTROL = 0xA3
VK_MENU = 0x12
VK_LMENU = 0xA4
VK_RMENU = 0xA5
VK_Q = 0x51
LLKHF_EXTENDED = 0x01

# Cat gestures, never key names: Enter stomps and Backspace erases, the way
# space already means both paws.
PawAction = Literal["left", "right", "both", "alternate", "stomp", "erase"]
VK_RETURN = 0x0D
VK_BACK = 0x08
UpdateHandoffStage = Literal["prepare", "start"]

LEFT_WINDOWS_KEYS = frozenset(
    {
        0x1B,
        0x09,
        0x14,
        0x5B,
        0xA0,
        0xA2,
        0xA4,
        0xC0,
        *map(ord, "12345QWERTASDFGZXCVB"),
    }
)
RIGHT_WINDOWS_KEYS = frozenset(
    {
        0x08,
        0x0D,
        0x5C,
        0x5D,
        0x90,
        0xA1,
        0xA3,
        0xA5,
        0xBA,
        0xBB,
        0xBD,
        0xBF,
        0xDB,
        0xDC,
        0xDD,
        0xDE,
        0xE2,
        *range(0x21, 0x2F),
        *range(0x60, 0x70),
        *map(ord, "67890YUIOPHJKLNM"),
    }
)
LEFT_PORTABLE_CHARACTERS = frozenset("`~12345!@#$%qwertasdfgzxcvb")
RIGHT_PORTABLE_CHARACTERS = frozenset(
    "67890-=_+^&*()yuiop[]{}\\|hjkl:;'\"nm,./<>?"
)
MACOS_KEYPAD_VKS = frozenset(
    {
        0x41,
        0x43,
        0x45,
        0x47,
        0x4B,
        0x4C,
        0x4E,
        0x51,
        *range(0x52, 0x5A),
        0x5B,
        0x5C,
    }
)
LEFT_PORTABLE_KEYS = frozenset(
    {
        "esc",
        "tab",
        "caps_lock",
        "shift",
        "shift_l",
        "ctrl",
        "ctrl_l",
        "alt",
        "alt_l",
        "cmd",
        "cmd_l",
    }
)
RIGHT_PORTABLE_KEYS = frozenset(
    {
        "backspace",
        "enter",
        "shift_r",
        "ctrl_r",
        "alt_r",
        "alt_gr",
        "cmd_r",
        "insert",
        "delete",
        "home",
        "end",
        "page_up",
        "page_down",
        "left",
        "right",
        "up",
        "down",
        "num_lock",
    }
)

WS_EX_TRANSPARENT = 0x00000020
WS_EX_LAYERED = 0x00080000
GA_ROOT = 2
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
GWL_EXSTYLE = -20

HWND_TOPMOST = -1
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
MONITOR_DEFAULTTONEAREST = 0x00000002
_NSAPPLICATION_ACTIVATION_POLICY_ACCESSORY = 1
_NSAPPLICATION_ACTIVATION_POLICY_PROHIBITED = 2
# kCGUtilityWindowLevel: the level Tk's -topmost asks for on macOS. Tk drops a
# window back to the normal level whenever it is mapped, so the overlay sets it
# again each time it appears.
_MACOS_OVERLAY_WINDOW_LEVEL = 19
TEXT_PATTERN_RANGE_ENDPOINT_START = 0
TEXT_PATTERN_RANGE_ENDPOINT_END = 1
TEXT_UNIT_CHARACTER = 0

LRESULT = ctypes.c_ssize_t
ULONG_PTR = wintypes.WPARAM

_macos_activation_policy_accessors: tuple[
    Callable[[], int],
    Callable[[int], bool],
    Callable[[], bool],
] | None = None


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class GUITHREADINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("hwndActive", wintypes.HWND),
        ("hwndFocus", wintypes.HWND),
        ("hwndCapture", wintypes.HWND),
        ("hwndMenuOwner", wintypes.HWND),
        ("hwndMoveSize", wintypes.HWND),
        ("hwndCaret", wintypes.HWND),
        ("rcCaret", wintypes.RECT),
    ]


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    ]


if IS_WINDOWS:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    HOOKPROC = ctypes.WINFUNCTYPE(
        LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM
    )

    user32.SetWindowsHookExW.argtypes = [
        ctypes.c_int,
        HOOKPROC,
        wintypes.HINSTANCE,
        wintypes.DWORD,
    ]
    user32.SetWindowsHookExW.restype = wintypes.HHOOK
    user32.CallNextHookEx.argtypes = [
        wintypes.HHOOK,
        ctypes.c_int,
        wintypes.WPARAM,
        wintypes.LPARAM,
    ]
    user32.CallNextHookEx.restype = LRESULT
    user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
    user32.UnhookWindowsHookEx.restype = wintypes.BOOL
    user32.GetGUIThreadInfo.argtypes = [
        wintypes.DWORD,
        ctypes.POINTER(GUITHREADINFO),
    ]
    user32.GetGUIThreadInfo.restype = wintypes.BOOL
    user32.ClientToScreen.argtypes = [
        wintypes.HWND,
        ctypes.POINTER(wintypes.POINT),
    ]
    user32.ClientToScreen.restype = wintypes.BOOL
    user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
    user32.MonitorFromPoint.restype = wintypes.HMONITOR
    user32.GetMonitorInfoW.argtypes = [
        wintypes.HMONITOR,
        ctypes.POINTER(MONITORINFO),
    ]
    user32.GetMonitorInfoW.restype = wintypes.BOOL
    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowLongW.restype = ctypes.c_long
    user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
    user32.SetWindowLongW.restype = ctypes.c_long
    user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.GetAncestor.restype = wintypes.HWND
    user32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    user32.SetWindowPos.restype = wintypes.BOOL
    user32.PostThreadMessageW.argtypes = [
        wintypes.DWORD,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    ]
    user32.PostThreadMessageW.restype = wintypes.BOOL
    kernel32.GetCurrentThreadId.restype = wintypes.DWORD
    kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    kernel32.GetModuleHandleW.restype = wintypes.HMODULE
    kernel32.CreateMutexW.argtypes = [
        ctypes.c_void_p,
        wintypes.BOOL,
        wintypes.LPCWSTR,
    ]
    kernel32.CreateMutexW.restype = wintypes.HANDLE
else:
    user32 = None
    kernel32 = None
    HOOKPROC = Callable[..., int]

_instance_mutex: int | None = None
_instance_lock: object | None = None


@dataclass(frozen=True)
class ScreenRect:
    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return max(1, self.right - self.left)

    @property
    def height(self) -> int:
        return max(1, self.bottom - self.top)


@dataclass(frozen=True)
class MonitorArea:
    bounds: ScreenRect
    work_area: ScreenRect


@dataclass(frozen=True)
class CaretSnapshot:
    captured_at: float
    rect: ScreenRect | None
    is_password: bool = False
    source: str = "none"


def set_per_monitor_dpi_awareness() -> None:
    """Keep caret and overlay coordinates in the same physical pixel space."""
    if not IS_WINDOWS:
        return
    assert user32 is not None
    try:
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except (AttributeError, OSError):
        try:
            user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass


def acquire_single_instance() -> bool:
    global _instance_lock, _instance_mutex
    if IS_WINDOWS:
        assert kernel32 is not None
        _instance_mutex = kernel32.CreateMutexW(
            None,
            False,
            "Local\\CatTypeDesktopApp",
        )
        return bool(_instance_mutex) and ctypes.get_last_error() != 183

    import fcntl

    lock_path = Path(tempfile.gettempdir()) / f"cat-type-{os.getuid()}.lock"
    _instance_lock = lock_path.open("w")
    try:
        fcntl.flock(_instance_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        _instance_lock.close()
        _instance_lock = None
        return False
    return True


def _virtual_work_area() -> ScreenRect:
    root = tk._default_root
    if root is not None:
        left = root.winfo_vrootx()
        top = root.winfo_vrooty()
        return ScreenRect(
            left,
            top,
            left + root.winfo_vrootwidth(),
            top + root.winfo_vrootheight(),
        )
    return ScreenRect(0, 0, 1920, 1080)


def _linux_monitor_areas() -> tuple[MonitorArea, ...]:
    connection = None
    try:
        from Xlib import display

        connection = display.Display()
        root = connection.screen().root
        request = root.xrandr_get_monitors()
        return tuple(
            MonitorArea(
                bounds=ScreenRect(
                    monitor.x,
                    monitor.y,
                    monitor.x + monitor.width_in_pixels,
                    monitor.y + monitor.height_in_pixels,
                ),
                work_area=ScreenRect(
                    monitor.x,
                    monitor.y,
                    monitor.x + monitor.width_in_pixels,
                    monitor.y + monitor.height_in_pixels,
                ),
            )
            for monitor in request.monitors
            if monitor.width_in_pixels > 0 and monitor.height_in_pixels > 0
        )
    except Exception:
        return ()
    finally:
        if connection is not None:
            try:
                connection.close()
            except Exception:
                pass


def unlock_notice_text(earned: tuple[Accessory, ...]) -> tuple[str, str]:
    """Title and body for an unlock notice; the system already names Cat Type."""
    names = [item.name for item in earned]
    if len(names) == 1:
        return "New accessory unlocked", f"{names[0]} is ready to try on in your Wardrobe."
    listed = ", ".join(names[:-1]) + f" and {names[-1]}"
    return "New accessories unlocked", f"{listed} are ready to try on in your Wardrobe."


UNLOCK_PICTURE_PREFIX = "cat-type-unlock-"


def unlock_notice_picture(item: Accessory, variant: str, size: int = 256) -> Path | None:
    """A square PNG of the cat wearing ``item``, for the unlock notice."""
    try:
        frame = load_frame(ASSETS_ROOT, variant, "excited", size, **{item.slot: item.id})
        bounds = frame.getchannel("A").getbbox()
        if bounds is not None:
            frame = frame.crop(bounds)
        side = round(max(frame.size) * 1.08)
        picture = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        picture.alpha_composite(frame, ((side - frame.width) // 2, (side - frame.height) // 2))
        handle, name = tempfile.mkstemp(prefix=UNLOCK_PICTURE_PREFIX, suffix=".png")
        with os.fdopen(handle, "wb") as file:
            picture.save(file, "PNG")
        return Path(name)
    except (OSError, ValueError):
        return None


def _macos_monitor_areas() -> tuple[MonitorArea, ...]:
    try:
        from AppKit import NSScreen
        import Quartz

        primary_height = Quartz.CGDisplayPixelsHigh(0)
        areas = []

        def convert(frame: object) -> ScreenRect:
            left = round(frame.origin.x)
            top = round(
                primary_height - frame.origin.y - frame.size.height
            )
            width = round(frame.size.width)
            height = round(frame.size.height)
            return ScreenRect(left, top, left + width, top + height)

        for screen in NSScreen.screens():
            bounds = convert(screen.frame())
            work_area = convert(screen.visibleFrame())
            if (
                bounds.right > bounds.left
                and bounds.bottom > bounds.top
                and work_area.right > work_area.left
                and work_area.bottom > work_area.top
            ):
                areas.append(MonitorArea(bounds, work_area))
        return tuple(areas)
    except Exception:
        return ()


def _nearest_work_area(
    rect: ScreenRect,
    areas: tuple[MonitorArea, ...],
) -> ScreenRect | None:
    if not areas:
        return None

    for area in areas:
        if (
            area.bounds.left <= rect.left < area.bounds.right
            and area.bounds.top <= rect.top < area.bounds.bottom
        ):
            return area.work_area

    def distance(area: MonitorArea) -> int:
        bounds = area.bounds
        x_distance = max(
            bounds.left - rect.left,
            0,
            rect.left - bounds.right,
        )
        y_distance = max(
            bounds.top - rect.top,
            0,
            rect.top - bounds.bottom,
        )
        return x_distance * x_distance + y_distance * y_distance

    return min(areas, key=distance).work_area


def work_area_for(rect: ScreenRect) -> ScreenRect:
    if not IS_WINDOWS:
        areas = (
            _macos_monitor_areas()
            if IS_MACOS
            else _linux_monitor_areas()
            if IS_LINUX
            else ()
        )
        return _nearest_work_area(rect, areas) or _virtual_work_area()

    assert user32 is not None
    point = wintypes.POINT(rect.left, rect.top)
    monitor = user32.MonitorFromPoint(point, MONITOR_DEFAULTTONEAREST)
    info = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
    if monitor and user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        work = info.rcWork
        return ScreenRect(work.left, work.top, work.right, work.bottom)
    return ScreenRect(0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1))


def choose_overlay_position(
    caret: ScreenRect,
    overlay_width: int,
    overlay_height: int,
    work_area: ScreenRect,
    gap: int = 6,
    placement: str = "above-right",
) -> tuple[int, int]:
    """Use the preferred caret corner, then flip to remain on-screen."""
    prefer_left = placement.endswith("left")
    prefer_below = placement.startswith("below")

    x = (
        caret.left - overlay_width - gap
        if prefer_left
        else caret.right + gap
    )
    y = (
        caret.bottom + gap
        if prefer_below
        else caret.top - overlay_height - gap
    )

    if x < work_area.left or x + overlay_width > work_area.right:
        x = (
            caret.right + gap
            if prefer_left
            else caret.left - overlay_width - gap
        )
    if y < work_area.top or y + overlay_height > work_area.bottom:
        y = (
            caret.top - overlay_height - gap
            if prefer_below
            else caret.bottom + gap
        )

    x = max(work_area.left, min(x, work_area.right - overlay_width))
    y = max(work_area.top, min(y, work_area.bottom - overlay_height))
    return x, y


def overlay_window_position(
    caret: ScreenRect,
    cat_size: int,
    work_area: ScreenRect,
    placement: str = "above-right",
) -> tuple[int, int]:
    """Place the cat's own box as before; the window's margin hangs around it."""
    x, y = choose_overlay_position(
        caret, cat_size, cat_size, work_area, placement=placement
    )
    geometry = overlay_geometry(cat_size)
    return x - geometry.left, y - geometry.top


_OPAQUE_RUN = re.compile(rb"[^\x00]+")


def opaque_runs(alpha: Image.Image) -> list[tuple[int, int, int, int]]:
    """One-pixel-high rectangles covering every non-transparent pixel."""
    width = alpha.width
    data = alpha.tobytes()
    return [
        (match.start() - y * width, y, match.end() - match.start(), 1)
        for y in range(alpha.height)
        for match in _OPAQUE_RUN.finditer(data, y * width, (y + 1) * width)
    ]


def burst_direction(
    caret: ScreenRect, window_position: tuple[int, int], cat_size: int,
) -> tuple[str, bool]:
    """Which way effects fly so they never cover the text being typed.

    Returns the side away from the caret and whether the cat sits below it.
    """
    geometry = overlay_geometry(cat_size)
    cat_left = window_position[0] + geometry.left
    cat_top = window_position[1] + geometry.top
    caret_centre = (caret.left + caret.right) / 2
    side = "right" if caret_centre <= cat_left + cat_size / 2 else "left"
    return side, cat_top >= caret.bottom


def make_window_non_interactive(hwnd: int) -> None:
    """Keep the overlay topmost without taking focus or pointer input.

    Tk's ``winfo_id()`` names a child inside the frame window that Windows
    hit-tests, so the click-through style goes on that top-level ancestor
    too; on the child alone the cat's own pixels still catch clicks.
    """
    if not IS_WINDOWS:
        return
    assert user32 is not None
    top_level = user32.GetAncestor(hwnd, GA_ROOT) or hwnd
    for window in dict.fromkeys((hwnd, top_level)):
        style = user32.GetWindowLongW(window, GWL_EXSTYLE)
        style |= (
            WS_EX_TRANSPARENT
            | WS_EX_TOOLWINDOW
            | WS_EX_NOACTIVATE
        )
        if window == top_level:
            # Already layered by -transparentcolor; click-through needs both.
            style |= WS_EX_LAYERED
        user32.SetWindowLongW(window, GWL_EXSTYLE, style)
    user32.SetWindowPos(
        top_level,
        HWND_TOPMOST,
        0,
        0,
        0,
        0,
        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
    )


# How see-through the cat gets while the pointer rests on it, and how long
# that fade takes, so the words underneath stay readable.
HOVER_OPACITY = 0.2
HOVER_FADE_SECONDS = 0.15


def pointer_over_cat(
    pointer: tuple[int, int],
    window_position: tuple[int, int],
    cat_size: int,
) -> bool:
    """Whether the pointer is on the cat, or on a hat or ears above it."""
    geometry = overlay_geometry(cat_size)
    left = window_position[0] + geometry.left
    top = window_position[1]
    x, y = pointer
    return left <= x < left + cat_size and top <= y < top + geometry.height


class HoverFade:
    """Ease the overlay toward see-through while the pointer is on the cat."""

    def __init__(
        self,
        dimmed: float = HOVER_OPACITY,
        seconds: float = HOVER_FADE_SECONDS,
    ) -> None:
        self.dimmed = dimmed
        self.seconds = seconds
        self.level = 1.0
        self._updated_at: float | None = None

    def snap(self, hovering: bool, now: float) -> None:
        self.level = self.dimmed if hovering else 1.0
        self._updated_at = now

    def update(self, hovering: bool, now: float) -> float:
        target = self.dimmed if hovering else 1.0
        if self.seconds <= 0:
            self.level = target
        elif self._updated_at is not None:
            step = (1.0 - self.dimmed) * (now - self._updated_at) / self.seconds
            if self.level < target:
                self.level = min(target, self.level + step)
            else:
                self.level = max(target, self.level - step)
        self._updated_at = now
        return self.level


def _macos_activation_policy_accessors_for_app() -> tuple[
    Callable[[], int],
    Callable[[int], bool],
    Callable[[], bool],
] | None:
    """Return accessors for the current Aqua application's activation policy."""
    global _macos_activation_policy_accessors
    if not IS_MACOS:
        return None
    if _macos_activation_policy_accessors is not None:
        return _macos_activation_policy_accessors

    objc = ctypes.CDLL("/usr/lib/libobjc.A.dylib")
    objc.objc_getClass.restype = ctypes.c_void_p
    objc.objc_getClass.argtypes = [ctypes.c_char_p]
    objc.sel_registerName.restype = ctypes.c_void_p
    objc.sel_registerName.argtypes = [ctypes.c_char_p]
    send_id = ctypes.CFUNCTYPE(
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
    )(("objc_msgSend", objc))
    send_integer = ctypes.CFUNCTYPE(
        ctypes.c_long,
        ctypes.c_void_p,
        ctypes.c_void_p,
    )(("objc_msgSend", objc))
    send_policy = ctypes.CFUNCTYPE(
        ctypes.c_bool,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_long,
    )(("objc_msgSend", objc))
    send_boolean = ctypes.CFUNCTYPE(
        ctypes.c_bool,
        ctypes.c_void_p,
        ctypes.c_void_p,
    )(("objc_msgSend", objc))
    application = send_id(
        objc.objc_getClass(b"NSApplication"),
        objc.sel_registerName(b"sharedApplication"),
    )
    get_selector = objc.sel_registerName(b"activationPolicy")
    set_selector = objc.sel_registerName(b"setActivationPolicy:")
    is_active_selector = objc.sel_registerName(b"isActive")

    def get_policy() -> int:
        return int(send_integer(application, get_selector))

    def set_policy(policy: int) -> bool:
        return bool(send_policy(application, set_selector, policy))

    def is_active() -> bool:
        return bool(send_boolean(application, is_active_selector))

    _macos_activation_policy_accessors = get_policy, set_policy, is_active
    return _macos_activation_policy_accessors


def _raise_macos_window_without_activation(title: str) -> bool:
    """Float one visible Aqua window above other apps without activating it."""
    if not IS_MACOS:
        return False
    from AppKit import NSApplication

    for window in NSApplication.sharedApplication().windows():
        if window.isVisible() and str(window.title()) == title:
            # At the normal level any app that raises its own window while
            # someone types (Firefox does) covers the cat a moment later.
            if window.level() != _MACOS_OVERLAY_WINDOW_LEVEL:
                window.setLevel_(_MACOS_OVERLAY_WINDOW_LEVEL)
            window.orderFrontRegardless()
            return True
    return False


class _MacOSNativeOverlaySurface:
    """Temporarily replace Tk's opaque overlay view with a native image view."""

    def __init__(self, window_title: str) -> None:
        self._window_title = window_title
        self._window: object | None = None
        self._tk_content_view: object | None = None
        self._image_view: object | None = None
        self._images: dict[tuple[str, object, int], object] = {}
        self._cat_size = BASE_SIZE
        self.hat = "none"
        self.glasses = "none"
        self.neck = "none"
        self.back = "none"
        self.ears = "none"

    def set_outfit(self, hat: str, glasses: str, *, neck: str = "none",
                   back: str = "none", ears: str = "none") -> None:
        outfit = (hat, glasses, neck, back, ears)
        if outfit != tuple(getattr(self, slot) for slot in ACCESSORY_SLOTS):
            for slot, value in zip(ACCESSORY_SLOTS, outfit):
                setattr(self, slot, value)
            self._images.clear()

    def set_cat_size(self, points: int) -> None:
        if points != self._cat_size:
            self._cat_size = points
            self._images.clear()

    @property
    def installed(self) -> bool:
        return self._window is not None and self._tk_content_view is not None

    def install(self, variant: str, frame_name: str) -> None:
        if not IS_MACOS:
            return
        from AppKit import (
            NSApplication,
            NSColor,
            NSImageFrameNone,
            NSImageScaleAxesIndependently,
            NSImageView,
        )

        window = next(
            (
                candidate
                for candidate in NSApplication.sharedApplication().windows()
                if candidate.isVisible()
                and str(candidate.title()) == self._window_title
            ),
            None,
        )
        if window is None:
            raise RuntimeError("could not find the mapped Cat Type overlay")

        if not self.installed:
            tk_content_view = window.contentView()
            if self._image_view is None:
                self._image_view = NSImageView.alloc().initWithFrame_(
                    tk_content_view.bounds()
                )
                self._image_view.setImageFrameStyle_(NSImageFrameNone)
                self._image_view.setImageScaling_(
                    NSImageScaleAxesIndependently
                )
                self._image_view.setWantsLayer_(True)
                self._image_view.layer().setOpaque_(False)
            else:
                self._image_view.setFrame_(tk_content_view.bounds())
            self._window = window
            self._tk_content_view = tk_content_view
            window.setContentView_(self._image_view)
            window.setOpaque_(False)
            window.setBackgroundColor_(NSColor.clearColor())
            window.setIgnoresMouseEvents_(True)

        self.set_frame(variant, frame_name)

    def set_frame(self, variant: str, frame: str | FrameState) -> None:
        if not self.installed or self._image_view is None:
            return
        self._image_view.setImage_(self._image(variant, frame))

    def warm(self, variant: str, frame: FrameState) -> None:
        """Render a picture's bytes ahead of time without decoding or showing it."""
        if self.installed:
            self._png(variant, frame, self._scale())

    def _scale(self) -> int:
        return max(1, round(self._window.backingScaleFactor()))

    def _png(self, variant: str, state: FrameState, scale: int) -> bytes:
        return vector_png(
            frame_source_path(ASSETS_ROOT, variant, state.pose),
            state.pose,
            self._cat_size * scale,
            **{slot: getattr(self, slot) for slot in ACCESSORY_SLOTS},
            margin=True,
            state=state,
            scale=scale,
        )

    def _image(self, variant: str, frame: str | FrameState) -> object:
        from AppKit import NSImage

        state = FrameState(pose=frame) if isinstance(frame, str) else frame
        # Still poses keep their plain name as the key.
        key_frame: object = state.pose if state.still else state
        # Render every cat at backing-pixel size, including Retina displays,
        # on a canvas exactly that many times the window's own.
        scale = self._scale()
        key = (variant, key_frame, self._cat_size, scale)
        image = self._images.pop(key, None)
        if image is None:
            from Foundation import NSData

            png = self._png(variant, state, scale)
            image = NSImage.alloc().initWithData_(
                NSData.dataWithBytes_length_(png, len(png))
            )
            if image is None:
                raise RuntimeError(
                    f"could not load native overlay frame {variant}/{state.pose}"
                )
        self._images[key] = image
        geometry = overlay_geometry(self._cat_size, scale)
        while len(self._images) > frame_capacity(geometry.width, geometry.height):
            del self._images[next(iter(self._images))]
        return image

    def set_alpha(self, alpha: float) -> None:
        if self._window is not None:
            self._window.setAlphaValue_(alpha)

    def restore(self) -> None:
        if self._window is None or self._tk_content_view is None:
            return
        self._window.setContentView_(self._tk_content_view)
        self._window = None
        self._tk_content_view = None


@dataclass(frozen=True)
class AppEvent:
    kind: str
    happened_at: float
    paw: PawAction | None = None


class _PortableKeypadKey:
    __slots__ = ()
    _cat_type_keypad = True


_XORG_KEYPAD_KEY = _PortableKeypadKey()


def classify_windows_key(
    vk_code: int,
    scan_code: int = 0,
    flags: int = 0,
) -> PawAction:
    if vk_code == 0x20:
        return "both"
    if vk_code == VK_RETURN:
        return "stomp"
    if vk_code == VK_BACK:
        return "erase"
    if vk_code == 0x10:
        return "right" if scan_code == 0x36 else "left"
    if vk_code in (VK_CONTROL, VK_MENU):
        return "right" if flags & LLKHF_EXTENDED else "left"
    if 0x70 <= vk_code <= 0x75:
        return "left"
    if 0x76 <= vk_code <= 0x7B:
        return "right"
    if vk_code in LEFT_WINDOWS_KEYS:
        return "left"
    if vk_code in RIGHT_WINDOWS_KEYS:
        return "right"
    return "alternate"


def classify_portable_key(key: object) -> PawAction:
    if getattr(key, "_cat_type_keypad", False):
        return "right"
    if IS_MACOS and getattr(key, "vk", None) in MACOS_KEYPAD_VKS:
        return "right"

    char = getattr(key, "char", None)
    if char == " ":
        return "both"
    if char in ("\r", "\n"):
        return "stomp"
    if char in ("\b", "\x7f"):
        return "erase"
    if isinstance(char, str):
        if char.lower() in LEFT_PORTABLE_CHARACTERS:
            return "left"
        if char.lower() in RIGHT_PORTABLE_CHARACTERS:
            return "right"

    name = getattr(key, "name", None)
    if name == "space":
        return "both"
    if name == "enter":
        return "stomp"
    if name == "backspace":
        return "erase"
    if name in LEFT_PORTABLE_KEYS:
        return "left"
    if name in RIGHT_PORTABLE_KEYS or (
        isinstance(name, str) and name.startswith("num_")
    ):
        return "right"
    if isinstance(name, str) and name.startswith("f"):
        try:
            number = int(name[1:])
        except ValueError:
            return "alternate"
        if 1 <= number <= 6:
            return "left"
        if 7 <= number <= 12:
            return "right"
        return "alternate"
    return "alternate"


class AnimationState:
    def __init__(
        self,
        hide_after: float = 0.9,
        pop_out_seconds: float = POP_OUT_SECONDS,
    ) -> None:
        self.hide_after = hide_after
        self.pop_out_seconds = min(max(0.0, pop_out_seconds), hide_after)
        self.last_key_at = 0.0
        self._keep_until = float("-inf")
        self._tap_count = 0
        self._paw: PawAction = "left"
        self._recent: deque[float] = deque(maxlen=6)

    def show_startup(self, now: float) -> None:
        self.last_key_at = now
        self._tap_count = 0
        self._paw = "left"
        self._recent.clear()

    def record_key(
        self,
        now: float,
        paw: PawAction = "alternate",
    ) -> None:
        self.last_key_at = now
        self._tap_count += 1
        paw = {"stomp": "both", "erase": "right"}.get(paw, paw)
        self._paw = (
            "left" if self._tap_count % 2 else "right"
        ) if paw == "alternate" else paw
        self._recent.append(now)

    def keep_visible_until(self, until: float) -> None:
        """Hold the cat at full strength until ``until`` (an animation's end)."""
        self._keep_until = until

    def _visible_until(self) -> float:
        return max(
            self.last_key_at + self.hide_after,
            self._keep_until + self.pop_out_seconds,
        )

    def is_visible(self, now: float) -> bool:
        return self.last_key_at > 0 and now < self._visible_until()

    def leaving(self, now: float) -> float | None:
        """Seconds since the cat began to pop out, or None while it stays."""
        if not self.is_visible(now):
            return None
        started = self._visible_until() - self.pop_out_seconds
        return now - started if now >= started else None

    def frame_name(self, now: float) -> str:
        if now - self.last_key_at > 0.16:
            return "idle"
        if (
            self._paw == "both"
            or len(self._recent) >= 5
            and self._recent[-1] - self._recent[-5] < 0.34
        ):
            return "excited"
        return "tap-left" if self._paw == "left" else "tap-right"


class KeyboardMonitor:
    """Signals activity only. It never turns virtual-key codes into text."""

    def __init__(self, event_queue: queue.SimpleQueue[AppEvent]) -> None:
        self.event_queue = event_queue
        self._thread: threading.Thread | None = None
        self._thread_id = 0
        self._hook = None
        self._callback = None
        self._listener = None
        self._ctrl_down = False
        self._alt_down = False

    def start(self) -> None:
        self._thread = threading.Thread(
            target=self._run, name="keyboard-activity", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        if IS_WINDOWS and self._thread_id:
            assert user32 is not None
            user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        if self._listener is not None:
            self._listener.stop()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)

    def _emit_key(
        self,
        paw: PawAction,
        happened_at: float | None = None,
    ) -> None:
        self.event_queue.put(
            AppEvent(
                "key",
                time.monotonic() if happened_at is None else happened_at,
                paw,
            )
        )

    @staticmethod
    def _portable_listener_type(listener_type: type) -> type:
        backend_module = sys.modules.get(listener_type.__module__)
        keypad_keys = getattr(backend_module, "KEYPAD_KEYS", None)
        if (
            not IS_LINUX
            or listener_type.__module__ != "pynput.keyboard._xorg"
            or not isinstance(keypad_keys, dict)
            or not callable(getattr(listener_type, "_keycode_to_keysym", None))
        ):
            return listener_type

        try:
            keypad_keysyms = frozenset(keypad_keys.values())
        except (AttributeError, TypeError):
            return listener_type
        if not keypad_keysyms or not all(
            isinstance(keysym, int) for keysym in keypad_keysyms
        ):
            return listener_type

        class XorgKeypadListener(listener_type):
            def _event_to_key(self, display: object, event: object) -> object:
                try:
                    keysyms = (
                        self._keycode_to_keysym(display, event.detail, index)
                        for index in range(4)
                    )
                    is_keypad = any(
                        keysym in keypad_keysyms for keysym in keysyms
                    )
                except Exception:
                    # pynput exposes no public Xorg hook before translating
                    # keypad keysyms. If its private internals change, retain
                    # the normal event rather than failing input monitoring.
                    is_keypad = False

                return (
                    _XORG_KEYPAD_KEY
                    if is_keypad
                    else super()._event_to_key(display, event)
                )

        return XorgKeypadListener

    def _run(self) -> None:
        if not IS_WINDOWS:
            self._run_portable()
            return

        assert kernel32 is not None and user32 is not None
        self._thread_id = kernel32.GetCurrentThreadId()

        @HOOKPROC
        def callback(
            code: int, message: wintypes.WPARAM, data_ptr: wintypes.LPARAM
        ) -> int:
            if code == HC_ACTION:
                data = ctypes.cast(
                    data_ptr, ctypes.POINTER(KBDLLHOOKSTRUCT)
                ).contents
                vk = data.vkCode

                if message in (WM_KEYDOWN, WM_SYSKEYDOWN):
                    if vk in (VK_CONTROL, VK_LCONTROL, VK_RCONTROL):
                        self._ctrl_down = True
                    elif vk in (VK_MENU, VK_LMENU, VK_RMENU):
                        self._alt_down = True
                    if vk == VK_Q and self._ctrl_down and self._alt_down:
                        self.event_queue.put(AppEvent("quit", time.monotonic()))
                    else:
                        self._emit_key(
                            classify_windows_key(
                                vk,
                                data.scanCode,
                                data.flags,
                            )
                        )
                elif message in (WM_KEYUP, WM_SYSKEYUP):
                    if vk in (VK_CONTROL, VK_LCONTROL, VK_RCONTROL):
                        self._ctrl_down = False
                    elif vk in (VK_MENU, VK_LMENU, VK_RMENU):
                        self._alt_down = False

            return user32.CallNextHookEx(None, code, message, data_ptr)

        self._callback = callback
        module = kernel32.GetModuleHandleW(None)
        self._hook = user32.SetWindowsHookExW(
            WH_KEYBOARD_LL, callback, module, 0
        )
        if not self._hook:
            self.event_queue.put(AppEvent("hook-error", time.monotonic()))
            return

        message = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(message))
            user32.DispatchMessageW(ctypes.byref(message))

        user32.UnhookWindowsHookEx(self._hook)
        self._hook = None

    def _run_portable(self) -> None:
        try:
            from pynput import keyboard

            ctrl_keys = {keyboard.Key.ctrl, keyboard.Key.ctrl_l, keyboard.Key.ctrl_r}
            alt_keys = {
                keyboard.Key.alt,
                keyboard.Key.alt_l,
                keyboard.Key.alt_r,
                keyboard.Key.alt_gr,
            }

            def on_press(key: object, *_injected: object) -> None:
                if key in ctrl_keys:
                    self._ctrl_down = True
                elif key in alt_keys:
                    self._alt_down = True
                char = getattr(key, "char", None)
                if (
                    char
                    and char.lower() == "q"
                    and self._ctrl_down
                    and self._alt_down
                ):
                    self.event_queue.put(AppEvent("quit", time.monotonic()))
                else:
                    self._emit_key(classify_portable_key(key))

            def on_release(key: object, *_injected: object) -> None:
                if key in ctrl_keys:
                    self._ctrl_down = False
                elif key in alt_keys:
                    self._alt_down = False

            listener_type = self._portable_listener_type(keyboard.Listener)
            self._listener = listener_type(
                on_press=on_press,
                on_release=on_release,
            )
            self._listener.run()
        except Exception as exc:
            if os.environ.get("CAT_TYPE_DEBUG"):
                print(f"Keyboard listener unavailable: {exc}", file=sys.stderr)
            self.event_queue.put(AppEvent("hook-error", time.monotonic()))


class CaretLocator:
    def __init__(
        self,
        debug: bool = False,
        recent_pointer_click: RecentPointerClick | None = None,
    ) -> None:
        self.debug = debug
        self.recent_pointer_click = recent_pointer_click
        self._automation = None
        self._uia = None

    def initialize_uia(self) -> None:
        try:
            import comtypes.client

            comtypes.client.GetModule("UIAutomationCore.dll")
            from comtypes.gen import UIAutomationClient

            self._uia = UIAutomationClient
            self._automation = comtypes.client.CreateObject(
                UIAutomationClient.CUIAutomation8,
                interface=UIAutomationClient.IUIAutomation,
            )
        except Exception as exc:
            if self.debug:
                print(f"UI Automation unavailable: {exc}", file=sys.stderr)
            self._uia = None
            self._automation = None

    def locate(self) -> CaretSnapshot:
        now = time.monotonic()
        if IS_MACOS and self.recent_pointer_click is not None:
            click = self.recent_pointer_click.latest(now)
            if click is not None:
                return CaretSnapshot(
                    now,
                    self._pointer_rect(click.x, click.y),
                    False,
                    "recent-click",
                )

        if not IS_WINDOWS:
            # Accessibility APIs differ considerably between desktop
            # environments. Until a provider returns a usable caret rectangle,
            # anchor the companion at the pointer so typing feedback remains
            # available everywhere.
            pointer_rect = self._locate_pointer()
            if pointer_rect:
                return CaretSnapshot(
                    now,
                    pointer_rect,
                    False,
                    "pointer-fallback",
                )
            return CaretSnapshot(now, None)

        uia_rect, is_password = self._locate_with_uia()
        if is_password:
            return CaretSnapshot(now, None, True, "uia-password")
        if uia_rect:
            return CaretSnapshot(now, uia_rect, False, "uia")

        win32_rect = self._locate_with_win32()
        if win32_rect:
            return CaretSnapshot(now, win32_rect, False, "win32")

        pointer_rect = self._locate_pointer()
        if pointer_rect:
            return CaretSnapshot(
                now,
                pointer_rect,
                False,
                "pointer-fallback",
            )
        return CaretSnapshot(now, None)

    @staticmethod
    def _pointer_rect(left: float, top: float) -> ScreenRect:
        rounded_left = round(left)
        rounded_top = round(top)
        return ScreenRect(
            rounded_left,
            rounded_top,
            rounded_left + 2,
            rounded_top + 20,
        )

    def _locate_pointer(self) -> ScreenRect | None:
        try:
            from pynput.mouse import Controller

            left, top = Controller().position
            return self._pointer_rect(left, top)
        except Exception as exc:
            if self.debug:
                print(f"Pointer lookup failed: {exc}", file=sys.stderr)
            return None

    def _locate_with_win32(self) -> ScreenRect | None:
        assert user32 is not None
        info = GUITHREADINFO(cbSize=ctypes.sizeof(GUITHREADINFO))
        if not user32.GetGUIThreadInfo(0, ctypes.byref(info)) or not info.hwndCaret:
            return None

        top_left = wintypes.POINT(info.rcCaret.left, info.rcCaret.top)
        bottom_right = wintypes.POINT(info.rcCaret.right, info.rcCaret.bottom)
        if not user32.ClientToScreen(info.hwndCaret, ctypes.byref(top_left)):
            return None
        if not user32.ClientToScreen(info.hwndCaret, ctypes.byref(bottom_right)):
            return None

        bottom = bottom_right.y
        right = bottom_right.x
        if bottom <= top_left.y:
            bottom = top_left.y + 18
        if right <= top_left.x:
            right = top_left.x + 2
        return ScreenRect(top_left.x, top_left.y, right, bottom)

    def _locate_with_uia(self) -> tuple[ScreenRect | None, bool]:
        if self._automation is None or self._uia is None:
            return None, False

        try:
            element = self._automation.GetFocusedElement()
            if not element:
                return None, False
            if bool(element.CurrentIsPassword):
                return None, True

            unknown = element.GetCurrentPattern(self._uia.UIA_TextPattern2Id)
            if unknown:
                pattern = unknown.QueryInterface(
                    self._uia.IUIAutomationTextPattern2
                )
                is_active, text_range = pattern.GetCaretRange()
                if is_active and text_range:
                    rect = self._rect_from_uia_range(text_range)
                    if rect:
                        return rect, False

            # Older providers often expose TextPattern but not TextPattern2.
            unknown = element.GetCurrentPattern(self._uia.UIA_TextPatternId)
            if unknown:
                pattern = unknown.QueryInterface(
                    self._uia.IUIAutomationTextPattern
                )
                ranges = pattern.GetSelection()
                if ranges and ranges.Length:
                    rect = self._rect_from_uia_range(ranges.GetElement(0))
                    if rect:
                        return rect, False
        except Exception as exc:
            if self.debug:
                print(f"UI Automation lookup failed: {exc}", file=sys.stderr)
            return None, False
        return None, False

    @staticmethod
    def _rect_from_uia_range(text_range: object) -> ScreenRect | None:
        values = text_range.GetBoundingRectangles()
        coords = tuple(values) if values is not None else ()
        used_character_probe = False
        use_trailing_edge = False

        def has_usable_rectangle(rectangles: tuple) -> bool:
            if len(rectangles) < 4:
                return False
            _, _, width, height = rectangles[-4:]
            return width >= 0 and height > 0

        # UI Automation permits a provider to return no rectangles for a
        # degenerate (zero-length) caret range. Terminals commonly do this.
        # Temporarily include the next character to obtain the caret cell's
        # geometry. If the next character is absent or invisible, include the
        # previous character and use its trailing edge instead.
        if not has_usable_rectangle(coords):
            probe = text_range.Clone()
            moved = probe.MoveEndpointByUnit(
                TEXT_PATTERN_RANGE_ENDPOINT_END,
                TEXT_UNIT_CHARACTER,
                1,
            )
            if moved:
                values = probe.GetBoundingRectangles()
                coords = tuple(values) if values is not None else ()
                used_character_probe = True

            if not has_usable_rectangle(coords):
                probe = text_range.Clone()
                moved = probe.MoveEndpointByUnit(
                    TEXT_PATTERN_RANGE_ENDPOINT_START,
                    TEXT_UNIT_CHARACTER,
                    -1,
                )
                if moved:
                    values = probe.GetBoundingRectangles()
                    coords = tuple(values) if values is not None else ()
                    used_character_probe = True
                    use_trailing_edge = has_usable_rectangle(coords)

        if not has_usable_rectangle(coords):
            return None

        # Use the final rectangle for a collapsed selection/caret at line end.
        left, top, width, height = coords[-4:]
        if use_trailing_edge:
            left += width
        right = left + (2.0 if used_character_probe else max(width, 2.0))
        return ScreenRect(
            round(left), round(top), round(right), round(top + height)
        )


class CaretTracker:
    def __init__(
        self,
        debug: bool = False,
        recent_pointer_click: RecentPointerClick | None = None,
    ) -> None:
        self._locator = CaretLocator(
            debug=debug,
            recent_pointer_click=recent_pointer_click,
        )
        self._snapshot = CaretSnapshot(0.0, None)
        self._snapshot_lock = threading.Lock()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._active_until = 0.0
        self._activity_lock = threading.Lock()
        self._thread = threading.Thread(
            target=self._run, name="caret-tracker", daemon=True
        )

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread.is_alive():
            self._thread.join(timeout=1.0)

    def notify_activity(self, now: float) -> None:
        with self._activity_lock:
            self._active_until = max(self._active_until, now + 1.0)
        self._wake.set()

    def snapshot(self) -> CaretSnapshot:
        with self._snapshot_lock:
            return self._snapshot

    def _run(self) -> None:
        comtypes_module = None
        if IS_WINDOWS:
            import comtypes

            comtypes_module = comtypes
            comtypes_module.CoInitialize()
        try:
            if IS_WINDOWS:
                self._locator.initialize_uia()
            while not self._stop.is_set():
                self._wake.wait(timeout=self._poll_interval())
                self._wake.clear()
                if self._stop.is_set():
                    break
                snapshot = self._locator.locate()
                with self._snapshot_lock:
                    self._snapshot = snapshot
        finally:
            if comtypes_module is not None:
                comtypes_module.CoUninitialize()

    def _poll_interval(self) -> float:
        with self._activity_lock:
            active = time.monotonic() < self._active_until
        return 0.025 if active else 0.25


class _DaemonUpdateRunner:
    """Serialize update jobs on one lazily started daemon thread."""

    def __init__(self) -> None:
        self._jobs: queue.SimpleQueue[
            tuple[Callable[[], None], str]
        ] = queue.SimpleQueue()
        self._start_lock = threading.Lock()
        self._worker: threading.Thread | None = None

    def __call__(
        self,
        target: Callable[[], None],
        name: str,
    ) -> threading.Thread:
        self._jobs.put((target, name))
        with self._start_lock:
            if self._worker is None:
                self._worker = threading.Thread(
                    target=self._run,
                    name="cat-type-updates",
                    daemon=True,
                )
                self._worker.start()
        return self._worker

    def _run(self) -> None:
        while True:
            target, name = self._jobs.get()
            assert self._worker is not None
            self._worker.name = name
            try:
                target()
            except BaseException:
                # Keep servicing later jobs even if a buggy job escapes the
                # controller's ordinary Exception boundary.
                continue


class ControllerUpdateInstaller(Protocol):
    """Normalized orchestration seam for Task 4/5 platform adapters.

    The low-level Windows and Linux installers intentionally keep their
    platform-specific contracts. Thin adapters in those tasks will wrap them
    behind this controller-facing availability/prepare/start shape.
    """

    def availability(self) -> InstallerAvailability: ...

    def prepare(self, package: Path, update: AvailableUpdate) -> object: ...

    def start(self, prepared: object) -> None: ...


class ControllerUpdateService(Protocol):
    """Release discovery and verified-download operations used by controller."""

    def check(
        self,
        platform: str,
        machine: str,
    ) -> AvailableUpdate | None: ...

    def download_verified(
        self,
        update: AvailableUpdate,
        progress: Callable[[int, int], None] | None = None,
    ) -> Path: ...


class ControllerUpdateState(Protocol):
    """Successful-check schedule state used by the update worker."""

    def is_due(self, now: datetime) -> bool: ...

    def record_success(self, now: datetime) -> None: ...

    def skipped_version(self) -> str | None: ...

    def skip_version(self, version: str) -> None: ...

    def record_install_attempt(self, version: str) -> None: ...

    def take_install_attempt(self) -> str | None: ...


class UpdateThreadRunner(Protocol):
    """Runs serialized controller jobs without exposing thread details."""

    def __call__(
        self,
        target: Callable[[], None],
        name: str,
    ) -> object: ...


class ControllerShutdownSignal(Protocol):
    """Nonblocking platform request consumed by the Tk polling loop."""

    @property
    def available(self) -> bool: ...

    def requested(self) -> bool: ...

    def close(self) -> None: ...


class _UnavailableShutdownSignal:
    available = False

    def requested(self) -> bool:
        return False

    def close(self) -> None:
        pass


class _UnavailableUpdateInstaller:
    """Manual-only implementation of the normalized controller seam."""

    RELEASES_URL = RELEASES_URL

    def __init__(self, platform_name: str, frozen: bool | None) -> None:
        is_frozen = (
            bool(getattr(sys, "frozen", False)) if frozen is None else frozen
        )
        if not is_frozen:
            status = (
                "Source checkouts cannot update themselves. "
                "Download a packaged Windows, macOS, or Linux release: "
                f"{self.RELEASES_URL}"
            )
        elif platform_name == "darwin":
            status = (
                "Automatic macOS installation is unavailable. "
                f"Download the latest signed release: {self.RELEASES_URL}"
            )
        else:
            status = (
                "Automatic installation is unavailable in this build. "
                f"Download the latest release: {self.RELEASES_URL}"
            )
        self._availability = InstallerAvailability(False, status)

    def availability(self) -> InstallerAvailability:
        return self._availability

    def prepare(self, package: Path, update: AvailableUpdate) -> object:
        del package, update
        raise RuntimeError("automatic installation is unavailable")

    def start(self, prepared: object) -> None:
        del prepared
        raise RuntimeError("automatic installation is unavailable")


def _default_shutdown_signal(
    platform_name: str,
    frozen: bool,
) -> ControllerShutdownSignal:
    if platform_name == "win32" and frozen:
        return WindowsShutdownSignal()
    return _UnavailableShutdownSignal()


def _create_tk_root() -> tk.Tk:
    """Create a Tk root, recovering from transient Tcl/Tk library races."""
    if not IS_WINDOWS:
        return tk.Tk()
    for attempt in range(2):
        try:
            return tk.Tk()
        except tk.TclError as error:
            message = str(error).lower()
            recoverable = (
                "tcl_findlibrary" in message
                or "usable tk.tcl" in message
                or "couldn't read file" in message
            )
            if not recoverable or attempt == 1:
                raise
            gc.collect()
            time.sleep(0.02)
    raise RuntimeError("unreachable")


def _default_update_prompt_factory(
    platform_name: str,
) -> Callable[..., object] | None:
    if platform_name != "darwin":
        return None
    from update_prompt import MacUpdatePrompt

    return MacUpdatePrompt


def _describe_update_error(error: BaseException) -> str:
    """Return update failure text without errno numbers or file paths."""
    # System call failures carry an errno and usually a path; messages that
    # code raised on purpose (OSError("...")) are already written for people.
    if isinstance(error, OSError) and error.errno is not None:
        reason = error.strerror or type(error).__name__
        return f"Cat Type couldn't use the update files ({reason})."
    return str(error) or type(error).__name__


def _default_update_installer(
    platform_name: str,
    frozen: bool,
    shutdown_available: bool,
) -> ControllerUpdateInstaller:
    if platform_name == "win32" and frozen and shutdown_available:
        return WindowsControllerInstaller()
    if platform_name.startswith("linux") and frozen:
        return LinuxControllerInstaller()
    if platform_name == "darwin" and frozen:
        from macos_updater import MacControllerInstaller

        return MacControllerInstaller()
    return _UnavailableUpdateInstaller(platform_name, frozen)


class CatTypeApp:
    TRANSPARENT_COLOR = "#00ff01"
    MAX_CONTINUITY_SNAPSHOT_AGE_SECONDS = 0.25
    USAGE_FLUSH_INTERVAL_MS = 30_000
    UPDATE_RECHECK_INTERVAL_MS = 3_600_000
    UPDATE_PROMPT_CLICKABLE_DELAY_MS = 250
    SECURE_INPUT_POLL_MS = 2_000
    KEY_SOUND_MAX_WAIT_SECONDS = 0.25

    def __init__(
        self,
        debug: bool = False,
        hold_seconds: float = 1.5,
        settings: AppSettings | None = None,
        settings_store: SettingsStore | None = None,
        update_service: ControllerUpdateService | None = None,
        update_state: ControllerUpdateState | None = None,
        update_installer: ControllerUpdateInstaller | None = None,
        thread_runner: UpdateThreadRunner | None = None,
        confirm_update: Callable[[AvailableUpdate], bool] | None = None,
        update_prompt_factory: Callable[..., object] | None = None,
        platform_name: str = sys.platform,
        machine: str | None = None,
        frozen: bool | None = None,
        now: Callable[[], datetime] | None = None,
        shutdown_signal: ControllerShutdownSignal | None = None,
        usage_tracker: UsageTracker | None = None,
        requires_input_monitoring: bool | None = None,
        input_monitoring_preflight: Callable[[], bool] | None = None,
        input_monitoring_request: Callable[[], bool] | None = None,
        input_monitoring_settings_opener: Callable[[], bool] | None = None,
    ) -> None:
        self.debug = debug
        self.settings_store = settings_store or SettingsStore()
        self._first_run = not self.settings_store.path.exists()
        self.settings = (
            settings
            or AppSettings(
                hold_seconds=hold_seconds,
            )
        ).normalized()
        self._requires_input_monitoring = (
            platform_name == "darwin"
            if requires_input_monitoring is None
            else requires_input_monitoring
        )
        self._input_monitoring_preflight = (
            preflight_input_monitoring
            if input_monitoring_preflight is None
            else input_monitoring_preflight
        )
        self._input_monitoring_request = (
            request_input_monitoring
            if input_monitoring_request is None
            else input_monitoring_request
        )
        self._input_monitoring_settings_opener = (
            open_input_monitoring_settings
            if input_monitoring_settings_opener is None
            else input_monitoring_settings_opener
        )
        if (
            self._requires_input_monitoring
            and platform_name == "darwin"
            and not self._input_monitoring_preflight()
        ):
            self.settings = replace(self.settings, enabled=False)
        self._activity_monitoring_started = False
        self._input_monitoring_requested = False
        self._monitoring_permission_poll_id: str | None = None
        self._secure_input_watch = SecureInputWatch()
        self._secure_input_reader = read_secure_input_state
        self._secure_input_poll_id: str | None = None
        self.events: queue.SimpleQueue[AppEvent] = queue.SimpleQueue()
        self.usage_tracker = usage_tracker or UsageTracker(
            UsageStore(self.settings_store.path.with_name("usage.json"))
        )
        self.keystroke_count = self.usage_tracker.metrics.total_keystrokes
        self.achievement_tracker = AchievementTracker(
            AchievementStore(self.settings_store.path.with_name("achievements.json")),
            self.usage_tracker.metrics,
            beta_eligible=IS_BETA_BUILD,
        )
        self.settings = self._validated_outfit(self.settings)
        self.typing_sounds = TypingSounds(
            lambda: create_sound_player(SOUNDS_ROOT, platform_name)
        )
        self.typing_sounds.configure(
            self.settings.sounds, self.settings.sound_volume
        )
        self.animation = AnimationState(
            hide_after=self.settings.hold_seconds,
            pop_out_seconds=self._pop_out_seconds(),
        )
        self.keyboard = KeyboardMonitor(self.events)
        self.recent_pointer_click = RecentPointerClick()
        self.pointer_clicks = (
            MacOSPointerMonitor(self.recent_pointer_click, debug=debug)
            if platform_name == "darwin"
            else None
        )
        self.tracker = CaretTracker(
            debug=debug,
            recent_pointer_click=(
                self.recent_pointer_click
                if platform_name == "darwin"
                else None
            ),
        )
        self._last_rendered_frame: tuple[str, FrameState] | None = None
        self._last_key_at = 0.0
        self._hook_failed = False
        self._last_debug_at = 0.0
        self._last_debug_source = ""
        self._overlay_visible = False
        self._hover_fade = HoverFade()
        self._anchor_position: tuple[int, int] | None = None
        self._active_variant = CAT_VARIANTS[0]
        self._next_variant_index = 0
        self._settings_window: SettingsWindow | None = None
        self._permission_guide: PermissionGuideWindow | None = None
        self._macos_previous_activation_policy: int | None = None
        self._macos_overlay_surface: _MacOSNativeOverlaySurface | None = None
        self._tray_icon: pystray.Icon | None = None
        self._tray_thread: threading.Thread | None = None
        self._unseen_achievements: set[str] = set()
        self._x_display = None
        self._shutting_down = False
        self._update_status = "Ready to check for updates."
        is_frozen = (
            bool(getattr(sys, "frozen", False)) if frozen is None else frozen
        )
        self._shutdown_signal = (
            _default_shutdown_signal(platform_name, is_frozen)
            if shutdown_signal is None
            else shutdown_signal
        )
        self._initialize_update_controller(
            update_service=(
                UpdateService() if update_service is None else update_service
            ),
            update_state=(
                UpdateStateStore() if update_state is None else update_state
            ),
            update_installer=(
                _default_update_installer(
                    platform_name,
                    is_frozen,
                    self._shutdown_signal.available,
                )
                if update_installer is None
                else update_installer
            ),
            thread_runner=(
                _DaemonUpdateRunner() if thread_runner is None else thread_runner
            ),
            confirm_update=(
                self._confirm_available_update
                if confirm_update is None
                else confirm_update
            ),
            platform_name=platform_name,
            machine=machine or runtime_platform.machine(),
            frozen=is_frozen,
            now=now or (lambda: datetime.now(timezone.utc)),
            prompt_factory=(
                _default_update_prompt_factory(platform_name)
                if update_prompt_factory is None
                else update_prompt_factory
            ),
        )

        self.root = _create_tk_root()
        activation_policy = _macos_activation_policy_accessors_for_app()
        if activation_policy is not None:
            activation_policy[1](_NSAPPLICATION_ACTIVATION_POLICY_ACCESSORY)
        self.root.title("Cat Type")
        if APP_ICON.exists():
            try:
                self.root.iconbitmap(default=str(APP_ICON))
            except tk.TclError:
                pass
        self.root.withdraw()
        self.root.overrideredirect(True)
        self.root.wm_attributes("-topmost", True)
        self._window_background = (
            "systemTransparent" if IS_MACOS else self.TRANSPARENT_COLOR
        )
        self.root.configure(background=self._window_background)
        if IS_WINDOWS:
            self.root.wm_attributes("-transparentcolor", self.TRANSPARENT_COLOR)
        elif IS_MACOS:
            self.root.wm_attributes("-transparent", True)
        else:
            try:
                self.root.wm_attributes("-type", "splash")
            except tk.TclError:
                pass

        if self.settings.cat_style in CAT_VARIANTS:
            self._active_variant = self.settings.cat_style
        self.frames = self._load_frames(
            self.settings.size_percent, (self._active_variant,),
        )
        self.cat_size = max(1, round(BASE_SIZE * self.settings.size_percent / 100))
        self.frame_width = self.frames[self._active_variant]["idle"].width()
        self.frame_height = self.frames[self._active_variant]["idle"].height()
        self.label = tk.Label(
            self.root,
            image=self.frames[self._active_variant]["idle"],
            borderwidth=0,
            highlightthickness=0,
            background=self._window_background,
        )
        self.label.pack()
        self.root.update_idletasks()
        self._make_overlay_non_interactive()
        self.root.withdraw()
        self._frame_hydration_after_id = self.root.after_idle(self._hydrate_frame_variant)
        self.director = AnimationDirector(self.settings.outfit())
        self.animated_frames: FrameCache[ImageTk.PhotoImage] = FrameCache(
            self._render_animated_frame, capacity=self._animated_frame_capacity(),
        )
        self._linux_shapes: FrameCache[list[tuple[int, int, int, int]]] = FrameCache(
            self._linux_shape_rectangles, capacity=self._animated_frame_capacity(),
        )
        self._warm_after_id: str | None = None
        self.root.protocol("WM_DELETE_WINDOW", self.shutdown)
        if IS_MACOS:
            self._macos_overlay_surface = _MacOSNativeOverlaySurface(
                self.root.title()
            )
            self._macos_overlay_surface.set_outfit(**self.settings.outfit())
            self._macos_overlay_surface.set_cat_size(self.cat_size)
        if activation_policy is not None:
            activation_policy[1](_NSAPPLICATION_ACTIVATION_POLICY_PROHIBITED)

    def _initialize_update_controller(
        self,
        *,
        update_service: ControllerUpdateService,
        update_state: ControllerUpdateState,
        update_installer: ControllerUpdateInstaller,
        thread_runner: UpdateThreadRunner,
        confirm_update: Callable[[AvailableUpdate], bool],
        platform_name: str,
        machine: str,
        frozen: bool,
        now: Callable[[], datetime],
        before_handoff: Callable[[UpdateHandoffStage], None] | None = None,
        prompt_factory: Callable[..., object] | None = None,
    ) -> None:
        self.update_events: queue.SimpleQueue[UpdateEvent] = queue.SimpleQueue()
        self._update_prompt_factory = prompt_factory
        self._update_prompt: object | None = None
        self._update_cancel = threading.Event()
        self._update_service = update_service
        self._update_state = update_state
        self._update_installer = update_installer
        self._update_thread_runner = thread_runner
        self._confirm_update = confirm_update
        self._platform_name = platform_name
        self._machine = machine
        self._frozen = frozen
        self._update_now = now
        self._before_update_handoff = before_handoff or (lambda _stage: None)
        self._update_worker: object | None = None
        self._update_worker_active = False
        self._update_lifecycle_lock = threading.RLock()
        self._next_update_operation_id = 0
        self._active_update_operation_id: int | None = None
        self._pending_manual_update_check = False

    def _begin_update_operation(self) -> int | None:
        with self._update_lifecycle_lock:
            if (
                self._shutting_down
                or self._active_update_operation_id is not None
            ):
                return None
            self._next_update_operation_id += 1
            operation_id = self._next_update_operation_id
            self._active_update_operation_id = operation_id
            self._update_worker_active = True
            return operation_id

    def _finish_update_operation(self, operation_id: int) -> bool:
        with self._update_lifecycle_lock:
            if self._active_update_operation_id != operation_id:
                return False
            self._active_update_operation_id = None
            self._update_worker_active = False
            self._update_worker = None
            return True

    def check_for_updates(self, manual: bool = False) -> None:
        prompt = getattr(self, "_update_prompt", None)
        if (
            manual
            and prompt is not None
            and self._active_update_operation_id is not None
        ):
            prompt.bring_to_front(True)
            return
        if not manual:
            if not (
                self._platform_name == "darwin"
                or self._platform_name == "win32"
                or self._platform_name.startswith("linux")
            ):
                return
            # The hourly timer must stay silent until a check is due: no
            # status churn and no installer capability probes.
            if self._frozen and not self._update_state.is_due(self._update_now()):
                return

        operation_id = self._begin_update_operation()
        if operation_id is None:
            if manual:
                with self._update_lifecycle_lock:
                    if not self._shutting_down:
                        self._pending_manual_update_check = True
            return
        self._set_update_status("Checking for updates…", checking=True)

        def check_worker() -> None:
            try:
                supports_discovery = self._frozen and (
                    self._platform_name == "darwin"
                    or self._platform_name == "win32"
                    or self._platform_name.startswith("linux")
                )
                availability = self._update_installer.availability()
                if not supports_discovery:
                    self.update_events.put(
                        UpdateEvent(
                            operation_id,
                            "unavailable",
                            message=availability.status,
                        )
                    )
                    return
                if not manual and not self._update_state.is_due(
                    self._update_now()
                ):
                    self.update_events.put(UpdateEvent(operation_id, "not-due"))
                    return
                update = self._update_service.check(
                    self._platform_name,
                    self._machine,
                )
                checked_at = self._update_now()
                self._update_state.record_success(checked_at)
                if update is not None and not availability.can_install:
                    self.update_events.put(
                        UpdateEvent(
                            operation_id,
                            "unavailable",
                            message=(
                                f"Cat Type {update.version} is available. "
                                f"{availability.status}"
                            ),
                        )
                    )
                    return
                self.update_events.put(
                    UpdateEvent(
                        operation_id,
                        "check-result",
                        update=update,
                        manual=manual,
                    )
                )
            except Exception as error:
                self.update_events.put(
                    UpdateEvent(
                        operation_id,
                        "error",
                        message=_describe_update_error(error),
                    )
                )

        self._update_worker = self._update_thread_runner(
            check_worker,
            "update-check",
        )

    def _schedule_periodic_update_check(self) -> None:
        """Run an automatic check and re-arm; is_due limits it to once a day."""
        if self._shutting_down:
            return
        self.check_for_updates()
        if self._shutting_down:
            return
        self.root.after(
            self.UPDATE_RECHECK_INTERVAL_MS,
            self._schedule_periodic_update_check,
        )

    def _report_failed_update_install(self) -> None:
        """Tell the user when the update they chose to install did not land.

        The install helper reopens the old version when it cannot swap the
        new one in; without this, that failure would be silent.
        """
        try:
            attempted = self._update_state.take_install_attempt()
        except Exception:
            return
        if not attempted:
            return
        try:
            failed = is_newer_version(attempted, APP_VERSION)
        except Exception:
            return
        if not failed:
            return
        self._set_update_status(
            f"Cat Type {attempted} couldn't be installed, so Cat Type "
            f"{APP_VERSION} reopened. Download it from {RELEASES_URL}"
        )
        title = "Cat Type couldn't update"
        message = (
            f"Cat Type {attempted} couldn't be installed. "
            "Download it from the Cat Type releases page."
        )
        icon = getattr(self, "_tray_icon", None)

        def tray_notice() -> None:
            if icon is not None and getattr(icon, "HAS_NOTIFICATION", False):
                try:
                    icon.notify(message, title)
                except Exception:
                    pass

        try:
            if not post_notice(title, message, "update-install-failed", tray_notice):
                tray_notice()
        except Exception:
            pass

    def _clear_pending_manual_update_check(self) -> None:
        with self._update_lifecycle_lock:
            self._pending_manual_update_check = False

    def _replay_pending_manual_update_check(self) -> None:
        with self._update_lifecycle_lock:
            if self._shutting_down or not self._pending_manual_update_check:
                return
            self._pending_manual_update_check = False
        self.check_for_updates(manual=True)

    def _confirm_available_update(self, update: AvailableUpdate) -> bool:
        # An automatic check can open this while the user is typing in another
        # app; make Return answer "No" so a stray keypress never installs.
        manual = getattr(self, "_confirming_manual_update", False)
        return messagebox.askyesno(
            "Cat Type update",
            f"Cat Type {update.version} is available. Download and install it now?",
            parent=self.root,
            default=messagebox.YES if manual else messagebox.NO,
        )

    def _set_update_status(self, text: str, checking: bool = False) -> None:
        self._update_status = text
        if (
            self._settings_window is not None
            and self._settings_window.window.winfo_exists()
        ):
            self._settings_window.set_update_status(text, checking=checking)

    def _drain_update_events(self) -> None:
        while True:
            try:
                event = self.update_events.get_nowait()
            except queue.Empty:
                return
            self._handle_update_event(event)

    def _handle_update_event(self, event: UpdateEvent) -> None:
        with self._update_lifecycle_lock:
            if event.operation_id != self._active_update_operation_id:
                return
        prompt = getattr(self, "_update_prompt", None)
        if event.kind == "progress":
            percent = round(event.received * 100 / event.total) if event.total else 0
            text = f"Downloading update… {percent}%"
            self._set_update_status(text, checking=True)
            if prompt is not None:
                fraction = event.received / event.total if event.total else 0.0
                prompt.show_progress(text, fraction)
            return
        if event.kind == "stage":
            self._set_update_status(event.message, checking=True)
            if prompt is not None:
                prompt.show_progress(event.message, None)
            return

        terminal = event.kind in {
            "not-due",
            "unavailable",
            "error",
            "cancelled",
            "install-started",
        } or (event.kind == "check-result" and event.update is None)
        if terminal:
            self._finish_update_operation(event.operation_id)
        if self._shutting_down:
            return
        if event.kind == "not-due":
            self._set_update_status("Ready to check for updates.")
            self._replay_pending_manual_update_check()
            return
        if event.kind == "unavailable":
            self._clear_pending_manual_update_check()
            self._set_update_status(event.message)
            return
        if event.kind == "error":
            detail = event.message or "Unknown update error"
            self._set_update_status(f"Update failed: {detail}")
            if prompt is not None:
                prompt.show_error(detail)
            self._replay_pending_manual_update_check()
            return
        if event.kind == "cancelled":
            self._clear_pending_manual_update_check()
            self._set_update_status("Update cancelled.")
            self._close_update_prompt()
            return
        if event.kind == "install-started":
            self._clear_pending_manual_update_check()
            self._set_update_status(event.message)
            self._close_update_prompt()
            self.shutdown()
            return
        if event.kind != "check-result":
            return
        # A press of "Check for updates" while an automatic check was already
        # running makes that check's answer the user's own.
        with self._update_lifecycle_lock:
            manual = event.manual or self._pending_manual_update_check
            self._pending_manual_update_check = False
        if event.update is None:
            self._set_update_status("Cat Type is up to date.")
            return

        update = event.update
        if not manual and update.version == self._update_state.skipped_version():
            self._finish_update_operation(event.operation_id)
            self._set_update_status(
                f"Cat Type {update.version} is available (skipped)."
            )
            return
        self._set_update_status(f"Cat Type {update.version} is available.")
        if getattr(self, "_update_prompt_factory", None) is not None:
            self._open_update_prompt(
                update,
                event.operation_id,
                take_focus=manual,
            )
            return
        self._confirming_manual_update = manual
        if not self._confirm_update(update):
            self._finish_update_operation(event.operation_id)
            self._set_update_status("Update cancelled.")
            return
        self._start_update_install(update, event.operation_id)

    def _open_update_prompt(
        self,
        update: AvailableUpdate,
        operation_id: int,
        *,
        take_focus: bool,
    ) -> None:
        self._close_update_prompt()
        factory = self._update_prompt_factory
        assert factory is not None
        if take_focus:
            # The user asked for this check: bring Cat Type forward so the
            # prompt can become the key window and take Return and Escape.
            self._activate_for_update_prompt()
        try:
            self._update_prompt = factory(
                self.root,
                update,
                APP_VERSION,
                take_focus=take_focus,
                on_choice=lambda choice: self._on_update_prompt_choice(
                    choice, update, operation_id
                ),
                on_cancel=self._update_cancel.set,
                on_download_manually=lambda: webbrowser.open(update.html_url),
                on_activate=self._activate_for_update_prompt,
                on_closed=self._on_update_prompt_closed,
            )
        except Exception:
            # The prompt is optional; the cat's animation loop is not.
            self._update_prompt = None
            self._finish_update_operation(operation_id)
            self._set_update_status(
                f"Cat Type {update.version} is available. "
                f"Download it from {RELEASES_URL}"
            )
            self._on_update_prompt_closed()
            return
        if not take_focus:
            # Shown under the idle "prohibited" policy so it cannot steal
            # focus; once on screen, the accessory policy lets a click reach
            # it like any background app's window, still without activating.
            self.root.after(
                self.UPDATE_PROMPT_CLICKABLE_DELAY_MS,
                self._make_update_prompt_clickable,
            )

    def _on_update_prompt_choice(
        self,
        choice: str,
        update: AvailableUpdate,
        operation_id: int,
    ) -> None:
        with self._update_lifecycle_lock:
            if (
                self._shutting_down
                or self._active_update_operation_id != operation_id
            ):
                return
        if choice == "install":
            prompt = self._update_prompt
            if prompt is not None:
                prompt.show_progress("Downloading update… 0%", 0.0)
            self._start_update_install(update, operation_id)
            return
        if choice == "skip":
            try:
                self._update_state.skip_version(update.version)
            except Exception:
                pass
            self._set_update_status(
                f"Cat Type {update.version} is available (skipped)."
            )
        self._finish_update_operation(operation_id)
        self._close_update_prompt()

    def _discard_prepared_update(self, prepared: object) -> None:
        discard = getattr(self._update_installer, "discard", None)
        if discard is None:
            return
        try:
            discard(prepared)
        except Exception:
            pass

    def _close_update_prompt(self) -> None:
        prompt = getattr(self, "_update_prompt", None)
        if prompt is not None:
            prompt.close()
        self._update_prompt = None

    def _on_update_prompt_closed(self) -> None:
        self._update_prompt = None
        settings_window = getattr(self, "_settings_window", None)
        try:
            settings_open = (
                settings_window is not None
                and bool(settings_window.window.winfo_exists())
            )
        except tk.TclError:
            settings_open = False
        if not settings_open:
            self._return_to_macos_background_policy()

    def _make_update_prompt_clickable(self) -> None:
        if getattr(self, "_update_prompt", None) is None:
            return
        activation_policy = _macos_activation_policy_accessors_for_app()
        if activation_policy is not None:
            activation_policy[1](_NSAPPLICATION_ACTIVATION_POLICY_ACCESSORY)

    def _activate_for_update_prompt(self) -> None:
        activation_policy = _macos_activation_policy_accessors_for_app()
        if activation_policy is not None:
            activation_policy[1](_NSAPPLICATION_ACTIVATION_POLICY_ACCESSORY)

    def _start_update_install(
        self,
        update: AvailableUpdate,
        operation_id: int,
    ) -> None:
        with self._update_lifecycle_lock:
            if (
                self._shutting_down
                or self._active_update_operation_id != operation_id
            ):
                return
        self._set_update_status("Downloading update… 0%", checking=True)
        cancel = self._update_cancel
        cancel.clear()

        def progress(received: int, total: int) -> None:
            if cancel.is_set():
                raise UpdateCancelled()
            if received == total and total > 0:
                self.update_events.put(
                    UpdateEvent(
                        operation_id,
                        "stage",
                        message=f"Verifying Cat Type {update.version}…",
                    )
                )
            else:
                self.update_events.put(
                    UpdateEvent(
                        operation_id,
                        "progress",
                        received=received,
                        total=total,
                    )
                )

        def install_worker() -> None:
            terminal = UpdateEvent(operation_id, "cancelled")
            prepared: object | None = None
            started = False
            try:
                package = self._update_service.download_verified(
                    update,
                    progress=progress,
                )
                if cancel.is_set():
                    return
                self.update_events.put(
                    UpdateEvent(
                        operation_id,
                        "stage",
                        message=f"Preparing Cat Type {update.version}…",
                    )
                )
                self._before_update_handoff("prepare")
                with self._update_lifecycle_lock:
                    if self._shutting_down:
                        return
                # Preparing can take tens of seconds on macOS (mount, copy,
                # signature and Gatekeeper checks), so it runs without the
                # lifecycle lock; the Tk thread and Quit never wait on it.
                prepared = self._update_installer.prepare(package, update)
                self.update_events.put(
                    UpdateEvent(
                        operation_id,
                        "stage",
                        message=f"Installing Cat Type {update.version}…",
                    )
                )
                self._before_update_handoff("start")
                with self._update_lifecycle_lock:
                    if self._shutting_down or cancel.is_set():
                        return
                    started = True
                    self._update_installer.start(prepared)
                    # The helper is waiting for Cat Type to quit; remember the
                    # version so the next launch can tell if it never landed.
                    try:
                        self._update_state.record_install_attempt(update.version)
                    except Exception:
                        pass
                    terminal = UpdateEvent(
                        operation_id,
                        "install-started",
                        message=f"Installing Cat Type {update.version}…",
                    )
            except UpdateCancelled:
                pass
            except Exception as error:
                terminal = UpdateEvent(
                    operation_id,
                    "error",
                    message=_describe_update_error(error),
                )
            finally:
                if prepared is not None and (
                    not started or terminal.kind != "install-started"
                ):
                    self._discard_prepared_update(prepared)
                self.update_events.put(terminal)

        self._update_worker = self._update_thread_runner(
            install_worker,
            "update-install",
        )

    def run(self) -> None:
        self._start_tray()
        self._ensure_activity_monitoring()
        # Give immediate visual confirmation when the app starts while a text
        # field is already focused.
        started_at = time.monotonic()
        self.animation.show_startup(started_at)
        self.tracker.notify_activity(started_at)
        self.root.after(16, self._tick)
        self.root.after(
            self.USAGE_FLUSH_INTERVAL_MS,
            self._flush_usage_periodically,
        )
        platform_name = getattr(self, "_platform_name", sys.platform)
        if platform_name in {"darwin", "win32"} or platform_name.startswith(
            "linux"
        ):
            self._report_failed_update_install()
            self.root.after(2000, self.check_for_updates)
            self.root.after(
                self.UPDATE_RECHECK_INTERVAL_MS,
                self._schedule_periodic_update_check,
            )
        if getattr(self, "_requires_input_monitoring", False) and platform_name == "darwin":
            self.root.after(self.SECURE_INPUT_POLL_MS, self._poll_secure_input)
        if self._input_monitoring_missing():
            # Every launch until access is granted: without it the cat can't
            # appear at all. The guide opens Settings afterwards on first run.
            self.root.after(400, self.open_permission_guide)
        elif self._first_run:
            self.root.after(400, self.open_settings)
        self.root.mainloop()

    def _start_activity_monitoring(self) -> None:
        if getattr(self, "_activity_monitoring_started", False):
            return
        pointer_clicks = getattr(self, "pointer_clicks", None)
        if pointer_clicks is not None:
            pointer_clicks.start()
        self.keyboard.start()
        self.tracker.start()
        self._activity_monitoring_started = True
        self._update_tray_monitoring_status()

    def _tray_title(self) -> str:
        suffix = " · New item" if getattr(self, "_unseen_achievements", set()) else ""
        if not getattr(self, "_requires_input_monitoring", False):
            return f"Cat Type{suffix}"
        monitoring_active = (
            self.settings.enabled
            and getattr(self, "_activity_monitoring_started", False)
        )
        if monitoring_active and self._secure_input_blocking():
            holder = self._secure_input_watch.state.holder_label
            return f"Cat Type — Secure Keyboard Entry is on in {holder}{suffix}"
        status = "active" if monitoring_active else "paused"
        return f"Cat Type — Input monitoring {status}{suffix}"

    def _secure_input_blocking(self) -> bool:
        watch = getattr(self, "_secure_input_watch", None)
        return watch is not None and watch.state.enabled

    def _secure_input_menu_label(self, _item: object) -> str:
        holder = self._secure_input_watch.state.holder_name
        return f"Typing Hidden by {holder}…" if holder else "Typing Hidden by Secure Keyboard Entry…"

    def _poll_secure_input(self) -> None:
        """Check every couple of seconds whether another app is hiding typing."""
        self._secure_input_poll_id = None
        if getattr(self, "_shutting_down", False):
            return
        watching = self.settings.enabled and getattr(self, "_activity_monitoring_started", False)
        watch = self._secure_input_watch
        was_blocking = watch.state
        # While the cat is off there is nothing to hide, so nothing to report.
        state = self._secure_input_reader() if watching else SECURE_INPUT_OFF
        notify = watch.update(state, time.monotonic())
        if watch.state != was_blocking:
            self._update_tray_monitoring_status()
            tray_icon = getattr(self, "_tray_icon", None)
            if tray_icon is not None:
                tray_icon.update_menu()
        if notify:
            self._notify_secure_input()
        try:
            self._secure_input_poll_id = self.root.after(
                self.SECURE_INPUT_POLL_MS,
                self._poll_secure_input,
            )
        except tk.TclError:
            pass

    def _notify_secure_input(self) -> None:
        holder = self._secure_input_watch.state.holder_label
        title = "Your cat can't see your typing"
        message = (
            f"{holder[0].upper()}{holder[1:]} has Secure Keyboard Entry on, which "
            "hides typing from other apps. Click the cat in the menu bar to see "
            "how to fix it."
        )
        icon = getattr(self, "_tray_icon", None)

        def tray_notice() -> None:
            if icon is not None and getattr(icon, "HAS_NOTIFICATION", False):
                try:
                    icon.notify(message, title)
                except Exception:
                    pass

        try:
            if not post_notice(title, message, "secure-keyboard-entry", tray_notice):
                tray_notice()
        except Exception:
            # Desktop notifications are optional on some backends.
            pass

    def _settings_menu_label(self, _item: object) -> str:
        return "Settings… · New item" if getattr(self, "_unseen_achievements", set()) else "Settings…"

    def _update_tray_monitoring_status(self) -> None:
        tray_icon = getattr(self, "_tray_icon", None)
        if tray_icon is not None:
            tray_icon.title = self._tray_title()

    def _ensure_activity_monitoring(self) -> None:
        requires_input_monitoring = getattr(
            self,
            "_requires_input_monitoring",
            False,
        )
        if getattr(self, "_activity_monitoring_started", False):
            return
        if requires_input_monitoring and not self.settings.enabled:
            return
        if (
            requires_input_monitoring and self._platform_name == "darwin"
        ):
            if not self._input_monitoring_preflight():
                return
        self._start_activity_monitoring()

    def _poll_input_monitoring_permission(self) -> None:
        self._monitoring_permission_poll_id = None
        if self._shutting_down:
            return
        if self._input_monitoring_preflight():
            self._input_monitoring_requested = False
            self._save_enabled_state(True, monitoring_granted=True)
            return
        self._update_input_monitoring_ui(
            False,
            request_attempted=True,
        )
        self._schedule_input_monitoring_poll()

    def _schedule_input_monitoring_poll(self) -> None:
        if self._monitoring_permission_poll_id is None:
            self._monitoring_permission_poll_id = self.root.after(
                1000,
                self._poll_input_monitoring_permission,
            )

    def _cancel_input_monitoring_poll(self) -> None:
        permission_poll_id = getattr(
            self,
            "_monitoring_permission_poll_id",
            None,
        )
        if permission_poll_id is None:
            return
        try:
            self.root.after_cancel(permission_poll_id)
        except tk.TclError:
            pass
        self._monitoring_permission_poll_id = None

    def _update_input_monitoring_ui(
        self,
        granted: bool,
        *,
        request_attempted: bool = False,
    ) -> None:
        guide = getattr(self, "_permission_guide", None)
        if guide is not None and guide.exists():
            guide.set_status(
                granted=granted,
                opened=request_attempted
                or getattr(self, "_input_monitoring_requested", False),
            )
        settings_window = getattr(self, "_settings_window", None)
        if (
            settings_window is None
            or not settings_window.window.winfo_exists()
        ):
            return
        settings_window.set_enabled(self.settings.enabled)
        settings_window.set_input_monitoring_status(
            granted,
            request_attempted=request_attempted,
        )

    def _save_enabled_state(
        self,
        enabled: bool,
        *,
        monitoring_granted: bool | None = None,
        request_attempted: bool = False,
    ) -> None:
        updated = replace(
            self.settings,
            enabled=enabled,
        )
        try:
            self.settings = self.settings_store.save(updated)
        except OSError:
            self.settings = updated.normalized()
        if enabled:
            self._ensure_activity_monitoring()
        else:
            self._hide()
        if getattr(self, "_tray_icon", None) is not None:
            self._update_tray_monitoring_status()
            self._tray_icon.update_menu()
        if monitoring_granted is None:
            monitoring_granted = (
                self._input_monitoring_preflight()
                if self._platform_name == "darwin"
                else True
            )
        self._update_input_monitoring_ui(
            monitoring_granted,
            request_attempted=request_attempted,
        )

    def _request_input_monitoring_access(self) -> bool:
        granted = self._input_monitoring_preflight()
        if not granted:
            self._input_monitoring_requested = True
            granted = bool(self._input_monitoring_request())
        if granted:
            self._input_monitoring_requested = False
            self._cancel_input_monitoring_poll()
            self._save_enabled_state(True, monitoring_granted=True)
            return True
        self._save_enabled_state(
            False,
            monitoring_granted=False,
            request_attempted=True,
        )
        self._schedule_input_monitoring_poll()
        return False

    def _open_input_monitoring_settings(self) -> bool:
        self._input_monitoring_requested = True
        opened = bool(self._input_monitoring_settings_opener())
        if opened:
            self._schedule_input_monitoring_poll()
        return opened

    def _input_monitoring_missing(self) -> bool:
        return (
            getattr(self, "_requires_input_monitoring", False)
            and getattr(self, "_platform_name", sys.platform) == "darwin"
            and not self._input_monitoring_preflight()
        )

    def _start_input_monitoring_setup(self) -> None:
        """Register Cat Type with macOS, then open the exact settings pane.

        The native request adds Cat Type to the Input Monitoring list (and
        shows macOS's own popup the first time), so the person only has to
        flip its switch. Opening the pane directly covers every later attempt,
        when macOS no longer shows a popup.
        """
        if self._request_input_monitoring_access():
            return
        self._open_input_monitoring_settings()

    def open_permission_guide(self) -> None:
        if not getattr(self, "_requires_input_monitoring", False):
            return
        guide = getattr(self, "_permission_guide", None)
        if guide is not None and guide.exists():
            guide.show(activate=True)
            return
        if getattr(self, "_overlay_visible", False):
            self._hide(reset_anchor=False)
        self._restore_macos_activation_policy()
        activation_policy = _macos_activation_policy_accessors_for_app()
        if activation_policy is not None:
            activation_policy[1](_NSAPPLICATION_ACTIVATION_POLICY_ACCESSORY)
        self._permission_guide = PermissionGuideWindow(
            self.root,
            granted=not self._input_monitoring_missing(),
            opened=getattr(self, "_input_monitoring_requested", False),
            on_open_settings=self._start_input_monitoring_setup,
            on_help=lambda: webbrowser.open(INPUT_MONITORING_HELP_URL),
            on_close=self._permission_guide_closed,
            icon_path=str(APP_ICON) if APP_ICON.exists() else None,
        )

    def _permission_guide_closed(self) -> None:
        self._permission_guide = None
        if getattr(self, "_shutting_down", False):
            return
        if getattr(self, "_first_run", False):
            self._first_run = False
            self.open_settings()
            return
        settings_window = getattr(self, "_settings_window", None)
        if settings_window is None or not settings_window.window.winfo_exists():
            self._return_to_macos_background_policy()

    def shutdown(self) -> None:
        lifecycle_lock = getattr(self, "_update_lifecycle_lock", None)
        if lifecycle_lock is None:
            if self._shutting_down:
                return
            self._shutting_down = True
        else:
            with lifecycle_lock:
                if self._shutting_down:
                    return
                self._shutting_down = True
                self._active_update_operation_id = None
                self._update_worker_active = False
                self._update_worker = None
                self._pending_manual_update_check = False
        update_cancel = getattr(self, "_update_cancel", None)
        if update_cancel is not None:
            update_cancel.set()
        self._close_update_prompt()
        usage_tracker = getattr(self, "usage_tracker", None)
        if usage_tracker is not None:
            usage_tracker.flush()
        achievement_tracker = getattr(self, "achievement_tracker", None)
        if achievement_tracker is not None:
            achievement_tracker.flush()
        shutdown_signal = getattr(self, "_shutdown_signal", None)
        if shutdown_signal is not None:
            shutdown_signal.close()
        self._hide()
        hydration_id = getattr(self, "_frame_hydration_after_id", None)
        if hydration_id is not None:
            self.root.after_cancel(hydration_id)
            self._frame_hydration_after_id = None
        self._cancel_warming()
        for attribute in ("_monitoring_permission_poll_id", "_secure_input_poll_id"):
            poll_id = getattr(self, attribute, None)
            if poll_id is not None:
                try:
                    self.root.after_cancel(poll_id)
                except tk.TclError:
                    pass
                setattr(self, attribute, None)
        if self._tray_icon is not None:
            self._tray_icon.stop()
        pointer_clicks = getattr(self, "pointer_clicks", None)
        if pointer_clicks is not None:
            pointer_clicks.stop()
        typing_sounds = getattr(self, "typing_sounds", None)
        if typing_sounds is not None:
            typing_sounds.close()
        self.keyboard.stop()
        self.tracker.stop()
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def _flush_usage_periodically(self) -> None:
        usage_tracker = getattr(self, "usage_tracker", None)
        if usage_tracker is not None:
            usage_tracker.flush()
        achievement_tracker = getattr(self, "achievement_tracker", None)
        if achievement_tracker is not None:
            achievement_tracker.flush()
        if self._shutting_down:
            return
        try:
            if self.root.winfo_exists():
                self.root.after(
                    self.USAGE_FLUSH_INTERVAL_MS,
                    self._flush_usage_periodically,
                )
        except tk.TclError:
            pass

    def _tick(self) -> None:
        shutdown_signal = getattr(self, "_shutdown_signal", None)
        if shutdown_signal is not None and shutdown_signal.requested():
            self.shutdown()
            return
        if not self.root.winfo_exists():
            return

        self._drain_update_events()
        if self._shutting_down:
            return

        should_quit = False
        while True:
            try:
                event = self.events.get_nowait()
            except queue.Empty:
                break
            if event.kind == "quit":
                should_quit = True
            elif event.kind == "settings":
                self.open_settings()
            elif event.kind == "permission-guide":
                self.open_permission_guide()
            elif event.kind == "toggle":
                self._set_enabled(not self.settings.enabled)
            elif event.kind == "hook-error":
                self._hook_failed = True
            elif event.kind == "key":
                assert event.paw is not None
                self._handle_key_activity(event.happened_at, event.paw)

        if should_quit:
            self.shutdown()
            return
        if self._hook_failed:
            self._hook_failed = False
            print(
                "Could not install the keyboard activity listener. "
                "Check the operating system's input-monitoring permissions.",
                file=sys.stderr,
            )
            self.shutdown()
            return

        now = time.monotonic()
        snapshot = self.tracker.snapshot()
        self._release_key_sounds(snapshot, now)
        snapshot_is_current = snapshot.captured_at >= self._last_key_at - 0.05
        snapshot_allows_continuity = (
            self._overlay_visible
            and self._anchor_position is not None
            and now - snapshot.captured_at
            <= self.MAX_CONTINUITY_SNAPSHOT_AGE_SECONDS
        )

        if (
            self.settings.enabled
            and
            self.animation.is_visible(now)
            and (snapshot_is_current or snapshot_allows_continuity)
            and snapshot.rect is not None
            and not snapshot.is_password
        ):
            self._show(snapshot, now)
        else:
            reset_anchor = (
                not self.animation.is_visible(now) or snapshot.is_password
            )
            self._hide(reset_anchor=reset_anchor)

        self.root.after(16, self._tick)

    def _handle_key_activity(
        self,
        happened_at: float,
        paw: PawAction,
    ) -> None:
        if not self.settings.enabled:
            return
        if not self.animation.is_visible(happened_at):
            self._anchor_position = None
        self._last_key_at = happened_at
        usage_tracker = getattr(self, "usage_tracker", None)
        if usage_tracker is None:
            self.keystroke_count += 1
            usage_metrics = UsageMetrics(
                total_keystrokes=self.keystroke_count,
            )
        else:
            usage_metrics = usage_tracker.record()
            self.keystroke_count = usage_metrics.total_keystrokes
        self.animation.record_key(happened_at, paw)
        self._queue_key_sound(happened_at, paw)
        director = getattr(self, "director", None)
        if director is not None:
            director.record_key(happened_at, paw)
        self.tracker.notify_activity(happened_at)
        achievement_tracker = getattr(self, "achievement_tracker", None)
        earned = achievement_tracker.evaluate(
            usage_metrics, recorded_at=getattr(usage_tracker, "last_recorded_at", None),
        ) if achievement_tracker else ()
        if (
            self._settings_window is not None
            and self._settings_window.window.winfo_exists()
        ):
            self._settings_window.update_usage_metrics(usage_metrics)
            if earned:
                self._settings_window.update_unlocks(achievement_tracker.unlocked, earned)
        if earned:
            unseen = getattr(self, "_unseen_achievements", None)
            if unseen is None:
                unseen = self._unseen_achievements = set()
            unseen.update(item.id for item in earned)
            self._update_tray_monitoring_status()
            self._notify_accessories(earned)

    def _queue_key_sound(self, happened_at: float, paw: PawAction) -> None:
        typing_sounds = getattr(self, "typing_sounds", None)
        if typing_sounds is None or not typing_sounds.enabled:
            return
        pending = getattr(self, "_pending_key_sounds", None)
        if pending is None:
            pending = self._pending_key_sounds = deque(maxlen=16)
        pending.append((happened_at, paw))

    def _release_key_sounds(self, snapshot: CaretSnapshot, now: float) -> None:
        """Play queued key sounds only once the caret is known to be safe.

        The snapshot read at key time describes the caret before that key,
        so a person who clicks into a password field and types at once could
        otherwise hear taps. Fail closed instead: a sound waits for a
        snapshot whose lookup began after its key, plays only where the cat itself
        may appear, and is dropped if no such snapshot arrives in time.
        """
        pending = getattr(self, "_pending_key_sounds", None)
        if not pending:
            return
        typing_sounds = getattr(self, "typing_sounds", None)
        if typing_sounds is None or not typing_sounds.enabled or not self.settings.enabled:
            pending.clear()
            return
        while pending:
            happened_at, paw = pending[0]
            # Both clocks are time.monotonic(), and captured_at is stamped
            # when the caret lookup starts, so this snapshot looked after the
            # key. Unlike the cat's own drawing rule, no slack is allowed.
            if snapshot.captured_at > happened_at:
                pending.popleft()
                if snapshot.rect is not None and not snapshot.is_password:
                    typing_sounds.on_key(happened_at, paw)
            elif now - happened_at > self.KEY_SOUND_MAX_WAIT_SECONDS:
                pending.popleft()
            else:
                return

    def _notify_accessories(self, earned: tuple[Accessory, ...]) -> None:
        icon = getattr(self, "_tray_icon", None)
        title, message = unlock_notice_text(earned)
        variant = getattr(self, "_active_variant", CAT_VARIANTS[0])
        picture: list[Path] = []

        def notify() -> None:
            try:
                # macOS shows a native notice with the Cat Type icon and a
                # picture of the cat wearing what it unlocked; the tray's
                # notice is the fallback elsewhere and outside the app bundle.
                identifier = "unlock-" + "-".join(item.id for item in earned)
                if sys.platform == "darwin":
                    rendered = unlock_notice_picture(earned[0], variant)
                    if rendered is not None:
                        picture.append(rendered)
                    if post_notice(title, message, identifier, tray_notice,
                                   str(rendered) if rendered else None):
                        return
                tray_notice()
            except Exception:
                # Desktop notifications are optional on some backends.
                pass

        def tray_notice() -> None:
            # macOS keeps the picture only when it delivers the notice itself.
            for path in picture:
                path.unlink(missing_ok=True)
            if icon is not None and getattr(icon, "HAS_NOTIFICATION", False):
                try:
                    icon.notify(message, title)
                except Exception:
                    pass

        threading.Thread(target=notify, name="cat-type-unlock-notice", daemon=True).start()

    def _show(self, snapshot: CaretSnapshot, now: float) -> None:
        assert snapshot.rect is not None
        native_surface = self._macos_overlay_surface
        appearing = self._anchor_position is None
        if self._anchor_position is None:
            area = work_area_for(snapshot.rect)
            self._anchor_position = overlay_window_position(
                snapshot.rect,
                self.cat_size,
                area,
                placement=self.settings.placement,
            )
            if self.settings.cat_style == "alternate":
                self._active_variant = CAT_VARIANTS[self._next_variant_index]
                self._next_variant_index = (
                    self._next_variant_index + 1
                ) % len(CAT_VARIANTS)
            else:
                self._active_variant = self.settings.cat_style
            director = getattr(self, "director", None)
            if director is not None:
                side, below = burst_direction(
                    snapshot.rect, self._anchor_position, self.cat_size,
                )
                director.appear(now, side=side, below=below)
                self._warm_animated_frames()

        opacity = self._hover_level(now, appearing)
        if native_surface is not None and native_surface.installed:
            native_surface.set_alpha(opacity)
        elif native_surface is not None:
            # Never expose Tk's opaque black backing while the native
            # transparent surface is being installed.
            self.root.wm_attributes("-alpha", 0.0)
        else:
            self.root.wm_attributes("-alpha", opacity)

        self._ensure_frame_variant(self._active_variant)
        state = self._frame_state(now)
        frame_name = state.pose
        rendered_frame = (self._active_variant, state)
        if rendered_frame != self._last_rendered_frame:
            if native_surface is not None and native_surface.installed:
                native_surface.set_frame(self._active_variant, state)
            else:
                self.label.configure(
                    image=self._overlay_image(self._active_variant, state)
                )
            self._shape_linux_overlay(self._active_variant, state)
            self._last_rendered_frame = rendered_frame

        x, y = self._anchor_position
        if not self._overlay_visible:
            self.label.configure(
                image=self._overlay_image(self._active_variant, state)
            )
            self.root.geometry(
                f"{self.frame_width}x{self.frame_height}+{x}+{y}"
            )
            activation_policy = _macos_activation_policy_accessors_for_app()
            if activation_policy is not None and not activation_policy[2]():
                previous_policy = activation_policy[0]()
                if (
                    previous_policy
                    != _NSAPPLICATION_ACTIVATION_POLICY_PROHIBITED
                    and activation_policy[1](
                        _NSAPPLICATION_ACTIVATION_POLICY_PROHIBITED
                    )
                ):
                    self._macos_previous_activation_policy = previous_policy
            try:
                self.root.deiconify()
                self.root.lift()
                self._make_overlay_non_interactive()
                self.root.update_idletasks()
                if native_surface is not None:
                    native_surface.install(self._active_variant, state)
                    native_surface.set_alpha(opacity)
                _raise_macos_window_without_activation(self.root.title())
                if IS_MACOS:
                    self.root.after_idle(
                        _raise_macos_window_without_activation,
                        self.root.title(),
                    )
                    for delay_ms in (25, 75, 175):
                        self.root.after(
                            delay_ms,
                            _raise_macos_window_without_activation,
                            self.root.title(),
                        )
            except BaseException:
                if native_surface is not None:
                    native_surface.restore()
                self._restore_macos_activation_policy()
                raise
            self._overlay_visible = True

        if self.debug and (
            snapshot.source != self._last_debug_source
            or now - self._last_debug_at > 0.5
        ):
            print(
                f"caret={snapshot.source} "
                f"({snapshot.rect.left},{snapshot.rect.top}) "
                f"cat=({x},{y}) frame={frame_name}",
                flush=True,
            )
            self._last_debug_at = now
            self._last_debug_source = snapshot.source

    def _hide(self, reset_anchor: bool = True) -> None:
        if self._overlay_visible:
            native_surface = self._macos_overlay_surface
            if native_surface is not None and native_surface.installed:
                native_surface.set_alpha(0.0)
                native_surface.restore()
            self.root.withdraw()
            self._overlay_visible = False
            self._restore_macos_activation_policy()
        if reset_anchor:
            self._anchor_position = None
            self._cancel_warming()
        self.root.wm_attributes("-alpha", 1.0)

    def _hover_level(self, now: float, appearing: bool) -> float:
        """How opaque the pointer lets the cat be: dimmed while it rests on it."""
        hover = getattr(self, "_hover_fade", None)
        if hover is None or self._anchor_position is None:
            return 1.0
        try:
            pointer = self.root.winfo_pointerxy()
        except tk.TclError:
            return hover.level
        hovering = pointer_over_cat(pointer, self._anchor_position, self.cat_size)
        if appearing:
            # A cat that pops up under a resting pointer starts see-through.
            hover.snap(hovering, now)
        return hover.update(hovering, now)

    def _make_overlay_non_interactive(self) -> None:
        make_window_non_interactive(self.root.winfo_id())
        if IS_LINUX:
            self._shape_linux_overlay(self._active_variant, "idle")

    def _restore_macos_activation_policy(self) -> None:
        previous_policy = getattr(
            self,
            "_macos_previous_activation_policy",
            None,
        )
        if previous_policy is None:
            return
        activation_policy = _macos_activation_policy_accessors_for_app()
        if activation_policy is not None:
            activation_policy[1](previous_policy)
        self._macos_previous_activation_policy = None

    def _shape_linux_overlay(self, variant: str, frame: str | FrameState) -> None:
        """Use X Shape for a transparent, click-through overlay on X11."""
        if not IS_LINUX:
            return
        state = FrameState(pose=frame) if isinstance(frame, str) else frame
        try:
            from Xlib import X, display
            from Xlib.ext import shape

            if self._x_display is None:
                self._x_display = display.Display()
            window = self._x_display.create_resource_object(
                "window",
                self.root.winfo_id(),
            )
            shapes = getattr(self, "_linux_shapes", None)
            rectangles = (
                shapes.get(variant, state)
                if shapes is not None
                else CatTypeApp._linux_shape_rectangles(self, variant, state)
            )

            window.shape_rectangles(
                shape.SO.Set,
                shape.SK.Bounding,
                X.YXBanded,
                0,
                0,
                rectangles,
            )
            window.shape_rectangles(
                shape.SO.Set,
                shape.SK.Input,
                X.YXBanded,
                0,
                0,
                [],
            )
            self._x_display.sync()
        except Exception as exc:
            if self.debug:
                print(f"X11 window shaping unavailable: {exc}", file=sys.stderr)

    def _animated_frame_capacity(self) -> int:
        geometry = overlay_geometry(self.cat_size)
        return frame_capacity(geometry.width, geometry.height)

    def _linux_shape_rectangles(
        self, variant: str, state: FrameState,
    ) -> list[tuple[int, int, int, int]]:
        with load_frame(
            APP_DIR / "assets",
            variant,
            state.pose,
            self.cat_size,
            color_key_safe=True,
            margin=True,
            state=state,
            **{slot: getattr(self.settings, slot, "none") for slot in ACCESSORY_SLOTS},
        ) as source:
            return opaque_runs(source.convert("RGBA").getchannel("A"))

    def _pop_out_seconds(self) -> float:
        # Without animations there is no pop-out: the cat simply goes.
        return POP_OUT_SECONDS if self.settings.animations else 0.0

    def _frame_state(self, now: float) -> FrameState:
        pose = self.animation.frame_name(now)
        director = getattr(self, "director", None)
        if not self.settings.animations or director is None:
            return FrameState(pose=pose)
        state = director.frame_state(
            now, pose, leaving=self.animation.leaving(now),
        )
        # Whatever has started plays to its end before the cat fades away.
        self.animation.keep_visible_until(director.busy_until())
        return state

    def _render_animated_frame(self, variant: str, state: FrameState) -> ImageTk.PhotoImage:
        return ImageTk.PhotoImage(
            load_frame(
                ASSETS_ROOT, variant, state.pose, self.cat_size,
                color_key_safe=IS_WINDOWS or IS_LINUX,
                margin=True,
                state=state,
                **{slot: getattr(self.settings, slot, "none") for slot in ACCESSORY_SLOTS},
            ),
            master=self.root,
        )

    def _overlay_image(self, variant: str, state: FrameState) -> object:
        if state.still:
            return self.frames[variant][state.pose]
        return self.animated_frames.get(variant, state)

    def _warm_animated_frames(self) -> None:
        """Queue likely pictures and render them one per idle moment."""
        if not self.settings.animations:
            return
        states = [state for state in self.director.likely_states() if not state.still]
        # Warm the rendered bytes only: decoding them later costs ~1 ms, and
        # the few decoded pictures kept are not evicted by warming.
        self._warm_queue = [(self._active_variant, state) for state in states]
        if getattr(self, "_warm_after_id", None) is None:
            self._warm_after_id = self.root.after_idle(self._warm_step)

    def _warm_step(self) -> None:
        self._warm_after_id = None
        native_surface = getattr(self, "_macos_overlay_surface", None)
        queue_ = getattr(self, "_warm_queue", [])
        if queue_:
            variant, state = queue_.pop(0)
            if native_surface is not None:
                native_surface.warm(variant, state)
            else:
                vector_png(
                    frame_source_path(ASSETS_ROOT, variant, state.pose), state.pose,
                    self.cat_size, margin=True, state=state,
                    **{slot: getattr(self.settings, slot, "none") for slot in ACCESSORY_SLOTS},
                )
        more = bool(queue_)
        if more and not self._shutting_down:
            self._warm_after_id = self.root.after_idle(self._warm_step)

    def _cancel_warming(self) -> None:
        after_id = getattr(self, "_warm_after_id", None)
        if after_id is not None:
            self.root.after_cancel(after_id)
            self._warm_after_id = None
        self._warm_queue = []

    def _load_frames(
        self,
        size_percent: int,
        variants: tuple[str, ...] | None = None,
    ) -> dict[str, dict[str, tk.PhotoImage | ImageTk.PhotoImage]]:
        size = max(1, round(BASE_SIZE * size_percent / 100))
        return {
            variant: {
                name: ImageTk.PhotoImage(
                    load_frame(
                        ASSETS_ROOT, variant, name, size,
                        color_key_safe=IS_WINDOWS or IS_LINUX,
                        margin=True,
                        **{slot: getattr(self.settings, slot, "none") for slot in ACCESSORY_SLOTS},
                    ),
                    master=self.root,
                )
                for name in FRAME_NAMES
            }
            for variant in (CAT_VARIANTS if variants is None else variants)
        }

    def _ensure_frame_variant(self, variant: str) -> None:
        if variant not in self.frames:
            self.frames.update(self._load_frames(self.settings.size_percent, (variant,)))

    def _hydrate_frame_variant(self) -> None:
        self._frame_hydration_after_id = None
        for variant in CAT_VARIANTS:
            if variant not in self.frames:
                self._ensure_frame_variant(variant)
                if any(item not in self.frames for item in CAT_VARIANTS):
                    self._frame_hydration_after_id = self.root.after_idle(self._hydrate_frame_variant)
                break

    def _start_tray(self) -> None:
        import pystray

        with Image.open(APP_ICON) as source:
            tray_image = source.convert("RGBA").copy()
        menu = pystray.Menu(
            pystray.MenuItem(
                self._settings_menu_label,
                lambda _icon, _item: self.events.put(
                    AppEvent("settings", time.monotonic())
                ),
                default=True,
            ),
            pystray.MenuItem(
                "Set Up Input Monitoring…",
                lambda _icon, _item: self.events.put(
                    AppEvent("permission-guide", time.monotonic())
                ),
                visible=lambda _item: self._input_monitoring_missing(),
            ),
            pystray.MenuItem(
                self._secure_input_menu_label,
                lambda _icon, _item: webbrowser.open(SECURE_KEYBOARD_ENTRY_HELP_URL),
                visible=lambda _item: self._secure_input_blocking(),
            ),
            pystray.MenuItem(
                "Enabled",
                lambda _icon, _item: self.events.put(
                    AppEvent("toggle", time.monotonic())
                ),
                checked=lambda _item: self.settings.enabled,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Quit Cat Type",
                lambda _icon, _item: self.events.put(
                    AppEvent("quit", time.monotonic())
                ),
            ),
        )
        tray_options = {}
        if IS_MACOS:
            from AppKit import NSApplication

            tray_options["darwin_nsapplication"] = (
                NSApplication.sharedApplication()
            )
        self._tray_icon = pystray.Icon(
            "cat-type",
            tray_image,
            self._tray_title(),
            menu,
            **tray_options,
        )
        if IS_MACOS:
            self._tray_icon.run_detached(setup=lambda _icon: None)
            self._tray_icon.visible = True
            return
        self._tray_thread = threading.Thread(
            target=self._tray_icon.run,
            name="system-tray",
            daemon=True,
        )
        self._tray_thread.start()

    def open_settings(self) -> None:
        pending = tuple(
            ACCESSORY_BY_ID[item_id]
            for item_id in getattr(self, "_unseen_achievements", set())
            if item_id in ACCESSORY_BY_ID
        )
        if getattr(self, "_overlay_visible", False):
            self._hide(reset_anchor=False)
        self._restore_macos_activation_policy()
        activation_policy = _macos_activation_policy_accessors_for_app()
        if activation_policy is not None:
            activation_policy[1](_NSAPPLICATION_ACTIVATION_POLICY_ACCESSORY)
        if (
            self._settings_window is not None
            and self._settings_window.window.winfo_exists()
        ):
            if pending:
                self._settings_window.set_new_unlocks(pending)
                self._settings_window.show_page("Wardrobe")
            getattr(self, "_unseen_achievements", set()).clear()
            self._update_tray_monitoring_status()
            self._settings_window.show()
            return
        requires_input_monitoring = getattr(
            self,
            "_requires_input_monitoring",
            False,
        )
        input_monitoring_granted = (
            self._input_monitoring_preflight()
            if requires_input_monitoring and self._platform_name == "darwin"
            else None
        )
        if input_monitoring_granted is False and self.settings.enabled:
            self._save_enabled_state(
                False,
                monitoring_granted=False,
                request_attempted=getattr(
                    self,
                    "_input_monitoring_requested",
                    False,
                ),
            )
        self._settings_window = SettingsWindow(
            self.root,
            self.settings,
            self.apply_settings,
            str(APP_ICON) if APP_ICON.exists() else None,
            keystroke_count=self.keystroke_count,
            usage_metrics=(
                self.usage_tracker.metrics
                if getattr(self, "usage_tracker", None) is not None
                else UsageMetrics(total_keystrokes=self.keystroke_count)
            ),
            unlocked_accessories=(
                self.achievement_tracker.unlocked
                if getattr(self, "achievement_tracker", None) is not None
                else set()
            ),
            newly_unlocked=pending,
            on_check_for_updates=lambda: self.check_for_updates(manual=True),
            on_open_release_page=lambda: webbrowser.open(
                _UnavailableUpdateInstaller.RELEASES_URL
            ),
            update_status=getattr(
                self,
                "_update_status",
                "Ready to check for updates.",
            ),
            on_close=self._return_to_macos_background_policy,
            requires_input_monitoring=requires_input_monitoring,
            input_monitoring_granted=input_monitoring_granted,
            input_monitoring_request_attempted=getattr(
                self,
                "_input_monitoring_requested",
                False,
            ),
            on_request_input_monitoring=(
                self.open_permission_guide
                if requires_input_monitoring
                else None
            ),
        )
        if pending:
            self._settings_window.show_page("Wardrobe")
        getattr(self, "_unseen_achievements", set()).clear()
        self._update_tray_monitoring_status()
        if getattr(self, "_update_worker_active", False):
            self._settings_window.set_update_status(
                self._update_status,
                checking=True,
            )

    def _return_to_macos_background_policy(self) -> None:
        guide = getattr(self, "_permission_guide", None)
        if guide is not None and guide.exists():
            return
        # An open update prompt needs the accessory policy to stay clickable.
        if getattr(self, "_update_prompt", None) is not None:
            return
        activation_policy = _macos_activation_policy_accessors_for_app()
        if activation_policy is not None:
            activation_policy[1](_NSAPPLICATION_ACTIVATION_POLICY_PROHIBITED)

    def _validated_outfit(self, settings: AppSettings) -> AppSettings:
        tracker = getattr(self, "achievement_tracker", None)
        return replace(
            settings,
            **{slot: tracker.allowed(value, slot) if tracker else "none"
               for slot, value in settings.outfit().items()},
        )

    def _apply_sound_settings(self, previous: tuple[bool, int]) -> None:
        typing_sounds = getattr(self, "typing_sounds", None)
        if typing_sounds is None:
            return
        current = (self.settings.sounds, self.settings.sound_volume)
        typing_sounds.configure(*current)
        # Turning sound on or moving the volume plays one tap at the new level.
        if self.settings.sounds and current != previous:
            typing_sounds.preview()

    def apply_settings(self, settings: AppSettings) -> None:
        previous_enabled = self.settings.enabled
        previous_size = self.settings.size_percent
        previous_outfit = self.settings.outfit()
        previous_sound = (self.settings.sounds, self.settings.sound_volume)
        settings = self._validated_outfit(settings.normalized())
        requires_input_monitoring = getattr(
            self,
            "_requires_input_monitoring",
            False,
        )
        request_input_monitoring = False
        if requires_input_monitoring:
            request_input_monitoring = (
                settings.enabled
                and self._platform_name == "darwin"
                and not self._input_monitoring_preflight()
            )
            if request_input_monitoring:
                settings = replace(settings, enabled=False)
        if previous_enabled and not settings.enabled and not request_input_monitoring:
            self._input_monitoring_requested = False
            self._cancel_input_monitoring_poll()
        self.settings = self.settings_store.save(settings)
        set_launch_at_startup(self.settings.launch_at_startup)
        self.animation.hide_after = self.settings.hold_seconds
        self.animation.pop_out_seconds = self._pop_out_seconds()
        self._apply_sound_settings(previous_sound)
        if (
            self.settings.size_percent != previous_size
            or self.settings.outfit() != previous_outfit
        ):
            if self._overlay_visible:
                self._hide()
            self.frames = self._load_frames(self.settings.size_percent, (self._active_variant,))
            surface = getattr(self, "_macos_overlay_surface", None)
            self.cat_size = max(1, round(BASE_SIZE * self.settings.size_percent / 100))
            for cache in (getattr(self, "animated_frames", None), getattr(self, "_linux_shapes", None)):
                if cache is not None:
                    cache.clear()
                    cache.set_capacity(self._animated_frame_capacity())
            director = getattr(self, "director", None)
            if director is not None:
                director.set_outfit(self.settings.outfit())
            if surface is not None:
                surface.set_outfit(**self.settings.outfit())
                surface.set_cat_size(self.cat_size)
            self.frame_width = self.frames[self._active_variant]["idle"].width()
            self.frame_height = self.frames[self._active_variant]["idle"].height()
            self.label.configure(
                image=self.frames[self._active_variant]["idle"]
            )
            self._last_rendered_frame = None
        self._anchor_position = None
        if not self.settings.enabled:
            self._hide()
        else:
            self._ensure_activity_monitoring()
        if request_input_monitoring:
            self._request_input_monitoring_access()
        settings_window = getattr(self, "_settings_window", None)
        if settings_window is not None and settings_window.window.winfo_exists():
            settings_window.set_enabled(self.settings.enabled)
        if self._tray_icon is not None:
            self._update_tray_monitoring_status()
            self._tray_icon.update_menu()

    def _set_enabled(self, enabled: bool) -> None:
        if not enabled:
            self._input_monitoring_requested = False
            self._cancel_input_monitoring_poll()
        if (
            enabled
            and getattr(self, "_requires_input_monitoring", False)
            and self._platform_name == "darwin"
            and not self._input_monitoring_preflight()
        ):
            self.open_permission_guide()
            return
        updated = AppSettings(
            **{
                **self.settings.__dict__,
                "enabled": enabled,
            }
        )
        self.apply_settings(updated)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Show a tiny animated cat beside the active text caret."
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Print caret-provider errors to the terminal.",
    )
    parser.add_argument(
        "--preview-cats",
        action="store_true",
        help="Preview the SVG cats and keyboard reactions without changing settings.",
    )
    parser.add_argument(
        "--hold-seconds",
        type=float,
        default=None,
        help="Temporarily override the saved display duration.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    set_per_monitor_dpi_awareness()
    if args.preview_cats:
        from scripts.preview_svg_cat import run_preview

        run_preview()
        return
    if not acquire_single_instance():
        message = (
            "Cat Type is already running. Use its cat icon in the system tray "
            "to open Settings or quit."
        )
        if IS_WINDOWS:
            assert user32 is not None
            user32.MessageBoxW(None, message, "Cat Type", 0x00000040)
        else:
            from tkinter import messagebox

            duplicate_root = _create_tk_root()
            duplicate_root.withdraw()
            messagebox.showinfo("Cat Type", message, parent=duplicate_root)
            duplicate_root.destroy()
        return
    missing = sorted({
        str(frame_source_path(ASSETS_ROOT, variant, name))
        for variant in CAT_VARIANTS
        for name in FRAME_NAMES
        if not frame_source_path(ASSETS_ROOT, variant, name).exists()
    })
    if missing:
        raise SystemExit(f"Missing cat artwork: {', '.join(missing)}")
    settings_store = SettingsStore()
    settings = settings_store.load()
    if args.hold_seconds is not None:
        settings = replace(
            settings,
            hold_seconds=max(0.25, args.hold_seconds),
        ).normalized()
    CatTypeApp(
        debug=args.debug,
        settings=settings,
        settings_store=settings_store,
    ).run()


if __name__ == "__main__":
    main()
