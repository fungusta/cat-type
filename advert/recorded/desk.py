"""Clear the main screen for recording, and put it back afterwards.

hide(keep) minimises every visible, unminimised top-level window on the primary monitor except the
ones in `keep`, and writes their handles to a state file; restore() restores exactly those.
"""
import ctypes
import json
import sys
from pathlib import Path

import win32con
import win32gui

ctypes.windll.user32.SetProcessDPIAware()
STATE = Path(__file__).resolve().parents[1] / "out/recorded/hidden-windows.json"
PRIMARY = (0, 0, 3440, 1440)


def on_primary(hwnd):
    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    cx, cy = (left + right) // 2, (top + bottom) // 2
    return PRIMARY[0] <= cx < PRIMARY[2] and PRIMARY[1] <= cy < PRIMARY[3]


def windows():
    found = []

    def visit(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd) or win32gui.IsIconic(hwnd) or not win32gui.GetWindowText(hwnd):
            return
        if win32gui.GetWindow(hwnd, win32con.GW_OWNER):
            return
        ex = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
        if ex & win32con.WS_EX_TOOLWINDOW:
            return
        if win32gui.GetClassName(hwnd) in ("Shell_TrayWnd", "Progman", "WorkerW", "Shell_SecondaryTrayWnd", "Windows.UI.Core.CoreWindow"):
            return
        cloaked = ctypes.c_int(0)
        ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
        if cloaked.value:
            return
        found.append(hwnd)

    win32gui.EnumWindows(visit, None)
    return found


def hide(keep=()):
    hidden = [h for h in windows() if on_primary(h) and h not in keep]
    previous = json.loads(STATE.read_text()) if STATE.exists() else []
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(sorted(set(previous) | set(hidden))))
    for hwnd in hidden:
        win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
    return hidden


def restore():
    if not STATE.exists():
        return []
    hidden = json.loads(STATE.read_text())
    for hwnd in hidden:
        if win32gui.IsWindow(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    STATE.unlink()
    return hidden


if __name__ == "__main__":
    if sys.argv[1] == "hide":
        print("hid", len(hide()))
    else:
        print("restored", len(restore()))
