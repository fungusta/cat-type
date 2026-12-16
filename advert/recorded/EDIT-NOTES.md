# Workday ad: notes for the edit (built by make_workday.py from workday-edit.json; framing tuned there)

Footage: `out/recorded/workday.mkv`. It's 2432×1368 at 60 fps, recorded from screen region (504, 12) of the main monitor. Key and scene log: `out/recorded/workday.log.json`.

Scenes (source seconds: start / typing / end):
- claude-code: 1.50 / 3.13–8.94 / 11.15
- vscode: 11.15 / 12.81–20.70 / 22.90
- docs: 22.90 / 24.20–30.10 / 32.30
- gmail: 32.30 / 33.97–39.31 / 41.71

An app comes to the front about 0.75 s after its scene starts.

## Blur these (region pixels), from the time shown
- Claude Code banner path (shows the Windows username): x 320–1010, y 182–206, from the start. Once VS Code is in front (~11.9 s), clip it to x < 870.
- Docs avatar: x 2105–2160, y 360–410, from ~23.6 s.
- Gmail title bar (shows the email address): x 1080–1440, y 528–562, from ~33.0 s.

## Edit plan
- Output 1920×1080. Use source 1.0–42.16, so the end card lands on a bar at 41.16 s.
- Camera: start on the wide desktop, then eased pans and zooms (view width about 1200–1300 px) to each scene:
  - Claude Code: centre about (650, 740).
  - VS Code: centre about (1360, 380).
  - Docs: centre about (1220, 650).
  - Gmail: centre about (1290, 720).
  - Pull back to wide before the end card.
- Captions: "Meet your new typing buddy." / "In your terminal," / "your code," / "your docs," / "and your emails."
- Sound: a key click per logged key, a pop as each scene starts, and music. `recordedMusic` in `src/music.mjs` currently only spans 17 s; it needs a looping arrangement for about 41 s.
- End card: `out/cat-type-names.mp4`, 7.16–11.0.
