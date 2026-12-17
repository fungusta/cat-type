"""Record the real Cat Type through a day of real work, in one continuous take of the desktop.

The apps are set up beforehand with work already in them (see scenes.json). This clears the rest
of the main screen (desk.py), records a 16:9 region of it with the pointer showing, and for each
scene glides the pointer to the app, clicks where a person would type, and types with a pace that
speeds up. It logs every key, each scene's span, and where the cat's anchor was (the caret, or the
pointer in apps that hide their caret), for make_ad.py's camera and blur.

Usage (repo venv, from the repo root): python advert/recorded/record_scenes.py advert/recorded/scenes.json
Typing stops if the expected window loses focus. The hidden windows are always restored.
"""
import ctypes
import json
import math
import subprocess
import sys
import time
from pathlib import Path

import win32gui
from pynput.keyboard import Controller, Key
from pynput.mouse import Button, Controller as Mouse

ctypes.windll.user32.SetProcessDPIAware()
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1]))
import cat_type  # noqa: E402
import desk  # noqa: E402
import winfocus  # noqa: E402

FFMPEG = r"C:\Users\Ryzen\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build\bin\ffmpeg.exe"

plan = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
out_dir = HERE.parent / plan["out_dir"]
out_dir.mkdir(parents=True, exist_ok=True)
keyboard, mouse = Controller(), Mouse()
locator = cat_type.PointerLocator()
locator.initialize_uia()


def find(title_part):
    """The visible window whose title contains title_part, or whose class is X for "class:X"."""
    found = []
    if title_part.startswith("class:"):
        wanted = title_part[len("class:"):]
        win32gui.EnumWindows(lambda h, acc: acc.append(h) if win32gui.IsWindowVisible(h) and win32gui.GetClassName(h) == wanted else None, found)
    else:
        win32gui.EnumWindows(lambda h, acc: acc.append(h) if win32gui.IsWindowVisible(h) and title_part in win32gui.GetWindowText(h) else None, found)
    if not found:
        sys.exit(f"no window titled like {title_part!r}")
    return found[0]


def ease(u):
    return 0.5 - 0.5 * math.cos(math.pi * u)


def glide(to, seconds):
    """Move the pointer like a hand would: eased, along a slight arc."""
    x0, y0 = mouse.position
    x1, y1 = to
    steps = max(2, int(seconds * 120))
    bow = 0.08 * math.hypot(x1 - x0, y1 - y0)
    for i in range(1, steps + 1):
        u = ease(i / steps)
        arc = math.sin(math.pi * u) * bow
        mouse.position = (x0 + (x1 - x0) * u, y0 + (y1 - y0) * u - arc)
        time.sleep(seconds / steps)


scenes = [{**scene, "hwnd": find(scene["window"])} for scene in plan["scenes"]]
for scene in scenes:
    x, y, w, h = scene["rect"]
    win32gui.ShowWindow(scene["hwnd"], 9)  # SW_RESTORE: un-minimise, un-maximise
    win32gui.SetWindowPos(scene["hwnd"], 0, x, y, w, h, 0x40)
desk.hide(keep=[scene["hwnd"] for scene in scenes])
ffmpeg = None
try:
    for scene in reversed(scenes):  # stack them so the first scene's app starts on top
        winfocus.bring_to_front(scene["hwnd"])
        time.sleep(0.25)
    mouse.position = plan["pointer_start"]
    time.sleep(2.5)  # let anything the setup woke settle and the cat fade

    rx, ry, rw, rh = plan["region"]
    video = out_dir / f"{plan['name']}.mkv"
    ffmpeg = subprocess.Popen(
        [FFMPEG, "-v", "error", "-y", "-f", "gdigrab", "-framerate", "60", "-draw_mouse", "1",
         "-offset_x", str(rx), "-offset_y", str(ry), "-video_size", f"{rw}x{rh}", "-i", "desktop",
         "-c:v", "libx264", "-preset", "ultrafast", "-crf", "10", "-pix_fmt", "yuv444p", str(video)],
        stdin=subprocess.PIPE)
    started = time.perf_counter()
    now = lambda: time.perf_counter() - started  # noqa: E731
    keys, spans = [], []

    def wait_until(t):
        while now() < t:
            time.sleep(0.0005)

    wait_until(plan.get("lead_in", 1.5))
    for scene in scenes:
        span = {"name": scene["name"], "start": round(now(), 3), "window": scene["rect"]}
        glide(scene["click"], scene.get("glide", 0.7))
        winfocus.bring_to_front(scene["hwnd"])
        mouse.click(Button.left)
        time.sleep(0.5)
        if scene.get("pointer_after"):
            glide(scene["pointer_after"], 0.35)
        if win32gui.GetForegroundWindow() != scene["hwnd"]:
            raise SystemExit(f"{scene['name']}: the app did not take focus; stopped")
        typed_from = now()
        start_cps, end_cps = scene.get("cps", [6, 12])
        text = scene["text"]
        anchor = None
        t = now()
        for i, char in enumerate(text):
            if win32gui.GetForegroundWindow() != scene["hwnd"]:
                raise SystemExit(f"{scene['name']}: focus moved; stopped typing")
            wait_until(t)
            keyboard.tap({" ": Key.space, "\n": Key.enter}.get(char, char))
            keys.append({"t": round(now(), 4), "key": char, "scene": scene["name"]})
            if anchor is None:
                rect = locator.locate()
                anchor = None if rect.rect is None else {"source": rect.source, "rect": [rect.rect.left, rect.rect.top, rect.rect.right, rect.rect.bottom]}
            burst = scene.get("burst_from")
            rate = scene["burst_cps"] if burst is not None and i >= len(text) - burst else start_cps + (end_cps - start_cps) * i / max(1, len(text) - 1)
            t += 1 / rate
        span.update(typed_from=round(typed_from, 3), typed_to=round(now(), 3), anchor=anchor, pointer=list(mouse.position))
        wait_until(now() + scene.get("hold", 2.2))
        span["end"] = round(now(), 3)
        spans.append(span)
    wait_until(now() + plan.get("tail", 1.0))
    ffmpeg.communicate(b"q")
    (out_dir / f"{plan['name']}.log.json").write_text(
        json.dumps({"region": plan["region"], "keys": keys, "scenes": spans}, indent=1), encoding="utf-8")
    print("recorded", video, "seconds", round(now(), 2), "keys", len(keys))
finally:
    if ffmpeg is not None and ffmpeg.poll() is None:
        ffmpeg.communicate(b"q")
    desk.restore()
