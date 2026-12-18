# Native SwiftUI Windows on macOS — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** On macOS 14+, show the Settings window (Settings, Metrics, Wardrobe and the cat stage) and the Input Monitoring setup guide as native SwiftUI windows. Every other platform, and any failure, falls back to the existing Tk windows.

**Architecture:** A Swift package compiles to `libCatTypeUI.dylib`, which has a small C interface (`@_cdecl`). Python loads it lazily with `ctypes`, sends each window a JSON snapshot (and partial updates), and receives JSON events through one C callback. It handles those events on the next Tk tick. Python keeps all logic, wording and artwork. Swift only renders. `cat_type.py` builds windows through two factory methods that pick SwiftUI or Tk.

**Tech Stack:** Python 3 / Tkinter / ctypes / PyObjC (existing); Swift 6 toolchain, SwiftUI, Swift Charts, Observation (macOS 14); PyInstaller; `unittest` via `scripts/run_ci_tests.py`; `swift test`.

**Spec:** `docs/superpowers/specs/2026-12-18-macos-swiftui-windows-design.md`. Read it before starting any task.

## Global Constraints

- SwiftUI windows only when `sys.platform == "darwin"` **and** macOS ≥ 14.0. macOS 12/13 use Tk. `LSMinimumSystemVersion` stays `"12.0"`.
- Swift is compiled with `-target <arch>-apple-macos14` (`arm64` or `x86_64` from `uname -m`).
- Load the library lazily, the first time a SwiftUI window opens. Never at app start.
- `CAT_TYPE_TK_WINDOWS=1` forces Tk.
- Any fallback logs exactly one line to stderr, `Cat Type: using Tk windows: <reason>`.
- Crash marker: `default_settings_path().parent / "swiftui-window.open"`. Arm it before opening any SwiftUI window, and disarm it when the last SwiftUI window closes or the app shuts down cleanly. If it's left behind at load, use Tk for that run, clear it, and log the reason.
- Bridge version constant `1`, on both sides. A mismatch means Tk.
- Swift calls the Python event handler only on the main thread. Python never does work inside the ctypes callback: it queues the event and drains the queue with `root.after(0, …)`.
- Shared copy lives in Python and doesn't change. The Mac-only labels are exactly: `Check for Updates`, `Checking…`, `Update to {version}`, `Downloading…`, `Restart to Update`, `Update failed. Try Again`, `Release Notes`, and section title `About & Updates`.
- Windows/Linux behaviour and Tk copy must not change. Every existing test keeps passing.
- Settings save silently through the same `on_save` (`CatTypeApp.apply_settings`) path. Sliders emit `settings-changed` on release only.
- Native look: system font, light and dark mode, Butter Sun `#F2D66B` as `.tint`, and Reduce Motion respected (no stage loop or switch animation).

## Review Focus

1. **Event during teardown.** An event that arrives after its window closed, or after `shutdown()` began, is dropped without error. Test: `test_events_after_close_are_dropped` (Task 2).
2. **Library present but wrong architecture or corrupt.** `ctypes.CDLL` raises `OSError` → Tk, one log line, and the crash marker is not armed. Test: `test_unloadable_library_falls_back` (Task 2).
3. **Settings changed outside the window while it's open** (menu bar "Enabled", Input Monitoring revoked, a new unlock). The window reflects it without echoing a `settings-changed` back. Test: `test_external_change_updates_without_echo` (Swift, Task 5) and `test_set_enabled_sends_patch` (Task 5).
4. **Metrics day boundary.** A period computed just before midnight and redrawn after must use the new `now`. Python recomputes on every `metrics-period` event and on `update_usage_metrics`. Test: `test_chart_period_uses_given_now` (Task 3).
5. **Try-on before its image is cached.** Hovering an item whose image isn't rendered yet keeps showing the current outfit, then swaps in the try-on image when it arrives if the pointer is still on that tile. Test: `test_try_on_render_arrives_after_leave_is_ignored` (Task 7).

---

## File structure

| File | Responsibility |
|---|---|
| `macos/CatTypeUI/Package.swift` | Swift package: dynamic library `CatTypeUI` and a test target. Platform `.macOS(.v14)`. |
| `macos/CatTypeUI/Sources/CatTypeUI/Bridge.swift` | `@_cdecl` C ABI, the handle registry, and JSON in/out. |
| `.../Sources/CatTypeUI/Events.swift` | `UIEvent` enum, its JSON encoding, and the `EventSink` typealias. |
| `.../Sources/CatTypeUI/WindowHost.swift` | `NSWindow` + `NSHostingView`, Escape/⌘W, close → `closed` event. |
| `.../Sources/CatTypeUI/Guide/GuideModel.swift`, `GuideView.swift`, `SwitchIllustration.swift` | Setup guide. |
| `.../Sources/CatTypeUI/Settings/SettingsModel.swift` | `@Observable` model for the whole Settings window. |
| `.../Sources/CatTypeUI/Settings/SettingsRootView.swift`, `CatStageView.swift`, `SettingsPage.swift`, `AboutUpdatesSection.swift`, `MetricsPage.swift`, `WardrobePage.swift` | The views. |
| `macos/CatTypeUI/Tests/CatTypeUITests/*.swift` | Model and encoding tests. |
| `scripts/build_macos_ui.py` | Compiles the dylib into `build/macos-ui/libCatTypeUI.dylib`. |
| `macos_ui_bridge.py` | Loader, platform and version gating, crash marker, ctypes calls, event queue. |
| `macos_ui_windows.py` | `MacSettingsWindow`, `MacPermissionGuideWindow`, and the pure payload builders. |
| `metrics_chart.py` | Tk-free chart-period maths, used by **both** the Tk and Swift metrics pages. |
| `settings_copy.py` | Tk-free row titles and subtitles, option labels, and the privacy text, used by both UIs. |
| `ui_image_cache.py` | Renders stage frames and item thumbnails to PNG files for Swift. |
| `cat_type.py` | The window factories, `exists()` call sites, and marker disarm on shutdown. |
| `settings_window.py`, `wardrobe_view.py`, `cat_accessories.py` | Extract the shared pure helpers; add `SettingsWindow.exists()`. |
| `CatType.spec`, `.github/workflows/build.yml`, `.github/workflows/release.yml`, `scripts/run_ci_tests.py`, `CONTEXT.md` | Packaging, CI and docs. |

