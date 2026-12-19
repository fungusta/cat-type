"""Screenshot helpers for the Windows user-flow board.

Windows only. Captures a top-level window by handle with PrintWindow, so a
window covered by others still captures, and grabs screen regions for
transient surfaces (the tray menu, notifications, the cat overlay).
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from pathlib import Path

from PIL import Image, ImageGrab

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
dwmapi = ctypes.windll.dwmapi

PW_RENDERFULLCONTENT = 0x00000002
DWMWA_EXTENDED_FRAME_BOUNDS = 9


def make_dpi_aware() -> None:
    """Match the app: per-monitor v2, so captures are at physical pixels."""
    try:
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:  # pragma: no cover - older Windows
        user32.SetProcessDPIAware()


def window_rect(hwnd: int) -> tuple[int, int, int, int]:
    """The visible frame (no invisible resize borders)."""
    rect = wintypes.RECT()
    if dwmapi.DwmGetWindowAttribute(
        wintypes.HWND(hwnd), DWMWA_EXTENDED_FRAME_BOUNDS,
        ctypes.byref(rect), ctypes.sizeof(rect),
    ) != 0:
        user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(rect))
    return rect.left, rect.top, rect.right, rect.bottom


def capture_window(hwnd: int, path: Path) -> Path:
    """PrintWindow the whole window, trimmed to its visible frame."""
    full = wintypes.RECT()
    user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(full))
    width, height = full.right - full.left, full.bottom - full.top
    hdc_window = user32.GetWindowDC(wintypes.HWND(hwnd))
    hdc_mem = gdi32.CreateCompatibleDC(hdc_window)
    bitmap = gdi32.CreateCompatibleBitmap(hdc_window, width, height)
    gdi32.SelectObject(hdc_mem, bitmap)
    user32.PrintWindow(wintypes.HWND(hwnd), hdc_mem, PW_RENDERFULLCONTENT)

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [
            ("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
            ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
            ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
            ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
            ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
            ("biClrImportant", wintypes.DWORD),
        ]

    header = BITMAPINFOHEADER()
    header.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    header.biWidth, header.biHeight = width, -height
    header.biPlanes, header.biBitCount = 1, 32
    buffer = ctypes.create_string_buffer(width * height * 4)
    gdi32.GetDIBits(hdc_mem, bitmap, 0, height, buffer, ctypes.byref(header), 0)
    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(hdc_mem)
    user32.ReleaseDC(wintypes.HWND(hwnd), hdc_window)
    image = Image.frombuffer("RGBA", (width, height), buffer, "raw", "BGRA", 0, 1)
    left, top, right, bottom = window_rect(hwnd)
    image = image.crop((left - full.left, top - full.top, right - full.left, bottom - full.top))
    path.parent.mkdir(parents=True, exist_ok=True)
    image.convert("RGB").save(path)
    return path


def capture_region(box: tuple[int, int, int, int], path: Path) -> Path:
    """Grab part of the screen (all monitors) as it is now."""
    image = ImageGrab.grab(bbox=box, all_screens=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path)
    return path


def native_menu_rect() -> tuple[int, int, int, int] | None:
    """Where an open Win32 popup menu (class #32768) is, if one is open."""
    hwnd = user32.FindWindowW("#32768", None)
    if not hwnd or not user32.IsWindowVisible(hwnd):
        return None
    return window_rect(hwnd)


def close_native_menu() -> None:
    """Dismiss an open Win32 popup menu by posting Escape to it."""
    WM_KEYDOWN, VK_ESCAPE = 0x0100, 0x1B
    hwnd = user32.FindWindowW("#32768", None)
    if hwnd:
        user32.PostMessageW(hwnd, WM_KEYDOWN, VK_ESCAPE, 0)


def tk_hwnd(widget) -> int:
    """The Windows frame handle of a Tk toplevel."""
    return int(widget.winfo_toplevel().wm_frame(), 16)
