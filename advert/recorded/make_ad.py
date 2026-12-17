"""Edit a screen recording of the real Cat Type (made by record_take.py) into an ad.

Cuts the take into segments, zooms in on the cat and text, adds captions, a soundtrack with a key
click on every real keystroke (recorded/soundtrack.mjs), and the names video's end card.

Usage (from advert/): python recorded/make_ad.py recorded/edit.json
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

edit = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
work = ADVERT / edit["work_dir"]
work.mkdir(parents=True, exist_ok=True)
take = ADVERT / edit["take"]
keys = json.loads(take.with_suffix(".keys.json").read_text(encoding="utf-8"))["keys"]
segments = edit["segments"]  # [[source start, source end], ...]


def to_ad_time(t):
    """A source time in the take as ad time, or None if it was cut out."""
    offset = 0.0
    for start, end in segments:
        if start <= t < end:
            return offset + t - start
        offset += end - start
    return None


recording_length = sum(end - start for start, end in segments)
card_start, card_end = edit["end_card"]["from"], edit["end_card"]["to"]
duration = recording_length + card_end - card_start

# ---- soundtrack: clicks on real keys (not the indent spaces typed after Enter), pops as the cat appears
clicks, indenting, streak_starts, previous = [], False, [], None
for key in keys:
    if key["key"] == "\n":
        indenting = True
    elif key["key"] != " ":
        indenting = False
    if previous is None or key["t"] - previous > 1.0:
        streak_starts.append(key["t"])
    previous = key["t"]
    t = to_ad_time(key["t"])
    if t is not None and not (indenting and key["key"] == " "):
        clicks.append({"t": round(t, 4), "key": key["key"]})
pops = [round(t, 4) for t in map(to_ad_time, streak_starts) if t is not None] + [round(recording_length, 4)]
plan = {"duration": duration, "end": recording_length, "hop": recording_length + 2.0, "keys": clicks, "pops": pops}
(work / "plan.json").write_text(json.dumps(plan, indent=1), encoding="utf-8")
subprocess.run(["node", str(ADVERT / "recorded/soundtrack.mjs"), str(work / "plan.json"), str(work / "soundtrack.wav")], check=True)

# ---- captions: white Nunito on a soft dark pill, low in the frame
font = ImageFont.truetype(str(FONT), edit.get("caption_size", 64))
captions = []
for i, caption in enumerate(edit["captions"]):
    image = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    left, top, right, bottom = draw.textbbox((0, 0), caption["text"], font=font)
    tw, th = right - left, bottom - top
    cx, cy = W // 2, edit.get("caption_y", 950)
    pad_x, pad_y = 44, 26
    pill = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(pill).rounded_rectangle(
        (cx - tw // 2 - pad_x, cy - th // 2 - pad_y, cx + tw // 2 + pad_x, cy + th // 2 + pad_y),
        radius=(th + 2 * pad_y) // 2, fill=(20, 18, 24, 200))
    image = Image.alpha_composite(image, pill.filter(ImageFilter.GaussianBlur(1)))
    ImageDraw.Draw(image).text((cx - tw // 2 - left, cy - th // 2 - top), caption["text"], font=font, fill=(255, 255, 255, 255))
    path = work / f"caption-{i}.png"
    image.save(path)
    captions.append((path, caption["from"], caption["to"]))

# ---- video: segments → zoomed recording, captions over it, then the end card
crop = edit["crop"]  # [x, y, w, h] in the take's pixels, 16:9
inputs = ["-i", str(take)]
parts = []
for i, (start, end) in enumerate(segments):
    parts.append(f"[0:v]trim=start={start}:end={end},setpts=PTS-STARTPTS,fps={FPS}[s{i}]")
parts.append("".join(f"[s{i}]" for i in range(len(segments))) + f"concat=n={len(segments)}:v=1:a=0,"
             f"crop={crop[2]}:{crop[3]}:{crop[0]}:{crop[1]},scale={W}:{H}:flags=lanczos,setsar=1,format=yuva420p[rec0]")
label = "rec0"
for i, (path, start, end) in enumerate(captions):
    index = inputs.count("-i")
    inputs += ["-loop", "1", "-t", f"{end - start:.3f}", "-framerate", str(FPS), "-i", str(path)]
    fade = min(0.2, (end - start) / 3)
    parts.append(f"[{index}:v]format=rgba,fade=in:st=0:d={fade}:alpha=1,fade=out:st={end - start - fade:.3f}:d={fade}:alpha=1,"
                 f"setpts=PTS-STARTPTS+{start}/TB[c{i}]")
    parts.append(f"[{label}][c{i}]overlay=eof_action=pass:format=auto[rec{i + 1}]")
    label = f"rec{i + 1}"
card_index = inputs.count("-i")
inputs += ["-ss", str(card_start), "-to", str(card_end), "-i", str(ADVERT / edit["end_card"]["video"])]
parts.append(f"[{label}]format=yuv420p[recf];[{card_index}:v]fps={FPS},scale={W}:{H},setsar=1,format=yuv420p[card]")
parts.append("[recf][card]concat=n=2:v=1:a=0[v]")
audio_index = inputs.count("-i")
inputs += ["-i", str(work / "soundtrack.wav")]
out = ADVERT / edit["output"]
out.parent.mkdir(parents=True, exist_ok=True)
subprocess.run([FFMPEG, "-v", "error", "-y", *inputs, "-filter_complex", ";".join(parts),
                "-map", "[v]", "-map", f"{audio_index}:a", "-c:v", "libx264", "-preset", "slow", "-crf", "16",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out)], check=True)
print("wrote", out, f"{duration:.2f}s")