Python tests: `tests/test_macos_ui_bridge.py`, `tests/test_macos_ui_windows.py`, `tests/test_metrics_chart.py`, `tests/test_ui_image_cache.py`. Each one is added to `TEST_MODULES` in `scripts/run_ci_tests.py`.

---

### Task 1: Go/no-go spike — interactive SwiftUI window inside Tk's event loop

Throwaway code. It lives in the scratchpad, not the repo. Only the findings note is committed.

**Files:**
- Create: `docs/research/2026-12-18-swiftui-in-tk-spike.md` (findings)

- [ ] **Step 1:** Write a single-file Swift dylib (`swiftc -emit-library -parse-as-library -target arm64-apple-macos14`). It exports `spike_open()`, which opens an `NSWindow` with an `NSHostingView` containing:
  - a `TextField`
  - a `Picker(.menu)`
  - a `Toggle`
  - a `Slider`
  - a hover-tracked rectangle that changes colour
  - a `withAnimation` spring
  - a focusable view using `onKeyPress(.leftArrow)`
  - a `Chart` with `chartXSelection`

  It also exports `spike_set_handler(fn)`; the window calls the handler with a C string on each interaction.
- [ ] **Step 2:** Write a Python script that:
  - creates `tk.Tk()` the way `_create_tk_root` does in `cat_type.py`
  - sets the activation policy to Accessory the way `open_settings` does
  - loads the dylib with `ctypes`, registers a `CFUNCTYPE(None, c_char_p)` handler that prints, then calls `spike_open()`
  - also opens a Tk `Toplevel`
- [ ] **Step 3:** Check by hand, and record pass or fail with notes for each:
  - key focus and typing
  - Escape and ⌘W
  - the arrow-key handler
  - the picker menu opens and selects
  - hover
  - the animation runs smoothly
  - the chart selection
  - the Tk window still responds while the SwiftUI window is open
  - opening and closing 10 times
  - quitting with the SwiftUI window open
  - callbacks arriving on the main thread (`Thread.isMainThread`)
- [ ] **Step 4:** Write the findings note.
  - **If any item fails and can't be fixed in the spike, stop here and report to the owner.** Don't continue with the plan.
- [ ] **Step 5:** Commit the note: `git commit -m "docs: record SwiftUI-in-Tk spike findings"`

---

### Task 2: Bridge — Swift C ABI, build script, Python loader, crash marker

**Files:**
- Create: `macos/CatTypeUI/Package.swift`, `Sources/CatTypeUI/{Bridge,Events,WindowHost}.swift`, `Tests/CatTypeUITests/EventEncodingTests.swift`
- Create: `scripts/build_macos_ui.py`, `macos_ui_bridge.py`, `tests/test_macos_ui_bridge.py`
- Modify: `.gitignore` (add `macos/CatTypeUI/.build/`)

**Interfaces:**
- Produces (C ABI):

  ```c
  int32_t catui_version(void);                                    // returns 1
  void    catui_set_event_handler(void (*fn)(int64_t handle, const char *json));
  int64_t catui_open(const char *kind, const char *json);         // "settings" | "guide"; 0 on failure
  void    catui_update(int64_t handle, const char *json);         // partial: only keys present change
  void    catui_show(int64_t handle, int32_t activate);
  void    catui_close(int64_t handle);                            // emits {"event":"closed"} once
  ```

  The JSON a handler receives is always `{"event": "<name>", ...}`.
