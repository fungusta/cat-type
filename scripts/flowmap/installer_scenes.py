"""Capture the Windows installer wizard, page by page, without installing.

Usage: .venv\\Scripts\\python.exe scripts\\flowmap\\installer_scenes.py SETUP_EXE OUTPUT_DIR SANDBOX_DIR

SETUP_EXE should be a preview build compiled with its own MyAppId, SmokeTest
and MyUninstallable=no, so it shares nothing with a real install. The
install folder is pointed into SANDBOX_DIR before Install is pressed. When
Cat Type is running, the wizard asks to close it: this answers No, so the
running app is never asked to quit, then cancels Setup.
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

import win32con
import win32gui
import win32process

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capture import capture_window, make_dpi_aware  # noqa: E402

make_dpi_aware()
SETUP, OUT, SANDBOX = (Path(a).resolve() for a in sys.argv[1:4])
log = lambda *a: print(*a, flush=True)  # noqa: E731


def windows_of(pid):
    found = []

    def visit(hwnd, _):
        if win32gui.IsWindowVisible(hwnd) and win32process.GetWindowThreadProcessId(hwnd)[1] == pid:
            found.append(hwnd)
        return True

    win32gui.EnumWindows(visit, None)
    return found


def children(hwnd):
    found = []
    win32gui.EnumChildWindows(hwnd, lambda h, _: found.append(h) or True, None)
    return found


def button(parent, *captions):
    for child in children(parent):
        if win32gui.GetWindowText(child).replace("&", "") in captions and win32gui.IsWindowVisible(child):
            return child
    return None


def click(hwnd):
    win32gui.SendMessage(hwnd, win32con.BM_CLICK, 0, 0)


def wait_for(fn, timeout=15.0):
    end = time.time() + timeout
    while time.time() < end:
        value = fn()
        if value:
            return value
        time.sleep(0.2)
    return None


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    install_dir = SANDBOX / "install"
    process = subprocess.Popen([str(SETUP)])

    # Setup relaunches itself as a temporary is-*.tmp process that owns the
    # wizard: find the wizard by class and title, then follow its process.
    def wizard():
        hwnd = win32gui.FindWindow("TWizardForm", None)
        if hwnd and "Cat Type" in win32gui.GetWindowText(hwnd):
            return hwnd
        return None

    form = wait_for(wizard)
    if not form:
        log("no wizard")
        process.kill()
        return
    # Dialogs belong to the wizard's process; the outer Setup.exe waits for
    # it, so process.poll() still says when Setup has ended.
    pid = win32process.GetWindowThreadProcessId(form)[1]

    def dialog():
        for hwnd in windows_of(pid):
            if win32gui.GetClassName(hwnd) == "#32770":
                return hwnd
        return None

    def shot(name, hwnd=None):
        time.sleep(0.8)
        capture_window(hwnd or form, OUT / f"{name}.png")
        log("wrote", name)

    def cancel():
        cancel_button = button(form, "Cancel")
        if cancel_button:
            win32gui.PostMessage(cancel_button, win32con.BM_CLICK, 0, 0)
            box = wait_for(dialog, 5)
            if box:
                shot("install-exit-confirm", box)
                yes = button(box, "Yes")
                if yes:
                    win32gui.PostMessage(yes, win32con.BM_CLICK, 0, 0)
        if wait_for(lambda: process.poll() is not None, 10) is None:
            process.kill()

    try:
        # Page 1: Select Destination Location (modern style has no Welcome).
        shot("install-1-destination")
        # Point the folder into the sandbox before going on.
        for child in children(form):
            if win32gui.GetClassName(child) in ("TEdit", "TNewEdit", "TNewPathEdit") and win32gui.IsWindowVisible(child):
                win32gui.SendMessage(child, win32con.WM_SETTEXT, 0, str(install_dir))
                break
        else:
            log("no folder box: stopping")
            cancel()
            return
        click(button(form, "Next", "Next >"))
        # Page 2: Select Additional Tasks.
        shot("install-2-tasks")
        click(button(form, "Next", "Next >"))
        # Page 3: Ready to Install.
        shot("install-3-ready")
        install = button(form, "Install")
        if not install:
            log("no Install button: stopping")
            cancel()
            return
        win32gui.PostMessage(install, win32con.BM_CLICK, 0, 0)
        # With Cat Type running: "Cat Type must close to updateâ€¦" Yes/No.
        box = wait_for(dialog, 6)
        if box:
            shot("install-close-cat-type", box)
            no = button(box, "No")
            if not no:
                log("no No button: closing the box")
                win32gui.PostMessage(box, win32con.WM_CLOSE, 0, 0)
            else:
                win32gui.PostMessage(no, win32con.BM_CLICK, 0, 0)
            time.sleep(1.0)
            shot("install-4-cannot-continue")
            cancel()
            return
        # Cat Type wasn't running: it installs into the sandbox.
        finish = wait_for(lambda: button(form, "Finish"), 30)
        if finish:
            # Untick "Launch Cat Type" so nothing starts, then show the page.
            for child in children(form):
                if "Launch Cat Type" in win32gui.GetWindowText(child):
                    shot("install-5-finish")
                    win32gui.SendMessage(child, win32con.BM_SETCHECK, 0, 0)
            win32gui.PostMessage(finish, win32con.BM_CLICK, 0, 0)
    except Exception:
        import traceback
        traceback.print_exc()
        cancel()


if __name__ == "__main__":
    main()
