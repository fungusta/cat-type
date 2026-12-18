# Native SwiftUI windows on macOS — design

Date: 2026-12-18
Status: draft for approval

## Intent

On a Mac, Cat Type's windows should feel like a refined native Mac app rather
than a Python app. Today every window is Tkinter with hand-drawn controls
(Pillow-rendered pills, toggles, sliders, tooltips). They work, but they read as
non-native: custom focus rings, custom scrolling, no dark mode, no VoiceOver
semantics, and font and spacing that are close to, but not quite, the Mac's.

The owner chose:

- **Look: native Mac (option A).** The windows look and behave like System
  Settings: a sidebar, grouped form sections, real switches, sliders and pop-up
  menus, and Swift Charts. Butter Sun stays as the accent colour, and the cat
  stage stays as the app's personality.
- **Build: a SwiftUI library loaded into the running app (option 1).** It is
  not a separate helper app.

## Goals

- Rebuild the **Settings window** (Settings, Metrics, Wardrobe pages and the cat
  stage) and the **Input Monitoring setup guide** in SwiftUI on macOS.
- Native behaviour comes with that: system font, dark mode, VoiceOver, keyboard
  navigation, focus rings, Reduce Motion, and standard window chrome.
- Keep every feature the Tk windows have today (see "Feature parity" below).
- Python stays the source of truth for settings, metrics, achievements, update
  state, copy and cat artwork. SwiftUI is only the view.

## Non-goals

- Windows and Linux. They keep the Tkinter windows, unchanged.
- The cat overlay. It is already native AppKit on macOS.
- The menu bar menu. It is already a real `NSMenu` through pystray.
- macOS notifications (already native) and the duplicate-instance message box.
- Rewriting app logic in Swift.

## Anti-goals (a failure even if it technically works)

- The Settings window opens slower than today, or the hover try-on lags.
- Any current feature goes missing on Mac.
- A Swift problem can stop Cat Type from launching or typing from working. A
  missing or broken UI library must fall back to the Tk windows.
- The numbers on the Metrics page differ from what the Tk version shows for the
  same data.
- Mac users on macOS 12 or 13 get an update that will not launch.

## Constraints

- The app is Python 3 + Tkinter, packaged with PyInstaller (`CatType.spec`), and
  signed with hardened runtime by `scripts/build_macos_direct.sh`. It is an
  `LSUIElement` app that switches activation policy when Settings opens
  (`_return_to_macos_background_policy` in `cat_type.py`).
- `LSMinimumSystemVersion` is 12.0. `NavigationSplitView`, `Form`'s `.grouped`
  style and Swift Charts need macOS 13. Chart hover selection
  (`chartXSelection`) and `onKeyPress` need macOS 14.
- PyObjC (AppKit, Foundation) is already a dependency on macOS. Tk and AppKit
  already share the main thread: the overlay is an `NSWindow` driven from Python.
- The Mac build already compiles a native binary (the C update helper,
  `scripts/build_macos_update_helper.py`), so a compile step in the spec is an
  existing pattern.
- The Xcode command-line toolchain (Swift 6) is on the build machine and on
  GitHub's macOS runners.
- `CONTEXT.md` records the "toybox" settings design language. The Mac windows
  now deliberately diverge from it, so `CONTEXT.md` gains a short macOS note.

## Approaches considered

1. **SwiftUI library loaded in-process (chosen).** Swift is compiled to a
   `.dylib` with a small C interface (`@_cdecl`). Python loads it with `ctypes`,
   sends state as JSON, and receives user actions through a C callback. The
   windows live in the same process as the overlay and menu bar.
   - Good: one app, one menu bar icon, the existing focus and activation-policy
     handling keeps working, Settings opens instantly, and there is no second
     program to start, stop, update or notarize.
   - Cost: a Swift crash takes the app down, and Tk and SwiftUI share the main
     thread.
2. **A separate SwiftUI helper app** in `Cat Type.app/Contents/Helpers`, talking
   over stdin/stdout. It isolates Swift and previews in Xcode, but brings
   cross-process focus juggling, slower opening (or a resident helper), shared
   lifecycle on quit and update, and a second app to sign and notarize.