- Produces (Swift): `enum UIEvent: Encodable` with `func json() -> String`; `typealias EventSink = (UIEvent) -> Void`. Window models take an `EventSink`. A window kind registers through `WindowHost.open(kind:payload:) -> Int64`. In this task the only registered kind is `"probe"`: a blank window used by the tests and by Task 4's smoke check.
- Produces (Python, `macos_ui_bridge.py`):
  - `BRIDGE_VERSION = 1`
  - `MARKER_NAME = "swiftui-window.open"`
  - `def library_candidates(*, frozen_root: Path | None, project_root: Path) -> list[Path]`
    - When frozen: `frozen_root / "libCatTypeUI.dylib"`.
    - Otherwise: `project_root / "build" / "macos-ui" / "libCatTypeUI.dylib"`.
  - `class CrashMarker`: `__init__(path: Path)`, `left_behind() -> bool`, `arm() -> None`, `disarm() -> None`. Arm and disarm never raise; they log OSError.
  - `class Bridge`:
    - `__init__(library: object, schedule: Callable[[Callable[[], None]], None], marker: CrashMarker)`
    - `open(kind: str, payload: dict, on_event: Callable[[dict], None]) -> int`
    - `update(handle: int, patch: dict) -> None`
    - `show(handle: int, *, activate: bool) -> None`
    - `close(handle: int) -> None`
    - `open_count -> int` (property)
    - `shutdown() -> None`: closes every handle and disarms.
  - `def load_bridge(schedule, *, platform: str = sys.platform, mac_version: tuple[int, int] | None = None, environ: Mapping[str, str] = os.environ, candidates: Sequence[Path] | None = None, marker: CrashMarker | None = None, cdll: Callable[[str], object] = ctypes.CDLL) -> Bridge | None`
    - Returns `None` and logs the one-line reason (see Global Constraints) on any failure.
    - The result is cached for the process, so a failure isn't retried on every open.

- [ ] **Step 1: Write the failing Python tests** in `tests/test_macos_ui_bridge.py`, using a fake library object whose `catui_*` attributes record calls:
  - `test_not_darwin_falls_back`: `load_bridge(..., platform="win32")` is `None`.
  - `test_macos_13_falls_back`: `mac_version=(13, 6)` gives `None`.
  - `test_env_forces_tk`: `environ={"CAT_TYPE_TK_WINDOWS": "1"}` gives `None`.
  - `test_missing_library_falls_back`: no candidate exists, so `None`.
  - `test_unloadable_library_falls_back`: `cdll` raises `OSError`, so `None`, and the marker file doesn't exist afterwards.
  - `test_version_mismatch_falls_back`: the fake `catui_version` returns 2, so `None`.
  - `test_leftover_marker_falls_back_once`:
    - The marker file exists, so the first `load_bridge` is `None` and the file is removed.
    - A second, uncached call returns a `Bridge`.
  - `test_open_arms_and_last_close_disarms`:
    - After `open`, the marker exists.
    - After the `closed` event for the last handle, it doesn't.
  - `test_events_are_queued_not_run_inline`:
    - Invoking the registered C callback doesn't call `on_event`.
    - Running the scheduled callable does, with the parsed dict.
  - `test_events_after_close_are_dropped`: an event for an already-closed handle, or after `shutdown()`, calls nothing and raises nothing.
  - `test_update_sends_json_bytes`: `update(h, {"a": 1})` passes `b'{"a": 1}'` to the fake library.
- [ ] **Step 2:** Run `python -m unittest tests.test_macos_ui_bridge -v`. Expected: it fails with an ImportError.
- [ ] **Step 3:** Implement `macos_ui_bridge.py` to the interface above.
  - Keep the `CFUNCTYPE` callback object alive on the `Bridge`.
  - Get the macOS version from `platform.mac_ver()` when `mac_version` is `None`.
- [ ] **Step 4:** Run the tests. Expected: they pass.
- [ ] **Step 5: Write the Swift test** `EventEncodingTests.testClosedEncodes`: `UIEvent.closed.json() == #"{"event":"closed"}"#`. Run `swift test --package-path macos/CatTypeUI`. Expected: FAIL.
- [ ] **Step 6:** Implement `Package.swift`, `Events.swift`, `Bridge.swift` and `WindowHost.swift`.
  - `WindowHost` closes on Escape and ⌘W through `NSWindowDelegate`.
  - `catui_close` sends `closed` exactly once.
  - Every entry point is `@MainActor`-safe: `MainActor.assumeIsolated`, because Python calls on the main thread.
- [ ] **Step 7:** Run `swift test --package-path macos/CatTypeUI`. Expected: PASS.
- [ ] **Step 8:** Implement `scripts/build_macos_ui.py`, modelled on `scripts/build_macos_update_helper.py`:
  - Signature: `def build_macos_ui(output: Path) -> Path`.
  - It runs `swift build -c release --package-path macos/CatTypeUI --triple <arch>-apple-macosx14.0` and copies the `.dylib` to `output`.
  - `main()` defaults to `build/macos-ui/libCatTypeUI.dylib`.

  Run `python scripts/build_macos_ui.py`. Expected: it prints the path and the file exists.
- [ ] **Step 9:** Commit: `git commit -m "feat(macos): SwiftUI bridge library and Python loader with Tk fallback"`

---

### Task 3: Shared, Tk-free helpers — chart periods, settings copy, mixed outfit

These have to exist before the Swift windows, so both UIs read one source.

**Files:**
- Create: `metrics_chart.py`, `settings_copy.py`, `tests/test_metrics_chart.py`
- Modify: `settings_window.py` (`_draw_metrics` 2357+, `_metric_interval_label` 2223, `_metric_hour_label` 2249, `_refresh_usage_metrics` 2810, `_build_settings_sections` 3040, `CAT_STYLE_LABELS`/`PLACEMENT_LABELS` 35–49, `PRIVACY_TEXT`)
- Modify: `wardrobe_view.py:566` (`mix_it_up`), `cat_accessories.py`

