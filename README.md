# Cat Type

Cat Type is a desktop companion for Windows, macOS, and Linux that makes a tiny
animated cat appear while you type. Its paws follow the side of the keyboard
you use, spacebar taps both paws, fast typing makes it excited, and it fades
away after you stop.

Meet the cat and download it at [fungusta.github.io/cat-type](https://fungusta.github.io/cat-type/).

Cat Type was inspired by [Bongo Cat on Steam](https://store.steampowered.com/app/3419430/Bongo_Cat/).
I loved the idea of a tiny companion that reacts as you type and wanted to
create my own take on it.

On Windows, Cat Type puts the companion beside the place where text is being
inserted. On macOS and Linux, it uses pointer placement instead. Its four-frame
cat illustrations are original artwork created for this project; it does not
extract or redistribute Bongo Cat's game assets.

## Install on Windows

Download and run **Cat Type Setup.exe**. The installer adds Cat Type to the
Start Menu and can optionally add a desktop shortcut and launch it when you
sign in.

You can also use the portable **Cat Type.exe** without installing it.

When Cat Type is running, its icon lives in the Windows system tray. Double
click the tray icon to open Settings, or right click it to enable/disable the
cat, open Settings, or quit.

## Install on macOS

Download **Cat-Type-macOS-arm64.dmg** for Apple Silicon (M1 and newer), or
**Cat-Type-macOS-x64.dmg** for an Intel Mac. Open the signed and notarized disk
image, then drag Cat Type to Applications. On first launch, a short setup window
walks you through turning on Input Monitoring: it opens **System Settings >
Privacy & Security > Input Monitoring**, shows which switch to turn on, and
notices by itself when access arrives. Until then it reopens on each launch, and
the menu bar offers **Set Up Input Monitoring…**. If the cat still doesn't
appear, including when another app holds Secure Keyboard Entry, see the
[help page](https://fungusta.github.io/cat-type/help.html).

## Install on Linux

Download **Cat-Type-Linux-x64.tar.gz** for most PCs or
**Cat-Type-Linux-arm64.tar.gz** for ARM64 devices, extract it, and run
`Cat Type`. The overlay and global keyboard listener require X11 or XWayland.
A system tray implementation such as AppIndicator is also recommended.

On Windows, Cat Type uses native accessibility APIs to place the cat beside the
text caret when that geometry is available, falling back to the current mouse
pointer when needed. On macOS, it prefers the latest primary-click position for
eight seconds and otherwise uses the current pointer. Linux uses the current
pointer directly.

## Settings

Every settings change is saved automatically for the current user and takes
effect as you edit. Size changes save after a short pause while dragging.
Close the settings window whenever you're done:

- Enable or pause the typing companion.
- Choose Mushroom (gray tabby), Donut (ginger tabby), Peanut (blue-cream),
  Leo (brown tabby), Maru (white), or Allie (tuxedo), or cycle through all
  of them.
- Change the cat size from 60% to 175%.
- Choose which corner of the caret or pointer the cat prefers.
- Adjust how long the cat remains and how quickly it fades.
- Start Cat Type automatically when you sign in.
- Turn on **Play cat sounds** for soft paw taps while the cat types and the odd
  meow now and then, and set their volume. Sounds are off by default and play
  only where the cat itself appears, so they stay silent in password fields
  on Windows and macOS. Linux cannot detect password fields, so there the
  sounds follow the cat everywhere. Linux plays them with `pw-play`, `paplay`
  or `aplay`, whichever is installed.
- View all-time activity and navigate through current or previous 1-day, 7-day,
  or 30-day trends as an exact line or columns; Cat Type remembers the selected
  chart view.
- Open **Wardrobe** to combine hats, glasses, neckwear, back accessories, and ear
  accessories. Equip one item per category. One outfit applies
  to every cat, including **Mix it up**. Select **None** to remove an item.
  Outfit changes are applied and saved automatically.

## Accessory achievements

Type while Cat Type is enabled to earn permanent accessories. Open **Achievements**
to see reward requirements and progress. Each item in **Wardrobe** links to its
achievement. New rewards unlock automatically;
you choose when to equip them. Existing typing history counts toward every reward.

| Accessory | Achievement | Requirement |
| --- | --- | --- |
| Ribbon clip | A Little Flair | 250 total keystrokes |
| Round glasses | First Steps | 1,000 total keystrokes |
| Bell collar | Bells and Whiskers | 2,500 total keystrokes |
| Bow tie | Helping Paw | 5,000 total keystrokes |
| Beanie | Getting Comfortable | 10,000 total keystrokes |
| Leaf sprout | Growing Together | 15,000 total keystrokes |
| Star glasses | Star Typist | 25,000 total keystrokes |
| Party hat | Cause for Celebration | 50,000 total keystrokes |
| Travel satchel | Packed for Adventure | 75,000 total keystrokes |
| Crown | Keyboard Royalty | 100,000 total keystrokes |
| Pixel glasses | Pixel Purrfect | 150,000 total keystrokes |
| Wizard hat | Spellbound | 250,000 total keystrokes |
| Dragon wings | Here Be Dragons | 500,000 total keystrokes |
| Golden wings | Million Meows | 1,000,000 total keystrokes |
| Royal cape | Legendary Companion | 2,000,000 total keystrokes |
| Daisy clip | Budding Friendship | Type on 3 different days |
| Sunglasses | Regular Companion | Type on 7 different days; they need not be consecutive |
| Aviator goggles | Taking Flight | Type on 14 different days |
| Red bandana | Daily Purr | Type on 30 different days |
| Sailor hat | Steady Sailing | Type on 60 different days |
| Adventure cape | Faithful Feline | Type on 100 different days |
| Laurel wreath | A Year of Purrs | Type on 365 different days |

Christmas rewards count the different days you type in December, in any year,
so progress carries over from one holiday season to the next.

| Accessory | Achievement | Requirement |
| --- | --- | --- |
| Santa hat | Ho Ho Ho | Type on any day in December |
| Holly sprig | Deck the Halls | Type on 3 different days in December |
| Candy cane scarf | Candy Cane Lane | Type on 7 different days in December |
| Reindeer antlers | Twelve Days of Typing | Type on 12 different days in December |
| Gift sack | Special Delivery | Type on 20 different days in December |

All active-day achievements count different days, with no consecutive streak
required. Progress spans your entire saved activity history.

Some achievements are secret. Their names, requirements, items, and contribution
to the displayed total appear only after you earn them. Every achievement unlocks
an equippable item, and discoveries appear in both tabs immediately.

Designated beta builds grant **Beta Buddy** and an exclusive purple bandana with
a gold β emblem. This unlock stays with you when you upgrade to a stable build.
This stable release preserves earned Beta Buddy rewards without granting new ones.

Rewards are saved locally in `achievements.json` beside `settings.json` and
`usage.json`. They remain unlocked even if activity totals later decrease.
The feature uses existing aggregate counts and does not collect typed text.

Press **Ctrl+Alt+Q** at any time to quit.

## Automatic updates

Packaged Windows, macOS, and Linux builds check the GitHub releases page
(`github.com/fungusta/cat-type/releases/latest`) for a newer stable release at
startup and again while running. After a successful check, Cat Type
waits at least 24 hours before checking automatically again. You can check at
any time with the **Check for updates** link at the bottom of Settings.
Checks never open a window.

When a newer release exists, that link becomes **Update to X** and the tray
menu gains **Update to Cat Type X**. Choosing it downloads, verifies and
prepares the update in the background while Cat Type keeps running; the link
shows progress. When it is ready, a notification says so and the link becomes
**Restart to update**. Choosing it quits Cat Type, installs
the update and reopens the new version. Quitting instead throws the prepared
update away; it is offered again on the next check. A failed download says
so on that link, and choosing it tries again.

Downloads come from the public Cat Type GitHub release and are accepted only
when their SHA-256 digest matches the exact asset entry in the release's
`SHA256SUMS.txt`. This detects corruption and asset mix-ups, but the checksum
and download have the same GitHub release as their trust source. macOS DMGs are
also signed with Developer ID, notarized by Apple, and stapled before release.
Windows and Linux releases are not currently code-signed.

On Windows, a confirmed update starts the verified installer silently, shuts
down Cat Type through its normal cleanup path, and relaunches the new version.
When updating an older version that does not support graceful shutdown, the
installer may force-close it; the in-app confirmation is the user's consent
for that fallback.

On Linux, self-installation is limited to the frozen portable executable from
the published tarball when its containing folder is writable. Cat Type stages
the replacement beside the current executable, atomically keeps the old copy
as a `.previous` backup, and rolls back and relaunches that backup if the new
copy fails its startup health check. Installations in protected locations are
left unchanged and show instructions to update manually. The replacement
helper requires Linux `/proc` plus the standard `sh`, `mv`, `sed`, and `awk`
command-line tools included by mainstream desktop distributions.

On macOS, Cat Type mounts the verified disk image read-only, copies the new
app beside the installed one, and accepts it only when it is signed by the Cat
Type Developer ID team (`9B98U2J5Q2`) with bundle ID `com.fungusta.cat-type`,
passes Gatekeeper, and is newer than the running version. Cat Type then quits,
and a small helper copied out of the app swaps the two bundles in one atomic
step (falling back to move-aside-and-restore when the volume cannot swap),
removes the old copy, and reopens Cat Type. This follows the approach of
Sparkle, the standard macOS update framework. Self-installation needs a folder
you can write to, such as `/Applications` for an administrator account; running
from the disk image, from a location macOS has translocated, or from a
protected folder shows instructions to update manually instead. Helper
diagnostics go to `~/Library/Logs/Cat Type/update-helper.log`.

To have a Mac install every new release without being asked, even while Cat
Type isn't running, register the hourly background download:

```bash
scripts/install_macos_auto_download.sh
```

It downloads the DMG for the Mac's chip, applies the same checksum, signature,
and Gatekeeper checks, replaces `/Applications/Cat Type.app`, and reopens Cat
Type if it was running. The log is `~/Library/Logs/Cat Type Auto Download.log`.
Remove it with `scripts/install_macos_auto_download.sh --uninstall`.

Source checkouts never self-install. Checking or downloading contacts
GitHub's API and release download hosts; Cat Type does not include keyboard
input or local usage metrics in those requests.

## Run from source

On Windows, from PowerShell:

```powershell
.\start.ps1
```

The first run creates a local Python virtual environment and installs the
runtime dependencies. After starting, type in Notepad, Word, a browser text
box, or VS Code. The Settings window opens automatically on the first run.

On macOS or Linux:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python cat_type.py
```

For diagnostics, run it in a visible terminal:

```powershell
.\.venv\Scripts\python.exe .\cat_type.py --debug
```

To preview any shipped SVG cat using the same animation state and keyboard-side
classification as the app, run:

```powershell
.\.venv\Scripts\python.exe .\scripts\preview_svg_cat.py
```

The preview defaults to White and reacts only while it has keyboard focus. It
does not start a global keyboard hook or change saved settings. Choose any of
the six cats, use its pose buttons and 60%, 100%, and 175% size choices, or
export all 24 editable posed SVGs and a six-row preview sheet without opening a
window:

```powershell
.\.venv\Scripts\python.exe .\scripts\preview_svg_cat.py --export-dir .\.debug\svg-cat-preview
```

The packaged Windows build can open the same preview against its bundled
artwork and renderer:

```powershell
& '.\Cat Type.exe' --preview-cats
```

Each master in `assets\vector-cats` is posed programmatically for idle, left
paw, right paw, and excited states. `cat_artwork.py` renders those SVG poses at
the requested size and caches the rendered frames; the app, settings preview,
and preview tool all load images through that shared boundary. To revise the
artwork, edit the relevant master SVG's named groups and IDs in a vector editor,
restart Cat Type to clear the in-memory render cache, and rerun the export
command above to regenerate the posed inspection files.

## Build

Designate beta builds with `IS_BETA_BUILD` in `app_version.py`; set it to `False`
for stable releases. Beta Buddy eligibility uses this explicit build flag, not
the numeric version or existing installation files.

Create the Windows portable app and installer:

```powershell
.\build.ps1
```

The outputs are `dist\Cat Type.exe` and, when Inno Setup 6 is installed,
`dist\Cat Type Setup.exe`. They bundle Python, the runtime dependencies, the
application icon and six editable SVG cat sources.
Windows may warn about local builds because they are not code-signed.

On Linux:

```bash
python scripts/build_icon.py
python -m pip install -r requirements.txt -r requirements-build.txt
python -m PyInstaller --noconfirm --clean CatType.spec
```

The Linux output is `dist/Cat Type`. Push a tag such as `v1.0.65` to build the
Windows, macOS, and Linux architectures and publish those assets on a GitHub
Release.

See [`docs/macos-release.md`](docs/macos-release.md) for the Developer ID
signing, notarization, and DMG release workflow.

## Privacy behavior

- The keyboard listener classifies each key as left, right, both, or an
  alternating fallback, then immediately discards the key itself.
- While enabled, Cat Type persists only aggregate keystroke counts by local
  day and hour in `usage.json`. It never stores key names, typed text, app
  names, or window titles, and it does not send usage metrics over the network.
- On Windows, accessible password fields are detected before showing the cat.
- macOS pointer placement cannot identify password fields, apps, controls, or
  window titles.
- The overlay is click-through and cannot take focus from the text field.

## How caret tracking works

On Windows, Cat Type combines two mechanisms:

1. UI Automation `TextPattern2.GetCaretRange` for modern accessible text
   controls.
2. `GetGUIThreadInfo` and `rcCaret` as a fallback for traditional Win32
   controls.

On macOS, Cat Type remembers only the coordinate and time of the latest primary
click. If typing starts within eight seconds, the cat anchors beside that click;
otherwise it anchors beside the pointer's current position. The anchor remains
fixed until that visible typing burst ends. Cat Type never asks which app or
control was clicked.

Some canvas-based editors, terminals, games, elevated applications, or other
controls do not publish a usable caret. On Windows, Cat Type falls back to the
current mouse pointer. Windows password fields detected through UI Automation
stay hidden and never use the pointer fallback.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

See [`assets/SPRITES.md`](assets/SPRITES.md) to edit the SVG artwork while
preserving the IDs used to derive each pose.

## Privacy

Cat Type never records what you type, and the only network requests it makes
are update checks. See the
[privacy policy](https://fungusta.github.io/cat-type/privacy.html).

## License

Cat Type, including its original cat and accessory artwork, is released under
the [MIT License](LICENSE). Bundled third-party libraries keep their own
licenses. The paw and meow sounds in `assets/sounds` are original, synthesized
by `scripts/build_sounds.py`, and dedicated to the public domain under CC0 1.0.