3. **Native AppKit windows built from Python with PyObjC.** No compile step, but
   it is not SwiftUI and doesn't make the result any more refined. Dropped.

The owner picked 1.

## Design

### Shape

```
cat_type.py (CatTypeApp)
   │  picks a window implementation per platform
   ├── Windows/Linux, or Mac fallback → settings_window.SettingsWindow (Tk, unchanged)
   └── macOS 14+ with library      → macos_ui.MacSettingsWindow
                                         │ ctypes, JSON in / JSON events out
                                         ▼
                                   libCatTypeUI.dylib (SwiftUI)
```

- **`macos_ui/` Swift package** (new, at repo root; the builder picks the exact
  folder name). It holds the views, view models and a thin C-ABI bridge.
- **`macos_ui.py` Python module** (new). It holds `MacSettingsWindow` and
  `MacPermissionGuideWindow`, which expose the same methods the app calls on the
  Tk classes today:
  - Settings: `show`, `show_page`, `set_enabled`, `update_keystroke_count`,
    `update_usage_metrics`, `update_unlocks`, `set_new_unlocks`,
    `set_update_state`, `set_update_status`, `set_input_monitoring_status`,
    `close`, and an "exists" check (the app currently uses
    `window.winfo_exists()`; add an `exists()` method to both implementations).
  - Guide: `set_status`, `exists`, `show`, `close`.
  - `cat_type.py` changes only where it constructs these windows.
- **Choosing the implementation:** use SwiftUI when `sys.platform == "darwin"`,
  macOS is 14 or later, and the library loads and reports a matching bridge
  version. Otherwise use Tk and log one line saying why. An environment
  variable (for example `CAT_TYPE_TK_WINDOWS=1`) forces Tk, for debugging and
  comparison.
- **macOS 12 and 13** keep `LSMinimumSystemVersion` 12.0 and get the Tk
  windows. The library is built for macOS 14 and never loaded on 12 or 13, so the
  updater never hands those users a build that won't launch. *(Builder-check
  call: floor 14, not 13, so chart hover and keyboard handling stay pure
  SwiftUI instead of needing AppKit workarounds. macOS 14 is over three years
  old.)*
- **Lazy load:** the library is loaded the first time a SwiftUI window opens,
  not at app start, so typing and the overlay never depend on it.
- **Crash fallback across launches:** before loading the library or opening a
  SwiftUI window, Python writes a marker file in the app's data folder and
  removes it when the window closes cleanly or the app quits cleanly. If a
  launch finds a marker left behind, it uses the Tk windows for that run, logs
  why, and clears the marker; the next launch tries SwiftUI again. This keeps a
  crash in the setup guide, which opens on every launch until access is
  granted, from turning into a crash loop at sign-in. *(Builder-check call.)*

### Bridge contract

- C functions, roughly: `catui_version() -> int`,
  `catui_set_event_handler(fn)`, `catui_open(kind, json) -> handle`,
  `catui_update(handle, json)`, `catui_close(handle)`.
  `kind` is `settings` or `guide`.
- **Python → Swift:** a versioned JSON snapshot of everything the window shows:
  settings values, option lists with labels, all user-facing copy, metrics
  buckets, unlocked and newly unlocked items, wardrobe catalogue with tooltip
  text, update state, input-monitoring state, version string, and image file
  paths. Updates may be partial (only the keys that changed).
- **Swift → Python:** JSON events, for example `settings-changed` (the full
  settings object), `page-changed`, `check-updates`, `open-release-page`,
  `request-input-monitoring`, `try-on` / `try-on-ended`, `mix-it-up`,
  `metrics-view-changed`, `closed`, and for the guide `open-system-settings`,
  `help`, `done` and `closed`.
- Swift calls the handler only on the main thread. Python never does real work
  inside the ctypes callback: it queues the event and handles it on the next Tk
  tick (`root.after(0, …)` or the existing `self.events` queue), which avoids
  re-entering Tk from inside an AppKit callback.