**Interfaces (Produces):**
- `metrics_chart.py`:
  - `@dataclass(frozen=True) class ChartPeriod`, with fields:
    - `values: tuple[int, ...]`
    - `labels: tuple[str | None, ...]`
    - `exact_labels: tuple[str, ...]`
    - `visible_count: int`
    - `start: date`
    - `end: date`
    - `interval_label: str`
    - `short_interval_label: str`
    - `empty_message: str`
    - `can_go_next: bool`
  - `def chart_period(metrics: UsageMetrics, range_days: int, offset: int, now: datetime) -> ChartPeriod`. The body is moved from `SettingsWindow._draw_metrics`'s data half, unchanged in behaviour.
  - `def interval_label(start: date, end: date, *, today: date, short: bool = False) -> str`, moved from `_metric_interval_label`.
  - `def hour_label(day: date, hour: int) -> str`, moved.
  - `def totals(metrics: UsageMetrics, today: date) -> dict[str, int]`, returning keys `today`, `week`, `all_time`.
  - `def to_payload(period: ChartPeriod) -> dict`: dates as ISO strings.
- `settings_copy.py`:
  - `ROWS: dict[str, tuple[str, str]]`, where key → (title, subtitle). Keys: `enabled`, `animations`, `launch_at_startup`, `input_monitoring`, `cat_style`, `placement`, `size_percent`, `hold_seconds`, `sounds`.
  - `SECTIONS`: the order `(("COMPANION", (...keys)), ("APPEARANCE", ...), ("TIMING & SOUND", ...))`.
  - `CAT_STYLE_LABELS`, `PLACEMENT_LABELS`, `PRIVACY_TEXT`. These are moved, and `settings_window` re-imports them, so existing imports still work.
- `cat_accessories.py`: `def mixed_outfit(unlocked: set[str], outfit: dict[str, str], choice: Callable[[list[str]], str] = random.choice) -> dict[str, str]`. `WardrobeView.mix_it_up` calls it.

- [ ] **Step 1: Write the failing tests** in `tests/test_metrics_chart.py`:
  - `test_one_day_today_counts_only_elapsed_hours`: `now=datetime(2026,12,18,9,30,tzinfo=...)`, `range_days=1`, `offset=0`. `visible_count == 10`, `interval_label == "Today · 18 Dec 2026"`, `empty_message == "No activity recorded today yet"`.
  - `test_seven_days_labels_weekdays`: `labels` are the `%a` names for 12–18 Dec, and `can_go_next is False` at offset 0.
  - `test_previous_period_can_go_next`: offset −1 gives `can_go_next is True`, and `end == date(2026,12,11)`.
  - `test_thirty_day_labels_every_fifth`: indices 0, 5, … and the last index are labelled; every other one is `None`.
  - `test_chart_period_uses_given_now`: the same metrics at `now` 23:59 on 18 Dec and at 00:01 on 19 Dec give different `end`.
  - `test_totals`: fixture with known daily counts → exact `today`, `week` and `all_time`.
  - `test_mixed_outfit_only_unlocked`: with `choice=lambda xs: xs[0]`, only unlocked ids are chosen, and a slot with none unlocked keeps its current value.
- [ ] **Step 2:** Run `python -m unittest tests.test_metrics_chart -v`. Expected: it fails with an ImportError.
- [ ] **Step 3:** Implement `metrics_chart.py` by moving logic out of `settings_window.py`.
  - The Tk `_draw_metrics` now calls `chart_period(...)` and keeps only the drawing.
  - The old staticmethods delegate to the moved functions, so existing tests keep working.
- [ ] **Step 4:** Implement `settings_copy.py`, and make `_build_settings_sections` read `ROWS`. Implement `mixed_outfit`, and have `WardrobeView.mix_it_up` call it.
- [ ] **Step 5:** Run `python -m unittest tests.test_metrics_chart tests.test_settings_window tests.test_wardrobe tests.test_wardrobe_integration -v`. Expected: all pass, with existing tests unchanged.
- [ ] **Step 6:** Commit: `git commit -m "refactor: share chart periods, settings copy and outfit mixing outside Tk"`

---

### Task 4: SwiftUI setup guide, and wiring it in

**Files:**
- Create: `Sources/CatTypeUI/Guide/{GuideModel,GuideView,SwitchIllustration}.swift`, `Tests/CatTypeUITests/GuideModelTests.swift`
- Create: `macos_ui_windows.py` (guide part), `tests/test_macos_ui_windows.py`
- Modify: `cat_type.py:2676-2709` (`open_permission_guide`, `_permission_guide_closed`)

**Interfaces:**
- Consumes: `Bridge` and `load_bridge` (Task 2). `STEPS`, `STATUS_COPY`, `PRIMARY_LABELS`, `guide_stage`, `step_states` from `permission_guide.py`.
- Produces (Python):
  - `def guide_payload(*, granted: bool, opened: bool) -> dict`, returning keys:
    - `version`
    - `title` (`"Set Up Cat Type"`)
    - `heading` (`"Let your cat see you type"`)
    - `steps`: a list of `{"title", "body", "state"}`
    - `status`
    - `primary_label`
    - `stage`
    - `help_label`
  - `class MacPermissionGuideWindow`:
    - `__init__(bridge: Bridge, *, granted: bool, opened: bool, on_open_settings, on_help, on_close)`
    - `set_status(*, granted: bool, opened: bool) -> None`
    - `exists() -> bool`
    - `show(*, activate: bool = False) -> None`
    - `close() -> None`
