"""Bring a window to the front and give it keyboard focus from a background script, without the
Alt-key trick (Alt alone opens menus in Chrome and Notepad)."""
import ctypes

import win32api
import win32con
import win32gui
import win32process


def bring_to_front(hwnd):
    if win32gui.IsIconic(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    foreground = win32gui.GetForegroundWindow()
    theirs = win32process.GetWindowThreadProcessId(foreground)[0] if foreground else 0
    ours = win32api.GetCurrentThreadId()
    attached = bool(theirs and theirs != ours and ctypes.windll.user32.AttachThreadInput(ours, theirs, True))
    try:
        win32gui.BringWindowToTop(hwnd)
        win32gui.SetForegroundWindow(hwnd)
    finally:
        if attached:
            ctypes.windll.user32.AttachThreadInput(ours, theirs, False)
    return win32gui.GetForegroundWindow() == hwnd