- Copy stays in Python (for example `STEPS`, `STATUS_COPY` and the row labels).
  Shared wording stays the same on every platform and existing copy tests keep
  passing. Labels that follow Mac conventions (title case on buttons such as
  "Check for Updates", "Restart to Update", "Release Notes", and the new
  "About & Updates" section) are Mac-only strings in Python. The Windows and
  Linux wording doesn't change. *(Builder-check call.)*
- Settings save exactly as today. Each `settings-changed` goes through the same
  `apply_settings` path the Tk window's `on_save` uses, and saving stays silent.
  Sliders send on release (or are throttled) so a drag doesn't hammer saves.

### Settings window (native look)

- A standard titled, resizable `NSWindow` hosting a `NavigationSplitView`. Its
  default size is about 720 × 560 and it can't be made smaller than the content
  needs.
- **Sidebar:** the **cat stage** sits at the top, a rounded card showing the
  current cat and outfit with a soft Butter-tinted background that works in
  light and dark mode. Below it are three items with SF Symbols: Settings,
  Metrics, Wardrobe. On the Wardrobe page a small **Mix it up** button sits on
  the stage.
- **Settings page:** a `Form` with `.grouped` style:
  - *Companion:* Show my cat while I type (Toggle), Animate my cat (Toggle),
    Start Cat Type when I sign in (Toggle), and Input Monitoring. That last row
    shows a "Set Up…" button (or "Show Setup Steps" after a request) until
    access is granted, then a green "On" with a checkmark. Each row has its
    subtitle as secondary text.
  - *Appearance:* Cat style (Picker, menu style), Favorite spot (Picker, menu
    style), Cat size (Slider 60–175 % with a value label).
  - *Timing & Sound:* Hang around (Slider 0.5–5.0 s), Play cat sounds (Toggle),
    and a Volume slider that is disabled while sounds are off.
  - *About & Updates* (replaces today's footer strip): the version, with a Beta
    tag when relevant; the update status line; one action button driven by
    `UpdateUiState`: Check for Updates, Update to vX, a progress indicator while
    downloading, or Restart to Update; and a "Release Notes" link.
- **Metrics page:**
  - A row of three stat cards: Today, Last 7 days, All time.
  - An *Activity* section with a segmented range control (1d / 7d / 30d), a
    segmented view control (Line / Columns), and ‹ › buttons with the period
    label.
  - A Swift Charts `LineMark`/`AreaMark` or `BarMark` chart. Hovering shows the
    exact count for a point; when the chart has keyboard focus, ← → Home End
    move the selection.
  - The chosen view persists through `metrics_view`, as today.
  - The series must equal the Tk version's for the same data. The builder
    decides whether Swift aggregates the raw daily and hourly buckets or Python
    sends ready-made series. Either way, a shared test fixture checks parity.
- **Wardrobe page:**
  - One section per slot (Hats, Glasses, Neckwear, Back, Ears), each a wrapping
    grid of square tiles showing the item art. This replaces the five-per-page
    carousel, which existed to fit the Tk layout.
  - Worn tile: accent ring and a checkmark badge. Locked tile: dimmed with a
    `lock.fill` badge. Newly unlocked: a "New" badge, and the page scrolls to the
    first one when opened that way.
  - Clicking an unlocked tile wears it; clicking the worn tile takes it off.
  - The tooltip (`.help`) uses the existing `tile_tooltip` text. Secret items
    follow `visible_accessories`, exactly as today.
  - **Try-on:** hovering any tile, locked ones included, dresses the stage in
    that item until the pointer leaves. It must feel immediate.
- **Cat stage images** come from Python (`cat_artwork.load_frame`) as PNG files
  in a per-run cache folder, passed by path. The stage plays a short idle loop
  when animations are on and Reduce Motion is off. For try-on to feel
  immediate, Python pre-renders the stage image for every visible item
  (current cat, current outfit with that one slot swapped) in the background
  when the Wardrobe page opens. Swift shows the cached image on hover, and the
  current one until the try-on image is ready. The builder picks the frame
  count and resolution (2× for Retina).

### Setup guide (native look)

- A small fixed-size window titled "Set Up Cat Type": "Let your cat see you
  type", then three numbered steps. Each step's state (todo, current, done)
  shows as an SF Symbol: an empty circle, a filled number, or a checkmark.
- The illustration redraws today's picture as a native-looking mock System
  Settings row with a switch that animates on. It's static under Reduce Motion.
- Below the steps: the status line, with the animated "waiting" dots, the
  primary button (Open System Settings, Open System Settings Again, or Done),
  and a Help link.
- The behaviour stays in Python: `guide_stage`, `step_states`, polling for
  access, and opening the Settings pane.

### Activation, focus and lifecycle

- Opening, closing and focus keep today's activation-policy dance. Closing
  either window emits `closed`, which calls the same `on_close` callbacks.
- Escape and ⌘W close a window; ⌘, from the menu bar is out of scope.
- Quitting Cat Type closes any open SwiftUI window cleanly before Tk shuts down.

### Build and packaging

- A new `scripts/build_macos_ui.py`, modelled on the update-helper script,
  compiles the Swift package to `libCatTypeUI.dylib` with `swiftc` (or
  `swift build -c release`) and `-target <arch>-apple-macos14`.
- `CatType.spec` builds it and bundles it on macOS, next to the update helper.
- `codesign --deep` in `build_macos_direct.sh` already signs nested binaries;
  confirm the signature check still passes.
- Running from source looks for the library in a build folder (for example
  `build/macos-ui/`). If it isn't there, the app uses Tk and logs how to build
  the library.
- CI (`.github/workflows/build.yml`, `release.yml`) builds the library on the
  macOS jobs.

### First step: a go/no-go spike

Before building the real windows, spike a minimal interactive SwiftUI window
loaded from the dylib while Tk's event loop runs. Today's overlay doesn't prove
this works: it's an `NSWindow`, but deliberately non-interactive. The spike
checks key focus, typing in a field, Escape and ⌘W, arrow keys, a `Picker`
menu, hover tracking, an animation, opening and closing repeatedly, and
quitting cleanly. If any of these can't be made to work, stop and bring the
findings back to the owner before going further. Don't switch to the helper app
or ship known gaps without asking. *(Builder-check call.)*

### Testing

- **Python:** unit tests for `macos_ui.py` against a fake library: payload
  shape, event routing to the same callbacks, partial updates, and every
  fallback path (not Mac, macOS 12 or 13, a leftover crash
  marker, library missing, version mismatch, env
  override). Add a parity test for metrics series.
- **Swift:** `swift test` for the view models: event emission, update-state →
  button mapping, guide stage → step symbols, metrics aggregation (if done in
  Swift), and wardrobe tile state.
- The existing Tk tests stay. Tk is still the Windows/Linux UI and the Mac
  fallback.
- **Manual check on a real Mac:** every page in light and dark mode, VoiceOver
  on the main controls, Reduce Motion, try-on speed, the update button states,
  and the guide flow from "start" through "granted".

### Feature parity checklist

The Mac SwiftUI version must cover each of these from the Tk version:

- auto-save
- live keystroke and metrics refresh
- newly unlocked items opening the Wardrobe page
- try-on
- Mix it up
- locked-tile progress tooltips
- secret-item hiding
- update states and the release-page link
- the Input Monitoring row and its states
- the Beta tag
- launch-at-startup
- the volume slider tied to sounds
- metrics range, view and period navigation, with hover and keyboard inspection
- the guide's three stages and Help link
- the "waiting" animation

## Left to the builder

- Exact folder and file names, and the JSON field names.
- Whether metrics series are computed in Swift or in Python. Parity is required.
- Stage frame count and resolution, the cache location and its cleanup.
- Exact window sizes, paddings and SF Symbol choices within the native look.
- How the bridge reports a Swift-side error back to Python for logging.
- The wording of the new `CONTEXT.md` macOS note.