- Guide events: `open-system-settings` (primary while not granted), `done` (primary when granted, which closes), `help`, and `closed`.
- Produces (`cat_type.py`): `def _create_permission_guide(self, **kwargs) -> PermissionGuideWindow | MacPermissionGuideWindow`.
  - It calls `self._swiftui_bridge()`, which lazily calls `load_bridge(lambda fn: self.root.after(0, fn))` once and caches the result.
  - It returns the Mac class, or else the existing Tk class with the same keyword arguments.

- [ ] **Step 1: Write the failing Python tests:**
  - `test_guide_payload_waiting`: with `granted=False` and `opened=True`, the step states are `["done","current","todo"]`, `primary_label == "Open System Settings Again"`, and the status equals `STATUS_COPY["waiting"]`.
  - `test_guide_primary_routes`:
    - A fake bridge delivers `{"event":"open-system-settings"}` → `on_open_settings` is called once.
    - `{"event":"help"}` → `on_help` is called.
    - `{"event":"closed"}` → `on_close` is called, and `exists()` is False.
  - `test_guide_set_status_sends_patch`: `set_status(granted=True, opened=True)` sends an update whose `stage == "granted"` and `primary_label == "Done"`.
  - `test_factory_falls_back_to_tk`: when `_swiftui_bridge()` returns None, the factory returns a `PermissionGuideWindow`. Use the existing test-app helpers in `tests/test_behavior.py` for constructing `CatTypeApp` doubles.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement `guide_payload` and `MacPermissionGuideWindow`, and the factory plus `_swiftui_bridge` in `cat_type.py`. Make `open_permission_guide` call the factory.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5: Write the Swift tests** `GuideModelTests`:
  - The primary button emits `.openSystemSettings` when the stage is not granted, and `.done` when it is.
  - Applying a partial update changes only the given fields.
  - The waiting dots cycle through `"", ".", "..", "..."`.
- [ ] **Step 6:** Implement the guide views:
  - A fixed 460-pt-wide window.
  - SF Symbols per step: `circle` for todo, `\(n).circle.fill` for current, and `checkmark.circle.fill` in green for done.
  - `SwitchIllustration`: a mock System Settings row with a Cat Type icon and a `Toggle` that animates on in the waiting stage. It's static under `accessibilityReduceMotion`.
  - A `.borderedProminent` primary button tinted Butter Sun, and a "Help" link button.
- [ ] **Step 7:** Run `swift test`. Expected: PASS. Then run `python scripts/build_macos_ui.py`.
- [ ] **Step 8:** Manual check. Run `python cat_type.py --debug` with Input Monitoring revoked for the dev Python, or use a scratch script that constructs `MacPermissionGuideWindow` against a real bridge. Confirm all three stages, Escape, ⌘W and Help. Take light and dark screenshots.
- [ ] **Step 9:** Commit: `git commit -m "feat(macos): native SwiftUI Input Monitoring setup guide"`

---

### Task 5: SwiftUI Settings window shell — sidebar, static stage, Settings page, About & Updates

**Files:**
- Create: `Sources/CatTypeUI/Settings/{SettingsModel,SettingsRootView,CatStageView,SettingsPage,AboutUpdatesSection}.swift`, `Tests/CatTypeUITests/SettingsModelTests.swift`
- Modify: `macos_ui_windows.py` (the settings part), `tests/test_macos_ui_windows.py`
- Modify: `settings_window.py` (add `def exists(self) -> bool`, returning `bool(self.window.winfo_exists())`, or False after `TclError`)
- Modify: `cat_type.py`:
  - Replace every `settings_window.window.winfo_exists()` and `self._settings_window.window.winfo_exists()` with `.exists()`, at 2100, 2587, 2707, 2888, 3386 and 3548.
  - Route the construction at 3416 through `_create_settings_window(**kwargs)`.
  - Call `bridge.shutdown()` in `shutdown()`.

**Interfaces:**
- Consumes: `settings_copy` (Task 3), `Bridge` (Task 2), and `UpdateUiState` from `auto_update.py`.
- Produces (Python):
  - `def update_action(state: UpdateUiState | None, status: str) -> dict` returns `{"label": str, "enabled": bool, "busy": bool}`, using exactly the Mac labels in Global Constraints:
    - idle or None → `Check for Updates`
    - checking → `Checking…`, disabled, busy
    - available → `Update to {version}`
    - available and the status starts with "Update failed" → `Update failed. Try Again`
    - downloading → `Downloading…`, disabled, busy
    - ready → `Restart to Update`
  - `def settings_payload(*, settings: AppSettings, page: str, input_monitoring: dict | None, update: dict, update_status: str, stage: dict, metrics: dict, wardrobe: dict) -> dict`. Top-level keys:
    - `version`
    - `app_version`
    - `beta`
    - `page`
    - `sections`, from `settings_copy.SECTIONS` and `ROWS`
    - `settings` (`dataclasses.asdict`)
    - `options` (`cat_style` and `placement` as `[label, value]` lists)
    - `privacy`
    - `input_monitoring`
    - `update`
    - `update_status`
    - `stage`
    - `metrics`
    - `wardrobe`
  - `class MacSettingsWindow`. Its `__init__` takes the **same parameters as `SettingsWindow.__init__`** (`settings_window.py:582-601`), except `parent` is replaced by `bridge: Bridge, image_cache: StageImageCache | None`. It exposes:
    - `show()`
    - `show_page(label)`
    - `set_enabled(enabled)`
    - `update_keystroke_count(count)`
    - `update_usage_metrics(metrics)`
    - `update_unlocks(unlocked, newly_unlocked=())`
    - `set_new_unlocks(items)`
    - `set_update_state(state)`
    - `set_update_status(text, checking=False)`
    - `set_input_monitoring_status(granted, *, request_attempted=False)`
    - `exists()`
    - `close()`
  - In this task `stage`, `metrics` and `wardrobe` are placeholders: `{}` and a stage with one idle image.
