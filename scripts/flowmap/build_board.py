"""Lay out the Windows user-flow whiteboard and write it as db_write batches.

Usage: python scripts/flowmap/build_board.py BLOBS_JSON OUT_DIR BOARD_URL
BLOBS_JSON maps screenshot names to uploaded asset urls; BOARD_URL is the
board's own link, used for the cards that open its pages. Writes
OUT_DIR/batch-NN.json, each a list of db_write ops (50 at most).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

BOARD_URL = sys.argv[3].rstrip("/")
BLOBS = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
OUT = Path(sys.argv[2])

PAGES = {
    "p1": "Overview",
    "p2": "1 · Install & first launch",
    "p3": "2 · Typing companion",
    "p4": "3 · Tray menu",
    "p5": "4 · Settings",
    "p6": "5 · Unlock & dress up",
    "p7": "6 · Metrics",
    "p8": "7 · Updates",
    "p9": "8 · Pause, quit & uninstall",
    "p10": "9 · About & unlock codes",
}

elements: list[tuple[str, dict]] = []


def add(page, data):
    eid = f"e{len(elements) + 1}"
    data = {"page": page, **data}
    elements.append((eid, data))
    return eid


def text(p, x, y, t, size="body", wrap=None, **kw):
    d = {"type": "text", "x": x, "y": y, "text": t, "size": size}
    if wrap:
        d["wrap"] = wrap
    d.update(kw)
    return add(p, d)


def img(p, key, x, y, w, h, alt):
    return add(p, {"type": "image", "x": x, "y": y, "w": w, "h": h, "src": BLOBS[key], "alt": alt})


def shot(p, key, x, y, w, h, caption, alt, cap_wrap=None):
    """A screenshot with its caption standing above it."""
    lines = 2 if len(caption) * 8 > (cap_wrap or w) else 1
    text(p, x, y - 12 - 22 * lines, caption, "body", wrap=cap_wrap or w)
    return img(p, key, x, y, w, h, alt)


def block(p, x, y, w, h, t, color="gray", kind="rounded", size="body", align=None):
    d = {"type": "shape", "kind": kind, "x": x, "y": y, "w": w, "h": h, "color": color, "size": size, "text": t}
    if align:
        d["textAlign"] = align
    return add(p, d)


def act(p, x, y, w, h, t):
    return block(p, x, y, w, h, t, "yellow", "pill")


def decide(p, x, y, w, h, t):
    return block(p, x, y, w, h, t, "gray", "diamond")


def note(p, x, y, w, h, t):
    return block(p, x, y, w, h, "Observation: " + t, "pink", "rounded", align="left")


def notif(p, x, y, w, h, title, body, when=""):
    head = f"Notification{(' · ' + when) if when else ''}\n"
    return block(p, x, y, w, h, f"{head}**{title}**\n{body}", "blue", "rounded", align="left")


def arrow(p, a, b, fs=None, ts=None, label=None, **kw):
    d = {"type": "arrow", "from": a, "to": b}
    if fs:
        d["fromSide"] = fs
    if ts:
        d["toSide"] = ts
    if label:
        d["label"] = label
    d.update(kw)
    return add(p, d)


def section(p, x, y, w, h, t):
    return add(p, {"type": "container", "x": x, "y": y, "w": w, "h": h, "text": t})


def page_link(p, x, y, target):
    return add(p, {"type": "link", "x": x, "y": y, "href": f"{BOARD_URL}#page-{target}", "look": "page"})


def header(p, title, desc, wrap=1500):
    text(p, 0, -300, title, "title")
    text(p, 0, -224, desc, "body", wrap=wrap)


# Screens: Settings 720x600 shown at 360x300 (or 540x450 as the hero),
# wizard 598x464 at 360x280, overlay at 1:1, tray menus at 1.5x.
S, SH = 360, 300
HS, HSH = 540, 450

# ---------------------------------------------------------------- p2 install
p = "p2"
header(p, "1 · Install & first launch",
       "Cat Type Setup.exe is a per-user wizard of three pages: no admin prompt, no Welcome page. If Cat Type is "
       "already running, Setup asks to close it first. On the very first launch Settings opens by itself; "
       "there is no other onboarding. A second launch only says Cat Type is already running.")
section(p, -40, -100, 2420, 980, "Install: Cat Type Setup.exe")
a = act(p, 0, 100, 210, 80, "Run Cat Type Setup.exe")
b = shot(p, "install-1-destination", 306, 0, 360, 280, "Select Destination Location",
         "Setup page asking where to install Cat Type, defaulting to the user's Programs folder.")
c = shot(p, "install-2-tasks", 762, 0, 360, 280, "Select Additional Tasks",
         "Setup page with a desktop shortcut option, unticked, and Start Cat Type when I sign in, ticked.")
d = shot(p, "install-3-ready", 1218, 0, 360, 280, "Ready to Install",
         "Setup summary page with an Install button.")
e = decide(p, 1674, 60, 260, 160, "Is Cat Type running?")
arrow(p, a, b, "right", "left")
arrow(p, b, c, "right", "left", "Next")
arrow(p, c, d, "right", "left", "Next")
arrow(p, d, e, "right", "left", "Install")
text(p, 306, 300, "Per user, no admin prompt. Default folder: %LOCALAPPDATA%\\Programs\\Cat Type. The download is "
     "unsigned, so SmartScreen may warn first.", "small", wrap=360)
text(p, 762, 300, "Desktop shortcut: off by default.\nStart at sign-in: on by default (adds a Run entry).",
     "small", wrap=360)
note(p, 1218, 300, 360, 96, "the wizard's corner picture is Inno Setup's generic box, not Cat Type artwork.")
h = block(p, 2030, 60, 310, 160,
          "Installs, then the Finish page with **Launch Cat Type** ticked by default.\n(Not captured: it needs a "
          "real install.)")
arrow(p, e, h, "right", "left", "No")
f = shot(p, "install-close-cat-type", 1631, 580, 346, 145, "Setup asks to close Cat Type",
         "Dialog: Cat Type must close to update. Close Cat Type now and continue? Yes or No.")
arrow(p, e, f, "bottom", "top", "Yes")
g = shot(p, "install-4-cannot-continue", 1127, 513, 360, 280, "No: Setup cannot continue",
         "Setup page saying Cat Type must close before the update can continue, with only Cancel available.")
arrow(p, f, g, "left", "right", "No")
arrow(p, f, h, "right", "bottom", "Yes: Cat Type quits")

R = 1100
section(p, -40, 960, 1620, 600, "First launch")
j = act(p, 0, R + 30, 250, 100, "Launch: Finish page, Start menu, sign-in or portable Cat Type.exe")
k = decide(p, 346, R, 270, 160, "Already running?")
l = shot(p, "already-running", 289, R + 300, 384, 145, "Yes: a message, then the new copy exits",
         "Message box: Cat Type is already running. Use its cat icon in the system tray to open Settings or quit.")
arrow(p, j, k, "right", "left")
arrow(p, k, l, "bottom", "top", "Yes")
m = decide(p, 760, R, 270, 160, "First run? (no saved settings)")
arrow(p, k, m, "right", "left", "No")
n = shot(p, "first-settings", 1174, R - 60, S, SH, "Yes: Settings opens by itself",
         "Settings window for a new user: default cat, every toggle at its default.")
arrow(p, m, n, "right", "left", "Yes")
o = block(p, 760, R + 290, 270, 130, "No: nothing opens. The tray icon appears and the cat shows up when you type.")
arrow(p, m, o, "bottom", "top", "No")
text(p, 1174, R + 260, "No tour or welcome screen: Settings is the welcome. The cat also pops up once at start.",
     "small", wrap=360)
text(p, 0, R + 160, "The portable Cat Type.exe skips the wizard and starts here.", "small", wrap=250)

# ----------------------------------------------------------------- p3 typing
p = "p3"
header(p, "2 · Typing companion",
       "Whenever you type in any app, the cat pops in beside the mouse pointer and its paws follow your keys. "
       "It stays out of the way: it never takes clicks or focus, fades when you hover it, and hides in password "
       "fields. Captured from the running app; each pose holds for 0.16 s after a key.")
a = act(p, 0, 40, 200, 80, "Type in any app")
b = decide(p, 296, 0, 290, 160, "Cat on, and not a password field?")
arrow(p, a, b, "right", "left")
c = block(p, 296, 300, 290, 150,
          "No: the cat stays hidden.\nPassword field: no cat, no sounds; keys still counted.\nCat turned off: "
          "nothing shows or counts.", align="left")
arrow(p, b, c, "bottom", "top", "No")
d = shot(p, "overlay-idle", 730, 5, 192, 150, "Pops in by the pointer",
         "The ginger cat wearing a beanie, glasses and a bell collar, paws resting.", cap_wrap=200)
arrow(p, b, d, "right", "left", "Yes")
section(p, 1042, -100, 1240, 300, "While you type")
poses = (
    ("overlay-tap-left", "Left-hand key: left paw", "The cat taps with its left paw."),
    ("overlay-tap-right", "Right-hand key or Backspace: right paw", "The cat taps with its right paw."),
    ("overlay-both-paws", "Space: both paws", "The cat presses with both paws."),
    ("overlay-enter-stomp", "Enter: stomp", "The cat stomps both paws for Enter."),
    ("overlay-excited", "5 keys in 0.34 s: excited", "The cat looks excited from fast typing."),
)
first = None
for i, (key, cap, alt) in enumerate(poses):
    eid = shot(p, key, 1066 + i * 240, 5, 192, 150, cap, alt, cap_wrap=216)
    first = first or eid
    last = eid
arrow(p, d, first, "right", "left")
f = block(p, 2426, 20, 270, 120, "Hangs around 1.5 s after the last key (0.5 to 5 s in Settings), then pops out")
arrow(p, last, f, "right", "left")
details = (
    "**Where:** beside the mouse pointer, not the text caret, at your Favorite spot (default above-right). "
    "Flips sides at a screen edge, on any monitor.",
    "**Hover it:** fades to about 20% so you can read underneath. It never takes clicks or focus.",
    "**Animate my cat on:** pops in and out, plus item effects such as dragon fire. Off: it just appears "
    "and disappears.",
    "**Cat sounds (off by default):** soft paw taps, a heavier Enter and a rare meow after 45 s of quiet. "
    "Silent in password fields.",
    "**Opening Settings** hides the cat until you close it.",
)
section(p, 706, 300, 5 * 324 + 24 - 24 + 24, 220, "Good to know")
for i, t in enumerate(details):
    block(p, 730 + i * 324, 324, 300, 172, t, align="left")

# ------------------------------------------------------------------- p4 tray
p = "p4"
header(p, "3 · Tray menu",
       "The cat icon in the Windows notification area is Cat Type's home. Double-click it for Settings, or "
       "right-click for the menu below. Its words change with what's going on: a waiting unlock, a paused cat or "
       "an update.")
ic = shot(p, "app-icon", 0, 60, 96, 96, "Tray icon", "Cat Type's cat-face tray icon.", cap_wrap=200)
text(p, 0, 170, "Tooltip: \"Cat Type\", or \"Cat Type · New item\" when an unlock is waiting.", "small", wrap=200)
mn = shot(p, "tray-menu-update-available", 340, 28, 380, 161, "Right-click: the menu",
          "Tray menu: Settings…, Enabled ticked, Update to Cat Type 1.4.0, Quit Cat Type.")
arrow(p, ic, mn, "right", "left", "right-click")
st = page_link(p, 0, 380, "p5")
arrow(p, ic, st, "bottom", "top", "double-click")
tb = add(p, {
    "type": "table", "x": 820, "y": 20,
    "cols": {"c1": {"at": 1, "w": 230}, "c2": {"at": 2, "w": 470}, "c3": {"at": 3, "w": 190}},
    "rows": {
        "r1": {"at": 1, "c1": "Menu item", "c2": "What it does", "c3": "Flow"},
        "r2": {"at": 2, "c1": "Settings…", "c2": "Opens Settings (on Wardrobe when an unlock is waiting)", "c3": "4 · Settings"},
        "r3": {"at": 3, "c1": "Enabled ✓", "c2": "Turns the cat on or off", "c3": "8 · Pause"},
        "r4": {"at": 4, "c1": "Check for Updates", "c2": "Checks now and says how it went in a notification", "c3": "7 · Updates"},
        "r5": {"at": 5, "c1": "Quit Cat Type", "c2": "Quits at once, with no confirmation", "c3": "8 · Quit"},
    },
})
arrow(p, mn, tb, "right", "left")
section(p, 316, 360, 4 * 420, 330, "How the menu changes")
states = (
    ("tray-menu-new-item", "An unlock is waiting: \"Settings… · New item\"", "Tray menu with Settings… · New item in bold."),
    ("tray-menu-disabled", "Cat paused: Enabled has no tick", "Tray menu with Enabled unticked."),
    ("tray-menu-update-checking", "Checking for Updates… (greyed out)", "Tray menu with Checking for Updates greyed out."),
    ("tray-menu-update-ready", "Update downloaded: Restart to Update", "Tray menu with Restart to Update."),
)
sizes = {"tray-menu-new-item": (363, 161), "tray-menu-disabled": (320, 161),
         "tray-menu-update-checking": (363, 161), "tray-menu-update-ready": (314, 161)}
for i, (key, cap, alt) in enumerate(states):
    w, h_ = sizes[key]
    shot(p, key, 340 + i * 420, 460, w, h_, cap, alt, cap_wrap=380)
link_y = 760
text(p, 340, link_y - 40, "Where each item leads", "large")
for i, target in enumerate(("p5", "p8", "p9")):
    page_link(p, 340 + i * 280, link_y + 10, target)

# --------------------------------------------------------------- p5 settings
p = "p5"
header(p, "4 · Settings",
       "One resizable window (720 × 600) with a toy rail of Settings, Metrics, Wardrobe and About under the cat "
       "stage, which shows your cat in its outfit. Changes save themselves; there is no Save button. The version "
       "and the update link live in the footer.")
a = act(p, 0, 160, 240, 110, "Tray › Settings…, double-click the icon, or first launch")
m = shot(p, "settings-dressed", 336, 0, HS, HSH, "Settings page",
         "Settings page: Companion, Appearance and Timing & sound sections with toggles, dropdowns and sliders.")
arrow(p, a, m, "right", "left")
shot(p, "settings-style-menu", 1020, 0, S, SH, "Cat style: Mix it up or one of six cats",
     "Cat style dropdown open: Mix it up, Mushroom, Donut, Peanut, Leo, Maru, Allie.")
shot(p, "settings-spot-menu", 1404, 0, S, SH, "Favorite spot: above or below, left or right",
     "Favorite spot dropdown open with four positions.")
shot(p, "settings-sounds-on", 1020, 400, S, SH, "Cat sounds on: volume slider; a tap plays as a preview",
     "Play cat sounds switched on with its volume slider.")
shot(p, "settings-infotip-closeup", 1404, 400, 355, 156, "Hover ⓘ for a one-line description",
     "Tooltip beside Cat style: Choose the look that follows your outfit.")
note(p, 1404, 580, 360, 120, "the two dropdowns open a plain Windows menu (square corners, system font), "
     "unlike the rest of the toybox-styled window.")
block(p, 336, 490, 262, 150, "Every change saves itself about 0.2 s later. No Save button, no \"saved\" message.",
      align="left")
block(p, 614, 490, 262, 150, "Close with ✕ or Esc. Opening Settings again brings the same window forward.",
      align="left")
text(p, 336, 690, "Other pages on the rail", "large")
page_link(p, 336, 740, "p7")
page_link(p, 616, 740, "p6")
page_link(p, 336, 950, "p10")
add(p, {
    "type": "table", "x": 1020, "y": 760,
    "cols": {"c1": {"at": 1, "w": 160}, "c2": {"at": 2, "w": 260}, "c3": {"at": 3, "w": 300}, "c4": {"at": 4, "w": 120}},
    "rows": {
        "r1": {"at": 1, "c1": "Section", "c2": "Setting", "c3": "Options", "c4": "Default"},
        "r2": {"at": 2, "c1": "Companion", "c2": "Show my cat while I type", "c3": "On / off", "c4": "On"},
        "r3": {"at": 3, "c1": "Companion", "c2": "Animate my cat", "c3": "On / off", "c4": "On"},
        "r4": {"at": 4, "c1": "Companion", "c2": "Start Cat Type when I sign in", "c3": "On / off (Windows Run entry)", "c4": "Off*"},
        "r5": {"at": 5, "c1": "Appearance", "c2": "Cat style", "c3": "Mix it up or one of six cats", "c4": "Mix it up"},
        "r6": {"at": 6, "c1": "Appearance", "c2": "Favorite spot", "c3": "Above or below · left or right", "c4": "Above · right"},
        "r7": {"at": 7, "c1": "Appearance", "c2": "Cat size", "c3": "60–175%", "c4": "100%"},
        "r8": {"at": 8, "c1": "Timing & sound", "c2": "Hang around", "c3": "0.5–5 s", "c4": "1.5 s"},
        "r9": {"at": 9, "c1": "Timing & sound", "c2": "Play cat sounds", "c3": "On / off, volume 0–100%", "c4": "Off, 50%"},
    },
})
text(p, 1020, 1210, "*The installer ticks \"Start Cat Type when I sign in\" by default.", "small", wrap=840)

# ---------------------------------------------------------------- p6 unlock
p = "p6"
header(p, "5 · Unlock & dress up",
       "Typing earns accessories. When you pass an item's goal, a notification says so and the tray marks a new "
       "item; opening Settings then jumps to the Wardrobe, where each of the six carousels (Hats, Glasses, "
       "Neckwear, Outfits, Back, Ears) turns to the new piece. Hover to try things on, click to wear.")
a = act(p, 0, 120, 180, 80, "Keep typing")
b = decide(p, 276, 80, 290, 160, "Passed an item's goal? (e.g. 250 keystrokes)")
arrow(p, a, b, "right", "left")
c = notif(p, 710, -40, 330, 140, "New accessory unlocked", "Ribbon clip is ready to try on in your Wardrobe.")
arrow(p, b, c, "right", "left", "Yes")
d = shot(p, "tray-menu-new-item", 710, 240, 363, 161, "The tray marks it: \"Settings… · New item\"",
         "Tray menu showing Settings… · New item.")
arrow(p, b, d, "bottom", "left")
e = shot(p, "live-settings-new-item", 1217, -60, HS, HSH,
         "Settings opens on the Wardrobe; each carousel pages to the new item (yellow dot)",
         "Wardrobe page with a yellow dot on the newly unlocked Ribbon clip.", cap_wrap=540)
arrow(p, d, e, "right", "left", "Settings…")
f = shot(p, "wardrobe-tryon", 1901, -60, S, SH, "Hover any tile, locked ones too: the stage cat tries it on",
         "Wardrobe with the Ribbon clip tile hovered and the stage cat wearing it.", cap_wrap=360)
arrow(p, e, f, "right", "left", "hover")
g = shot(p, "wardrobe-default", 1901, 360, S, SH, "Click to wear (Butter fill and ✓); click again to take off",
         "Wardrobe with worn items highlighted and ticked.", cap_wrap=360)
arrow(p, f, g, "bottom", "top", "click")
shot(p, "wardrobe-locked-closeup", 2341, -60, 333, 210, "Locked tile: padlock, and the goal with your progress",
     "Tooltip on the locked Crown tile: 100,000 keystrokes · 48,210 / 100,000.", cap_wrap=333)
block(p, 2341, 200, 333, 130, "**Mix it up** (pill on the cat stage): a random unlocked item for every slot, saved.",
      align="left")
section(p, -24, 500, 1800, 420, "Other paths")
block(p, 0, 540, 300, 130, "Settings already open? The tiles update live, with the yellow dot.", align="left")
block(p, 324, 540, 300, 130, "Unlocks found at start-up from earlier typing are silent: no notification, no "
      "\"New item\".", align="left")
block(p, 648, 540, 300, 130, "Secret rewards and gifts stay hidden until earned; locked tiles never hint at them.",
      align="left")
block(p, 0, 700, 300, 150, "Nothing is worn automatically: you choose when to put a new item on.", align="left")
block(p, 324, 700, 300, 150, "Got an unlock code? Redeeming it on the About page adds a gift the same way, "
      "with the yellow dot.", align="left")
page_link(p, 648, 700, "p10")
shot(p, "wardrobe-first-run", 1012, 560, S, SH, "A brand-new player: everything still locked",
     "Wardrobe for a new user with every tile locked.", cap_wrap=360)
shot(p, "wardrobe-new-unlock", 1396, 560, S, SH, "Settings already open when an item arrives",
     "Wardrobe with a new Party hat tile marked.", cap_wrap=360)

# --------------------------------------------------------------- p7 metrics
p = "p7"
header(p, "6 · Metrics",
       "How much you type, by hour and day: never what you type. The Metrics tab opens on the last 7 days as a "
       "line; you can switch to columns, today by the hour or 30 days, and step back through earlier periods. "
       "Screens use sample data.")
a = act(p, 0, 170, 220, 80, "Open the Metrics tab")
b = shot(p, "metrics-line", 316, 0, HS, HSH, "Today, last 7 days and all time, then a 7-day line (the default)",
         "Metrics page: three keystroke totals and a 7-day line chart.", cap_wrap=540)
arrow(p, a, b, "right", "left")
grp = section(p, 1000, -60, 816, 800, "Change the view (Line or Columns is remembered)")
shot(p, "metrics-columns", 1024, 40, S, SH, "Columns", "The same week as columns.")
shot(p, "metrics-1d", 1432, 40, S, SH, "1d: today by the hour, current hour marked \"so far\"",
     "Today by the hour as a line chart.", cap_wrap=360)
shot(p, "metrics-30d", 1024, 420, S, SH, "30d: the last 30 days", "Thirty days as a line chart.")
shot(p, "metrics-hover", 1432, 420, S, SH, "Hover or arrow keys: a tooltip per day or hour",
     "Tooltip on Thursday: 2,410 keystrokes.", cap_wrap=360)
arrow(p, b, grp, "right", "left")
shot(p, "metrics-empty", 316, 560, S, SH, "A new player: \"Start typing to see your daily rhythm\"",
     "Metrics page for a new user with zeros and an empty chart message.", cap_wrap=360)
block(p, 1000, 780, 816, 90, "‹ › step through earlier periods (› is off on the current one). Counts update live "
      "while the page is open.", align="left")

# --------------------------------------------------------------- p8 updates
p = "p8"
header(p, "7 · Updates",
       "Cat Type goes online only when you ask: there are no automatic checks. The Settings footer link and the "
       "tray item walk through the same states; a check started from the tray also says how it went in a "
       "notification. Restart to update installs silently and reopens the new version.", wrap=1700)
FW, FH = 456, 41  # footer close-ups (Settings bottom-right corner)
a1 = act(p, 0, 0, 250, 80, "Settings footer: Check for updates")
a2 = act(p, 0, 130, 250, 80, "Tray: Check for Updates")
c1 = shot(p, "update-checking-footer", 394, 20, FW, FH, "Checking…", "Footer: Checking for updates…")
t1 = img(p, "tray-menu-update-checking", 394, 110, 242, 107, "Tray menu: Checking for Updates, greyed out.")
arrow(p, a1, c1, "right", "left")
arrow(p, a2, t1, "right", "left")
dd = decide(p, 994, -35, 250, 150, "Newer version?")
arrow(p, c1, dd, "right", "left")
c3 = shot(p, "update-available-footer", 1388, 20, FW, FH, "Update available", "Footer: Update to 1.4.0 · v1.3.1 · Open release page.")
img(p, "tray-menu-update-available", 1388, 110, 253, 107, "Tray menu: Update to Cat Type 1.4.0.")
notif(p, 1388, 250, FW, 120, "Cat Type update available",
      "Cat Type 1.4.0 is available. Choose Update to Cat Type 1.4.0 in the menu to get it.", "tray check only")
arrow(p, dd, c3, "right", "left", "Yes")
c4 = shot(p, "update-downloading-footer", 1988, 20, FW, FH, "Downloading", "Footer: Downloading update… 42%.")
img(p, "tray-menu-update-downloading", 1988, 110, 240, 107, "Tray menu: Downloading Update, greyed out.")
text(p, 1988, 250, "Then \"Verifying…\" and \"Preparing…\": the download is checked against its checksum. "
     "Cat Type stays usable throughout.", "small", wrap=FW)
arrow(p, c3, c4, "right", "left", "Update to 1.4.0")
c5 = shot(p, "update-ready-footer", 2588, 20, FW, FH, "Ready to restart", "Footer: Restart to update.")
img(p, "tray-menu-update-ready", 2588, 110, 209, 107, "Tray menu: Restart to Update.")
notif(p, 2588, 250, FW, 110, "Cat Type update ready", "Cat Type 1.4.0 is ready — restart to update.")
arrow(p, c4, c5, "right", "left")
c6 = block(p, 3188, -20, 300, 130, "Cat Type quits, the installer runs silently and the new version reopens.")
arrow(p, c5, c6, "right", "left", "Restart")
u = shot(p, "update-uptodate-footer", 891, 460, FW, FH, "No: says so for 5 s, then back to Check for updates",
         "Footer: Cat Type is up to date.", cap_wrap=FW)
arrow(p, dd, u, "bottom", "top", "No")
notif(p, 891, 530, FW, 110, "Cat Type is up to date", "Cat Type 1.3.1 is the newest version.", "tray check only")
shot(p, "update-available", 1388, 460, S, SH, "Where the footer sits in Settings",
     "Settings window with Update to 1.4.0 in the footer.")
section(p, -24, 820, 1960, 330, "When something goes wrong")
fl = shot(p, "update-failed-footer", 0, 900, FW, FH, "A check or download fails", "Footer: Update failed: the download was interrupted.")
arrow(p, t1, fl, "bottom", "top", "error")
notif(p, 0, 970, FW, 110, "Couldn't check for updates", "<Reason>. Try again in a little while.", "tray check only")
block(p, 500, 870, 420, 120, "A failed download shows \"Update failed. Try again\": clicking it retries.",
      align="left")
block(p, 944, 870, 470, 140, "Update didn't install: on the next launch the footer says so, with Open release "
      "page.", align="left")
notif(p, 1438, 870, 470, 140, "Cat Type couldn't update",
      "Cat Type 1.4.0 couldn't be installed. Download it from the Cat Type releases page.")
block(p, 500, 1010, 420, 110, "Quitting before Restart discards the download; the next check offers it again.",
      align="left")

# ----------------------------------------------------------------- p9 pause
p = "p9"
header(p, "8 · Pause, quit & uninstall",
       "Pause the cat from the tray or Settings; quit from the tray. Uninstalling uses the standard Windows "
       "uninstaller and keeps your settings, stats and unlocks on disk.")
a = act(p, 0, 120, 260, 100, "Tray › Enabled, or Settings › Show my cat while I type")
b = shot(p, "settings-disabled", 356, 0, S, SH, "Show my cat while I type: off",
         "Settings with Show my cat while I type switched off.")
arrow(p, a, b, "right", "left")
c = shot(p, "tray-menu-disabled", 812, 40, 320, 161, "The tray's Enabled loses its tick", "Tray menu with Enabled unticked.")
arrow(p, b, c, "right", "left")
block(p, 812, 240, 320, 130, "While paused: no cat, no sounds, and keys are not counted, so no unlock progress.",
      align="left")
note(p, 1180, 40, 320, 130, "the tray icon looks the same while the cat is paused, so it's easy to forget "
     "it's off.")
q = act(p, 0, 520, 260, 80, "Tray › Quit Cat Type")
block(p, 356, 500, 520, 120, "Quits at once, with no confirmation: saves stats and unlocks, removes the tray "
      "icon and discards a downloaded update.", align="left")
arrow(p, q, f"e{len(elements)}", "right", "left")
s = act(p, 0, 720, 260, 100, "Settings › Start Cat Type when I sign in")
block(p, 356, 720, 520, 100, "Adds or removes Cat Type's Windows sign-in (Run) entry. The installer ticks it by "
      "default.", align="left")
arrow(p, s, f"e{len(elements)}", "right", "left")
un = act(p, 0, 920, 260, 110, "Windows Settings › Installed apps › Cat Type › Uninstall")
ub = block(p, 356, 920, 520, 140, "The standard uninstaller (not captured) removes the app, its shortcuts and "
           "the sign-in entry. Settings, stats and unlocks stay in %LOCALAPPDATA%\\Cat Type.", align="left")
arrow(p, un, ub, "right", "left")
note(p, 924, 920, 360, 140, "reinstalling brings the cat back exactly as it was, but nothing offers a way to "
     "clear that progress.")

# ----------------------------------------------------------------- p10 about
p = "p10"
header(p, "9 · About & unlock codes",
       "The fourth page on the Settings rail. Four link rows open pages of the Cat Type website in the browser, and "
       "a box takes unlock codes: words that add gifts to the Wardrobe. Capitals, spaces and dashes don't matter, "
       "and Enter works like Redeem. The sample word and the Striped tee below stand in for a real code and gift, "
       "which this board never shows.", wrap=1700)
a = act(p, 0, 170, 220, 90, "Settings › About on the rail")
m = shot(p, "about-main", 316, 0, HS, HSH, "About: link rows, then the unlock code box",
         "About page: Website, Help, Privacy and What's new rows, then Got a code? with a text box and Redeem.")
arrow(p, a, m, "right", "left")
block(p, 316, 490, 540, 120, "**Website, Help, Privacy, What's new**: each row opens that page in the browser. "
      "Settings stays open behind it.", align="left")
c = shot(p, "about-typed", 1000, 75, S, SH, "Type a code", "The code box holding SAMPLE CODE.")
arrow(p, m, c, "right", "left", "types")
dd = decide(p, 1456, 145, 250, 160, "What does the code give?")
arrow(p, c, dd, "right", "left", "Redeem or Enter")
u = shot(p, "about-unlocked", 1850, 75, S, SH, "New items: it names them and clears the box",
         "About page saying: Unlocked: Striped tee. It's waiting in the Wardrobe.", cap_wrap=360)
arrow(p, dd, u, "right", "left", "new items")
w = shot(p, "wardrobe-redeemed", 2306, 75, S, SH, "Wardrobe: unlocked at once, with the yellow dot",
         "Wardrobe with the Striped tee unlocked in Outfits and marked with a yellow dot.", cap_wrap=360)
arrow(p, u, w, "right", "left", "Wardrobe")
text(p, 1850, 400, "Wording: \"Unlocked: Striped tee. It's waiting in the Wardrobe.\" Up to four items are named; "
     "with more it says how many.", "small", wrap=816)
other = section(p, 976, 520, 4 * 416 + 24, 520, "Other answers (the typed text stays, except after an unlock)")
answers = (
    ("about-many", "More than four items: \"Unlocked 6 items.\"",
     "About page saying: Unlocked 6 items. They're waiting in the Wardrobe."),
    ("about-wrong", "Not a code: \"That code didn't work. Check the spelling and try again.\"",
     "About page with a misspelt code still in the box and: That code didn't work."),
    ("about-owned", "Used before: \"You already have everything from this code.\"",
     "About page saying: You already have everything from this code."),
    ("about-empty", "Nothing typed: \"Type a code first.\"", "About page with an empty box saying: Type a code first."),
)
for i, (key, cap, alt) in enumerate(answers):
    shot(p, key, 1000 + i * 416, 640, S, SH, cap, alt, cap_wrap=380)
arrow(p, dd, other, "bottom", "top")
note(p, 0, 700, 856, 110, "nothing in the Wardrobe hints that codes exist, because gifts stay hidden until "
     "redeemed. The About page is the only place that mentions them.")

# --------------------------------------------------------------- p1 overview
p = "p1"
text(p, 0, -330, "Cat Type — Windows user flows", "title")
text(p, 0, -254,
     "Every way a person moves through Cat Type 1.3.1 on Windows, in nine flows with "
     f"{len({d['src'] for _, d in elements if d['type'] == 'image'})} screenshots of the real app. Start with the journey: install, type, earn and dress up, check your stats, update, and pause or "
     "leave. The tray menu and the Settings window are the two hubs that every flow passes through. Each card "
     "opens its page.", "body", wrap=1500)
journey = ("p2", "p3", "p6", "p7", "p8", "p9")
blurbs = {
    "p2": "Setup wizard, close-Cat-Type prompt, first run opens Settings",
    "p3": "The cat by your pointer: poses, fade, password fields",
    "p6": "Goal met → notification → Wardrobe → try on → wear",
    "p7": "Keystrokes by hour and day; line or columns",
    "p8": "Check → available → download → restart, and failures",
    "p9": "Turn the cat off, quit, sign-in start, uninstall",
    "p4": "Double-click for Settings; the menu reflects state",
    "p5": "Every control, its options and defaults",
    "p10": "Website links, and unlock codes for gifts",
}
text(p, 0, -60, "The journey", "large")
prev = None
for i, pid in enumerate(journey):
    x = i * 336
    card = page_link(p, x, 0, pid)
    text(p, x, 196, blurbs[pid], "small", wrap=240)
    if prev:
        arrow(p, prev, card, "right", "left")
    prev = card
text(p, 0, 330, "The hubs, reached from every flow", "large")
for i, pid in enumerate(("p4", "p5", "p10")):
    x = i * 336
    page_link(p, x, 390, pid)
    text(p, x, 586, blurbs[pid], "small", wrap=240)
text(p, 1100, 330, "Key", "large")
act(p, 1100, 390, 220, 64, "Something you do")
decide(p, 1340, 376, 200, 92, "A decision")
block(p, 1100, 480, 220, 70, "A step with no screenshot")
notif(p, 1340, 480, 260, 90, "Title", "Exact text from the code")
note(p, 1100, 580, 500, 70, "worth a look")
text(p, 1630, 400, "Screens are real captures of Cat Type 1.3.1. Notifications are written out as their exact "
     "text, because a screen capture can't isolate them.", "small", wrap=380)
section(p, -24, 760, 2000, 250, "Observations from mapping (all on the flow pages)")
obs = (
    "Settings dropdowns use a plain Windows menu, unlike the toybox styling around them (4 · Settings).",
    "The installer shows Inno Setup's generic box picture, not Cat Type art (1 · Install).",
    "A paused cat looks the same in the tray, so it's easy to forget it's off (8 · Pause).",
    "Uninstall keeps settings, stats and unlocks, with no way to clear them (8 · Uninstall).",
    "The portable exe updates by installing into the Programs folder, not in place (from the code; not "
    "captured).",
)
for i, t in enumerate(obs):
    block(p, i * 330, 790, 310, 190, t, "pink", "rounded", align="left")
text(p, 0, 1170, "Changed since the first version of this board (1.1.1): the About page and unlock codes "
     "(9 · About), and an Outfits row in the Wardrobe.", "small", wrap=1500)
text(p, 0, 1060, "Not on Windows, left for the Apple board: the Input Monitoring setup guide, the Secure Keyboard "
     "Entry notice and its tray item, and the picture of your cat in unlock notifications.", "small", wrap=1500)
text(p, 0, 1110, "How this was made: Cat Type 1.3.1 (main at ee9b479) run from source on Windows 11 with a "
     "sandbox profile and sample stats; screens captured by the scripts in scripts/flowmap/, so the board "
     "can be refreshed after UI changes.", "small", wrap=1500)

# ------------------------------------------------------------------ batches
ops = [{"op": "set", "path": "board/pages", "data": {"pages": {
    pid: {"name": name, "at": i + 1, "parent": None} for i, (pid, name) in enumerate(PAGES.items())
}}}]
# Sections first so they sit behind what they hold.
order = [eid for eid, d in elements if d["type"] == "container"] + \
        [eid for eid, d in elements if d["type"] != "container"]
ops.append({"op": "set", "path": "board/meta", "data": {"v": 1, "title": "Cat Type — Windows user flows", "order": order}})
ops += [{"op": "set", "path": f"elements/{eid}", "data": d} for eid, d in elements]
OUT.mkdir(parents=True, exist_ok=True)
batch, size, n = [], 0, 0
for op in ops:
    s = len(json.dumps(op, ensure_ascii=False))
    if batch and (len(batch) >= 45 or size + s > 50_000):
        (OUT / f"batch-{n:02d}.json").write_text(json.dumps(batch, ensure_ascii=False), encoding="utf-8")
        n, batch, size = n + 1, [], 0
    batch.append(op)
    size += s
(OUT / f"batch-{n:02d}.json").write_text(json.dumps(batch, ensure_ascii=False), encoding="utf-8")
print(len(elements), "elements;", n + 1, "batches")


