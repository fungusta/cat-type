"""Record one take of the real Cat Type typing into Notepad.

Opens a fresh single-tab Notepad window (Ctrl+Shift+N from any open Notepad, so no other tab
is ever on screen), places it, records exactly that window with FFmpeg at native size and no
pointer, types the script with natural timing, and logs every key's time and the caret's place at
the start of each typing streak (window pixels), for make_ad.py's camera.

Usage (repo venv, from the repo root): python advert/recorded/record_take.py <take.json> <out-dir>
take.json: {"name", "window": [x, y, w, h], "blank_lines", "indent", "lead_in", "tail",
            "steps": [{"text": str, "cps": n | [start, end]} | {"pause": s} | {"enter": n}]}
Keys and focus are checked before every key: typing stops if Notepad loses focus.
"""
import ctypes
import json
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

import win32con
import win32gui
from pynput.keyboard import Controller, Key
from pynput.mouse import Button, Controller as Mouse

ctypes.windll.user32.SetProcessDPIAware()
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
import cat_type  # noqa: E402  (the app's own caret locator)

FFMPEG = r"C:\Users\Ryzen\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build\bin\ffmpeg.exe"
POINTER_PARK = (3300, 1400)
STREAK_GAP = 1.0

take = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
out_dir = Path(sys.argv[2])
out_dir.mkdir(parents=True, exist_ok=True)
keyboard = Controller()
mouse = Mouse()


def notepad_windows():
    found = []
    win32gui.EnumWindows(lambda h, acc: acc.append(h) if win32gui.IsWindowVisible(h) and win32gui.GetClassName(h) == "Notepad" else None, found)
    return found


def tap(key):
    keyboard.press(key)
    keyboard.release(key)


def frame_bounds(hwnd):
    """The window's visible bounds, without the invisible resize borders GetWindowRect includes."""
    rect = wintypes.RECT()
    ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(rect), ctypes.sizeof(rect))
    return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top


def focus(hwnd):
    tap(Key.alt)  # lets SetForegroundWindow succeed from a background process
    win32gui.SetForegroundWindow(hwnd)
    time.sleep(0.4)


# ---- a fresh Notepad window with one empty tab
before = set(notepad_windows())
if not before:
    subprocess.Popen(["notepad.exe"])
    time.sleep(2)
    before = set(notepad_windows())
focus(next(iter(before)))
with keyboard.pressed(Key.ctrl), keyboard.pressed(Key.shift):
    tap("n")
hwnd = None
for _ in range(50):
    new = [h for h in notepad_windows() if h not in before]
    if new:
        hwnd = new[0]
        break
    time.sleep(0.1)
if hwnd is None:
    sys.exit("no new Notepad window appeared")
time.sleep(0.8)
x, y, w, h = take["window"]
win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
win32gui.SetWindowPos(hwnd, win32con.HWND_TOP, x, y, w, h, win32con.SWP_SHOWWINDOW)
time.sleep(0.5)
bx, by, bw, bh = frame_bounds(hwnd)
bw, bh = bw - bw % 2, bh - bh % 2
mouse.position = (bx + bw // 2, by + bh // 2)
mouse.click(Button.left)
time.sleep(0.8)
if win32gui.GetForegroundWindow() != hwnd:
    sys.exit("the new Notepad window did not take focus; not typing anywhere else")
with keyboard.pressed(Key.ctrl):
    tap("0")
for _ in range(take.get("blank_lines", 0)):
    tap(Key.enter)
for _ in range(take.get("indent", 0)):
    tap(Key.space)
mouse.position = POINTER_PARK
time.sleep(2.6)  # let the cat these keys woke fade away before recording

# ---- record exactly the window, with no pointer
video = out_dir / f"{take['name']}.mkv"
ffmpeg = subprocess.Popen(
    [FFMPEG, "-v", "error", "-y", "-f", "gdigrab", "-framerate", "60", "-draw_mouse", "0",
     "-offset_x", str(bx), "-offset_y", str(by), "-video_size", f"{bw}x{bh}", "-i", "desktop",
     "-c:v", "libx264", "-preset", "ultrafast", "-crf", "10", "-pix_fmt", "yuv444p", str(video)],
    stdin=subprocess.PIPE,
)
started = time.perf_counter()
locator = cat_type.PointerLocator()
locator.initialize_uia()
log, streaks = [], []
last_key = [None]


def now():
    return time.perf_counter() - started


def wait_until(t):
    while now() < t:
        time.sleep(0.0005)


def press(key, char):
    if win32gui.GetForegroundWindow() != hwnd:
        raise SystemExit("Notepad lost focus; stopped typing")
    t = now()
    if last_key[0] is None or t - last_key[0] > STREAK_GAP:
        rect = locator.locate().rect
        caret = None if rect is None else [rect.left - bx, rect.top - by, rect.right - bx, rect.bottom - by]
        streaks.append({"t": round(t, 4), "caret": caret})
    tap(key)
    last_key[0] = now()
    log.append({"t": round(last_key[0], 4), "key": char})


def type_text(text, cps):
    start_cps, end_cps = (cps, cps) if isinstance(cps, (int, float)) else cps
    t = now()
    for i, char in enumerate(text):
        rate = start_cps + (end_cps - start_cps) * i / max(1, len(text) - 1)
        wait_until(t)
        press(Key.space if char == " " else char, char)
        t += 1 / rate


wait_until(take.get("lead_in", 1.0))
for step in take["steps"]:
    if "pause" in step:
        wait_until(now() + step["pause"])
    elif "enter" in step:
        wait_until(now() + 0.2)  # an Enter right after a fast burst can be dropped
        for _ in range(step["enter"]):
            press(Key.enter, "\n")
            wait_until(now() + 0.12)
        for _ in range(step.get("indent", take.get("indent", 0))):
            press(Key.space, " ")
            wait_until(now() + 0.03)
    elif "text" in step:
        type_text(step["text"], step.get("cps", 9))
wait_until(now() + take.get("tail", 3.0))
ffmpeg.communicate(b"q")
(out_dir / f"{take['name']}.keys.json").write_text(
    json.dumps({"window": [bw, bh], "keys": log, "streaks": streaks}, indent=1), encoding="utf-8")
print("recorded", video, f"{bw}x{bh}", "seconds", round(now(), 2), "keys", len(log), "streaks", len(streaks))