- Settings events:
  - `settings-changed {"settings": {...}}`: `AppSettings(**fields).normalized()` → `on_save`. Catch `OSError` and log it like `SettingsWindow._save`.
  - `page-changed {"page"}`
  - `check-updates` → `on_check_for_updates`
  - `open-release-page` → `on_open_release_page`
  - `request-input-monitoring` → `on_request_input_monitoring`
  - `closed` → `on_close`
- Swift model rule: applying a payload or patch from Python never emits `settings-changed`. Only user edits do.

- [ ] **Step 1: Write the failing Python tests:**
  - `test_update_action_labels`, one assertion per phase, with the exact labels above.
  - `test_settings_changed_saves_normalized`: an event with `size_percent: 999` reaches `on_save` with the normalized value.
  - `test_save_oserror_is_logged_not_raised`.
  - `test_set_enabled_sends_patch`: it sends `{"settings": {..., "enabled": False}}` and no event is synthesized.
  - `test_closed_calls_on_close_and_exists_false`.
  - `test_factory_picks_mac_when_bridge`, and `test_factory_falls_back_to_tk`.
  - `test_tk_settings_window_exists_false_after_destroy`, in `tests/test_settings_window.py`.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement the Python side, and update the `cat_type.py` call sites.
- [ ] **Step 4:** Run the new tests plus `tests.test_behavior` and `tests.test_settings_window`. Expected: all pass.
- [ ] **Step 5: Write the Swift tests** `SettingsModelTests`:
  - `testToggleEmitsSettingsChanged`.
  - `testExternalChangeUpdatesWithoutEcho`: applying the patch `enabled=false` emits nothing.
  - `testSliderEmitsOnlyOnRelease`: the model's `commitSlider()` emits, while `dragSlider` doesn't.
  - `testVolumeDisabledWhenSoundsOff`.
  - `testUpdateButtonUsesPayloadLabel`.
- [ ] **Step 6:** Implement the views.
  - `NavigationSplitView`: the sidebar has `CatStageView` at the top, plus `Label("Settings", systemImage: "gearshape")`, `("Metrics", "chart.xyaxis.line")` and `("Wardrobe", "tshirt")`. The column width is fixed (about 200 pt), and the stage card is about 168×112 pt with a Butter Sun tint at 25% opacity.
  - `SettingsPage`: a `Form` with `.formStyle(.grouped)`.
    - Each row is a `LabeledContent` or `Toggle`, with its subtitle in `.secondary` `.caption` text.
    - The pickers use `.pickerStyle(.menu)`.
    - The sliders have a trailing value label: `"\(Int)%"` and `"%.1fs"`.
    - The Input Monitoring row shows a "Set Up…" button (or "Show Setup Steps" after a request), or `Label("On", systemImage: "checkmark.circle.fill")` in green. Its `.help` is the privacy text.
  - `AboutUpdatesSection`:
    - "Cat Type {app_version}", plus a "Beta" capsule when `beta`.
    - The `update_status` text.
    - The action button, with a `ProgressView().controlSize(.small)` while busy.
    - A "Release Notes" link button.
  - The window's default size is 720×560 and its minimum is 640×480. It's titled "Cat Type Settings", or the current title of the Tk window if that differs. `show_page` selects the sidebar item.
- [ ] **Step 7:** Run `swift test` and build the library. Manual check: open Settings from the menu bar. Toggle each control and confirm `settings.json` changes. Confirm that the menu bar "Enabled" toggle updates the open window, that the update button cycles (trigger "Check for Updates"), and that the window works in light and dark mode. Take screenshots.
- [ ] **Step 8:** Commit: `git commit -m "feat(macos): native SwiftUI Settings window with Settings page"`

---

### Task 6: Metrics page

**Files:**
- Create: `Sources/CatTypeUI/Settings/MetricsPage.swift`, and tests in `SettingsModelTests.swift`
- Modify: `macos_ui_windows.py`, `tests/test_macos_ui_windows.py`

**Interfaces:**
- Consumes: `metrics_chart.chart_period`, `totals` and `to_payload` (Task 3).
- Produces:
  - Payload `metrics = {"totals": {...}, "range_days": int, "offset": int, "view": settings.metrics_view, "chart": to_payload(period)}`.
  - Event `metrics-period {"range_days": 1|7|30, "offset": int<=0}`. Python recomputes with `datetime.now().astimezone()` and sends a `metrics` patch.
  - The view (Line or Columns) changes through `settings-changed` (`metrics_view`).

