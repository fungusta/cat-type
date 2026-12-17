"""Edit the workday recording (record_scenes.py, recorded/scenes.json) into an ad.

The camera starts wide on the desktop, then eases in and pans to each app as the cat types there
(Claude Code, VS Code, Docs, Gmail) and pulls back out before the names video's end card. Private
details (the Windows path, the Google avatar, the Gmail address) are pixelated and blurred in the
source frames before anything else, so no frame of the output shows them.

Times in the edit file: `camera` and `blur` are in source seconds (the recording's own clock, as in
the log); `captions` are in ad seconds (0 = `source[0]`). Boxes and views are in source pixels; a
view is [centre x, centre y, width] at 16:9.

Usage (from advert/):
  python recorded/make_workday.py recorded/workday-edit.json            the whole ad
  python recorded/make_workday.py recorded/workday-edit.json --at 5,20  stills at those ad seconds
Needs ffmpeg on PATH or FFMPEG set, node, Pillow, and out/cat-type-names.mp4 (npm run render:names).
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ADVERT = Path(__file__).resolve().parent.parent
FFMPEG = os.environ.get("FFMPEG") or shutil.which("ffmpeg") or "ffmpeg"
FONT = ADVERT / "node_modules/@fontsource/nunito/files/nunito-latin-800-normal.woff"
W, H, FPS = 1920, 1080, 60
CAPTION_FADE = 0.2
PIXELATE = 8  # source pixels per block before the blur

edit = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
stills = [float(t) for t in sys.argv[sys.argv.index("--at") + 1].split(",")] if "--at" in sys.argv else None
work = ADVERT / edit["work_dir"]
work.mkdir(parents=True, exist_ok=True)
take = ADVERT / edit["take"]
log = json.loads((ADVERT / edit["log"]).read_text(encoding="utf-8"))
SW, SH = log["region"][2], log["region"][3]
src_from, src_to = edit["source"]
recording_length = src_to - src_from
card_start, card_end = edit["end_card"]["from"], edit["end_card"]["to"]
duration = recording_length + card_end - card_start


# ---- camera: eased moves between keyframes
def ease(x):
    return x * x * x * (x * (6 * x - 15) + 10)  # smootherstep: no jolt at either end


def view_at(t):
    """The source rectangle (x0, y0, x1, y1) shown at source time t."""
    keys = [(time, edit["views"][name]) for time, name in edit["camera"]]
    if t <= keys[0][0]:
        cx, cy, w = keys[0][1]
    elif t >= keys[-1][0]:
        cx, cy, w = keys[-1][1]
    else:
        i = next(i for i in range(1, len(keys)) if t <= keys[i][0])
        (t0, a), (t1, b) = keys[i - 1], keys[i]
        u = ease((t - t0) / (t1 - t0))
        # Width moves in log space so a zoom feels even all the way in.
        cx, cy = a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u
        w = a[2] * (b[2] / a[2]) ** u
    h = w * H / W
    x0 = min(max(cx - w / 2, 0), SW - w)
    y0 = min(max(cy - h / 2, 0), SH - h)
    return (x0, y0, x0 + w, y0 + h)


def hide_private(frame, t):
    for item in edit["blur"]:
        if item["from"] <= t < item["to"]:
            x0, y0, x1, y1 = item["box"]
            x0, y0, x1, y1 = x0 - 3, y0 - 2, x1 + 3, y1 + 2
            patch = frame.crop((x0, y0, x1, y1))
            small = patch.resize((max(1, (x1 - x0) // PIXELATE), max(1, (y1 - y0) // PIXELATE)), Image.BILINEAR)
            frame.paste(small.resize(patch.size, Image.NEAREST).filter(ImageFilter.GaussianBlur(4)), (x0, y0))


# ---- captions: white Nunito on a soft dark pill, low in the frame
font = ImageFont.truetype(str(FONT), edit.get("caption_size", 64))
captions = []
for caption in edit["captions"]:
    left, top, right, bottom = ImageDraw.Draw(Image.new("RGBA", (1, 1))).textbbox((0, 0), caption["text"], font=font)
    tw, th = right - left, bottom - top
    pad_x, pad_y, margin = 44, 26, 4
    pw, ph = tw + 2 * pad_x, th + 2 * pad_y
    image = Image.new("RGBA", (pw + 2 * margin, ph + 2 * margin), (0, 0, 0, 0))
    ImageDraw.Draw(image).rounded_rectangle((margin, margin, margin + pw, margin + ph), radius=ph // 2, fill=(20, 18, 24, 200))
    image = image.filter(ImageFilter.GaussianBlur(1))
    ImageDraw.Draw(image).text((margin + pad_x - left, margin + pad_y - top), caption["text"], font=font, fill=(255, 255, 255, 255))
    position = (W // 2 - image.width // 2, edit.get("caption_y", 950) - image.height // 2)
    captions.append((image, position, caption["from"], caption["to"]))


def add_captions(frame, ad_t):
    for image, position, start, end in captions:
        if start <= ad_t < end:
            level = min(1.0, (ad_t - start) / CAPTION_FADE, (end - ad_t) / CAPTION_FADE)
            if level < 1:
                image = image.copy()
                image.putalpha(image.getchannel("A").point(lambda v: int(v * level)))
            frame.paste(image, position, image)


def render_frame(frame, ad_t):
    source_t = src_from + ad_t
    hide_private(frame, source_t)
    shot = frame.transform((W, H), Image.EXTENT, view_at(source_t), Image.BICUBIC)
    add_captions(shot, ad_t)
    return shot


def frames(start, count):
    """Source frames from source second `start`, as RGB images."""
    process = subprocess.Popen([FFMPEG, "-v", "error", "-ss", f"{start:.4f}", "-i", str(take), "-frames:v", str(count),
                                "-vf", f"fps={FPS}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    size = SW * SH * 3
    while (data := process.stdout.read(size)) and len(data) == size:
        yield Image.frombytes("RGB", (SW, SH), data)
    process.wait()


if stills is not None:
    for ad_t in stills:
        frame = next(frames(src_from + ad_t, 1))
        path = work / f"workday-{ad_t:g}.png"
        render_frame(frame, ad_t).save(path)
        print("wrote", path)
    sys.exit(0)

# ---- soundtrack: a click per real key (not indent spaces after Enter), a pop as the cat first appears in each app
clicks, indenting, pops, scene = [], False, [], None
for key in log["keys"]:
    indenting = key["key"] == "\n" or (indenting and key["key"] == " ")
    t = key["t"] - src_from
    if not 0 <= t < recording_length:
        continue
    if key["scene"] != scene:
        scene = key["scene"]
        pops.append(round(t, 4))
    if not (indenting and key["key"] == " "):
        clicks.append({"t": round(t, 4), "key": key["key"]})
pops.append(round(recording_length, 4))
plan = {"music": "workday", "duration": duration, "end": recording_length, "hop": recording_length + 2.0, "keys": clicks, "pops": pops}
(work / "workday-plan.json").write_text(json.dumps(plan, indent=1), encoding="utf-8")
subprocess.run(["node", str(ADVERT / "recorded/soundtrack.mjs"), str(work / "workday-plan.json"), str(work / "workday-soundtrack.wav")], check=True)

# ---- the recording, edited frame by frame into a silent clip
count = round(recording_length * FPS)
clip = work / "workday-clip.mp4"
encoder = subprocess.Popen([FFMPEG, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                            "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "14", "-pix_fmt", "yuv420p", str(clip)],
                           stdin=subprocess.PIPE)
written = 0
for i, frame in enumerate(frames(src_from, count)):
    encoder.stdin.write(render_frame(frame, i / FPS).tobytes())
    written += 1
    if written % 300 == 0:
        print(f"{written}/{count} frames", flush=True)
encoder.stdin.close()
encoder.wait()
if written != count:
    sys.exit(f"expected {count} frames, got {written}")

# ---- the clip, then the end card, with the soundtrack
out = ADVERT / edit["output"]
out.parent.mkdir(parents=True, exist_ok=True)
subprocess.run([FFMPEG, "-v", "error", "-y", "-i", str(clip),
                "-ss", str(card_start), "-to", str(card_end), "-i", str(ADVERT / edit["end_card"]["video"]),
                "-i", str(work / "workday-soundtrack.wav"),
                "-filter_complex", f"[0:v]setsar=1,format=yuv420p[a];[1:v]fps={FPS},scale={W}:{H},setsar=1,format=yuv420p[b];[a][b]concat=n=2:v=1:a=0[v]",
                "-map", "[v]", "-map", "2:a", "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out)], check=True)
print("wrote", out, f"{duration:.2f}s")