- [ ] **Step 1: Write the failing Python tests:**
  - `test_metrics_period_event_recomputes`: the patch's chart equals `to_payload(chart_period(metrics, 30, -1, now))` for a frozen `now`. Inject `now: Callable[[], datetime]` into `MacSettingsWindow` for tests.
  - `test_update_usage_metrics_sends_totals`.
  - `test_positive_offset_clamped_to_zero`.
- [ ] **Step 2:** Run them. Expected: FAIL. Implement. Run again. Expected: PASS.
- [ ] **Step 3: Write the Swift tests:**
  - The next button is disabled when `can_go_next` is false.
  - Choosing a range emits `metrics-period` with `offset` 0.
  - Moving the keyboard selection clamps to `0..<visible_count`.
- [ ] **Step 4:** Implement `MetricsPage`:
  - A `HStack` of three `GroupBox` stat cards (Today, Last 7 days, All time) using `.monospacedDigit()`.
  - An "Activity" `GroupBox` with segmented `Picker`s for `1d/7d/30d` and `Line/Columns`, the ‹ › buttons, and the `short_interval_label` (with the full `interval_label` as `.help`).
  - The `Chart`:
    - For Line, `LineMark` + `AreaMark` over the `visible_count` points. For Columns, `BarMark`. Use the Butter Sun tint.
    - `chartXSelection(value:)` shows a `RuleMark` with an annotation of `exact_labels[i]` and the count.
    - It's focusable, and `onKeyPress` handles ← → Home End to move the selection.
    - When everything is zero, the `empty_message` is overlaid.
- [ ] **Step 5:** Run `swift test`. Manual check: compare against the Tk Metrics page with `CAT_TYPE_TK_WINDOWS=1` on the same data. The numbers and labels must match. Take screenshots.
- [ ] **Step 6:** Commit: `git commit -m "feat(macos): native Metrics page with Swift Charts"`

---

### Task 7: Wardrobe page, animated stage and try-on

**Files:**
- Create: `ui_image_cache.py`, `tests/test_ui_image_cache.py`, `Sources/CatTypeUI/Settings/WardrobePage.swift`, and Swift tests
- Modify: `Sources/CatTypeUI/Settings/CatStageView.swift`, `macos_ui_windows.py`, `tests/test_macos_ui_windows.py`

**Interfaces:**
- Consumes: `cat_artwork.load_frame`, `cat_artwork.item_art`, `cat_accessories.visible_accessories`, `SLOT_LABELS`, `mixed_outfit`, `wardrobe_view.tile_tooltip`, and `achievements.progress`.
- Produces (`ui_image_cache.py`):
  - `STAGE_POSES = ("idle", "tap-left", "tap-right", "excited")`
  - `STAGE_SEQUENCE = ("idle", "tap-left", "idle", "tap-right", "excited", "idle")`
  - `STAGE_PIXELS = 256`
  - `THUMB_PIXELS = 128`
  - `class StageImageCache`:
    - `__init__(assets_root: Path, cache_dir: Path)`. The cache dir defaults to `~/Library/Caches/Cat Type/ui`, and stale files are cleared at init.
    - `frame(variant: str, outfit: dict[str, str], pose: str) -> Path`: rendered on miss, keyed by a hash of the arguments.
    - `cached_frame(variant, outfit, pose) -> Path | None`: never renders.
    - `thumbnail(item_id: str) -> Path`
- Payloads:
  - `stage = {"variants": [...], "frames": {variant: {pose: path}}, "sequence": STAGE_SEQUENCE, "animate": settings.animations, "try_on": path | null}`. The `variants` list has every `CAT_VARIANTS` entry when `cat_style == "alternate"` (the stage rotates the variant each loop), else `[cat_style]`.
  - `wardrobe = {"slots": [{"slot", "label", "items": [{"id", "name", "thumbnail", "state": "worn"|"unlocked"|"locked", "tooltip", "is_new"}]}], "focus_item": id | null}`
- Events:
  - Wearing or removing an item goes through `settings-changed`.
  - `try-on {"slot", "item"}`: Python sends `{"stage": {"try_on": path}}`, rendering via `after_idle` on a miss.
  - `try-on-ended` sends `try_on: null`.
  - `mix-it-up`: `mixed_outfit` → `on_save`.
  - When `page-changed` is `Wardrobe`, Python starts pre-rendering the idle try-on frame for every visible item in `after_idle` steps, one render per step.
- `show_page("Wardrobe")` with pending new unlocks sets `focus_item` to the first new item.

- [ ] **Step 1: Write the failing Python tests:**
  - `test_frame_cached_on_second_call`: patch `load_frame` with a counter, call twice → rendered once.
  - `test_cached_frame_never_renders`.
  - `test_wardrobe_payload_hides_secret_locked_items`: hidden items appear only when unlocked.
  - `test_wardrobe_payload_states_and_tooltip`: the worn, unlocked and locked states, and a tooltip that equals `tile_tooltip(...)`.
  - `test_try_on_render_arrives_after_leave_is_ignored`: `try-on`, then `try-on-ended` before the render callback runs → no `try_on` patch with a path is sent after the null.
  - `test_mix_it_up_saves_mixed_outfit`, with an injected choice.
  - `test_new_unlock_sets_focus_item`.
- [ ] **Step 2:** Run them. Expected: FAIL. Implement. Run again. Expected: PASS.
- [ ] **Step 3: Write the Swift tests:**
  - Clicking an unlocked tile emits `settings-changed` with the slot set to that item. Clicking the worn tile sets the slot to `"none"`.
  - Clicking a locked tile emits nothing.
  - Hover emits `try-on`, and exit emits `try-on-ended`.
  - The stage doesn't advance frames when `animate` is false or Reduce Motion is on.
- [ ] **Step 4:** Implement:
  - `WardrobePage`: a `ScrollViewReader` > `Form`/`VStack` with one section per slot. Each section has a `LazyVGrid(columns: [GridItem(.adaptive(minimum: 72))])` of square tiles.
    - Worn tile: a Butter Sun 2-pt ring and a `checkmark.circle.fill` badge.
    - Locked tile: `.saturation(0)`, `.opacity(0.45)`, and a `lock.fill` badge.
    - New tile: a "New" capsule badge.
    - `.help(tooltip)` on each tile, and `.onHover` for try-on.
    - It scrolls to `focus_item` when that is set.
  - `CatStageView`: a `TimelineView(.periodic(by: 0.35))` stepping through `sequence`, showing `try_on` when it's set. It shows the "Mix it up" button (`shuffle` symbol) only on the Wardrobe page.
- [ ] **Step 5:** Run `swift test`. Manual check: try-on feels immediate after the pre-render finishes; locked tooltips show progress; a new unlock opens the Wardrobe page scrolled to the item; Mix it up works; and the alternate cat style rotates variants on the stage. Take screenshots.
- [ ] **Step 6:** Commit: `git commit -m "feat(macos): native Wardrobe page with live try-on and animated stage"`

---

### Task 8: Packaging, CI and docs

**Files:**
- Modify: `CatType.spec` (after the update-helper block, about lines 41–49), `.github/workflows/build.yml`, `.github/workflows/release.yml`, `scripts/run_ci_tests.py` (`TEST_MODULES`), `CONTEXT.md`, `README.md` (the dev-setup section, if it lists build steps)

- [ ] **Step 1:** In `CatType.spec`, when `is_macos`, call `build_macos_ui(project_root / "build" / "macos-ui" / "libCatTypeUI.dylib")` and append `(str(path), ".")` to `binaries`. Also add `macos_ui_bridge`, `macos_ui_windows`, `metrics_chart`, `settings_copy` and `ui_image_cache` to the hidden imports, if `runtime_modules` doesn't already pick them up.
- [ ] **Step 2:** Add the four new test modules to `TEST_MODULES`. Then run `python scripts/run_ci_tests.py`. Expected: everything passes.
- [ ] **Step 3:** In `build.yml`, on the macOS matrix jobs only, add `swift test --package-path macos/CatTypeUI` and `python scripts/build_macos_ui.py` before the Python tests. Mirror this wherever `release.yml` builds the macOS app.
- [ ] **Step 4:** Build locally with `python -m PyInstaller --noconfirm --clean CatType.spec`. Confirm `dist/Cat Type.app/Contents/Frameworks/libCatTypeUI.dylib` (or wherever PyInstaller places binaries) exists, and that `_MEIPASS` resolution in `library_candidates` finds it. Launch `dist/Cat Type.app` and open Settings.
- [ ] **Step 5:** If a signing identity is available, run `codesign --verify --deep --strict` on the app. Otherwise note that `build_macos_direct.sh`'s `--deep` signing covers the dylib, and leave that check to the release run.
- [ ] **Step 6:** Add to `CONTEXT.md`, under "Settings design language", a **macOS native windows** entry. On macOS 14+, Settings and the setup guide are native SwiftUI in the System Settings style (sidebar, grouped form, system controls, dark mode), with Butter Sun as the tint and the cat stage at the top of the sidebar. The Wardrobe page is one grid per slot instead of carousels. The toybox language above describes the Windows and Linux windows and the Mac fallback.
- [ ] **Step 7:** Commit: `git commit -m "build(macos): bundle the SwiftUI library and test it in CI"`

---

### Task 9: End-to-end verification on a real Mac

- [ ] **Step 1:** Run `python scripts/run_ci_tests.py` and `swift test --package-path macos/CatTypeUI`. Expected: all pass. Record the counts.
- [ ] **Step 2:** From the packaged app, in light and in dark mode, screenshot each Settings page and each guide stage, and send them to the owner.
- [ ] **Step 3:** Work through the spec's Feature parity checklist item by item, ticking each in the PR description.
- [ ] **Step 4:** Turn on VoiceOver and confirm the toggles, pickers, sliders, sidebar and tiles announce their names and values. Turn on Reduce Motion and confirm the stage is static and the switch illustration doesn't animate.
- [ ] **Step 5:** Check each fallback:
  - `CAT_TYPE_TK_WINDOWS=1` opens the Tk window.
  - Deleting `build/macos-ui/libCatTypeUI.dylib` in a source run opens the Tk window, and logs one line.
  - Creating the marker file by hand gives Tk for one run, then SwiftUI on the next.
- [ ] **Step 6:** Confirm that Windows and Linux are untouched: the CI matrix is green on those runners.
