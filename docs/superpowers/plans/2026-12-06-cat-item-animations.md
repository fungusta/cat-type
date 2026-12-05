# Cat and Item Animations Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give every cat small habits (blink, Enter stomp, Backspace oops, pop-in squash) and give chosen accessories motion and short burst effects (dragon fire, confetti, notes…), drawn on the typing overlay with a transparent margin so effects can spill past the cat.

**Architecture:** A pure `AnimationDirector` (new `cat_animation.py`) turns key gestures and time into a hashable `FrameState`. `cat_artwork.posed_svg` learns to draw a `FrameState` (eye swaps, squash, item-part transforms from SVG `data-motion-*` attributes, a burst layer from `assets/effects/<item>.svg`) on an optional margin canvas. The overlay asks the director for a state each tick and gets the picture from a bounded `FrameCache` (new `overlay_frames.py`) that renders on demand and is warmed in idle callbacks.

**Tech Stack:** Python 3, Tkinter, Pillow, resvg-py, unittest (run via `scripts/run_ci_tests.py`).

**Spec:** `docs/superpowers/specs/2026-12-06-cat-item-animations-design.md`

**Python:** `/Users/peterfung/Projects/cat-type/.venv/bin/python` (written `$PY` below). Run single modules with `$PY -m unittest tests.<module> -v`.

## Global Constraints

- Overlay canvas in artwork units: 36 left, 36 right, 30 top, 0 bottom around the 120 cat box. Pixel margins are rounded to whole pixels at every size so the cat's pixels are identical to today's.
- The margin applies to the overlay only; every other `load_frame` caller keeps its 120 square.
- The cat's own 120-unit box is placed exactly where `choose_overlay_position` puts it today.
- Effects are solid shapes only (no gradients with alpha, no opacity < 1): Windows transparency is all-or-nothing.
- Key events never carry key identity: `AppEvent` keeps exactly the fields `kind`, `happened_at`, `paw`. Enter and Backspace become cat *gestures* (`"stomp"`, `"erase"`), like space already becomes `"both"`.
- `AppSettings.animations: bool = True`. Off ⇒ the overlay shows only today's four poses.
- One burst at a time; a waiting burst is dropped after 1.0 s; ≥ 2.5 s from one burst's end to the next one's start; no burst starts during pop-in (first 0.18 s) or once fading has begun.
- All timings live in one table at the top of `cat_animation.py`.
- Flat style: reuse the accessory files' stroke colours and 1.5–2.6 stroke widths.

## Review Focus

1. **Cat below the caret** (below-* placements, or above-* flipped near the top of the screen): rising effects in the top margin would cover the line being typed. Expect bursts clipped to the cat's own box top (y ≥ 0). Test in Task 9.
2. **Cat at a screen edge**: the window may extend past the work area; the cat itself must still land on today's pixel. Test in Task 2.
3. **Outfit or size changed while cached frames exist**: no stale picture of the old outfit may appear. Test in Task 6.
4. **"Alternate" cat style** changes variant every appearance: cache stays bounded. Test in Task 6.
5. **Animations switched off mid-burst**: the next tick shows a still pose. Test in Task 6.

---

## File structure

- Create `cat_animation.py` — `FrameState`, timing/item tables, `AnimationDirector`. Pure, no Tk.
- Create `overlay_frames.py` — `FrameCache`, generic bounded on-demand cache with an idle warm queue. Pure, no Tk.
- Create `assets/effects/<item-id>.svg` — burst frames, one `<g id="frame-N">` per frame, drawn for the right-hand side.
- Modify `cat_artwork.py` — margin geometry, `FrameState` drawing.
- Modify `assets/accessories/*.svg` (wings, capes, bell collar, clips, fishing rod, frog hat) — `data-motion-*` attributes on moving parts.
- Modify `cat_type.py` — gestures, margin placement, director + cache wiring, macOS/Linux surfaces.
- Modify `cat_settings.py`, `settings_window.py` — `animations` setting and switch.
- Modify `CatType.spec` — ship `assets/effects`.
- Tests: new `tests/test_cat_animation.py`, `tests/test_overlay_frames.py`, `tests/test_effect_artwork.py`; extend `tests/test_cat_artwork.py`, `tests/test_behavior.py`, `tests/test_settings.py`, `tests/test_settings_window.py`, `tests/test_overlay_rendering.py`. Add new modules to `TEST_MODULES` in `scripts/run_ci_tests.py`.

---

### Task 1: Margin canvas in the renderer

**Files:**
- Modify: `cat_artwork.py`
- Test: `tests/test_cat_artwork.py`

**Interfaces:**
- Produces:
  - `MARGIN_UNITS = (36, 30, 36, 0)` (left, top, right, bottom)
  - `@dataclass(frozen=True) class OverlayGeometry: width: int; height: int; left: int; top: int; view_box: tuple[float, float, float, float]`
  - `overlay_geometry(size: int) -> OverlayGeometry` — `left = right = round(size*36/120)`, `top = round(size*30/120)`, `width = size + 2*left`, `height = size + top`, `view_box = (-left*120/size, -top*120/size, width*120/size, height*120/size)`.
  - `posed_svg(..., view_box: tuple[float, float, float, float] | None = None)` — sets root `viewBox`, `width`, `height` when given.
  - `vector_png(..., margin: bool = False) -> bytes` and `load_frame(..., margin: bool = False) -> Image.Image` — when `margin`, output is `geometry.width × geometry.height`. `margin` is part of the cache key.

- [ ] **Step 1: Write the failing tests**

```python
def test_overlay_geometry_has_whole_pixel_margins(self):
    for size in (72, 120, 210):
        g = art.overlay_geometry(size)
        self.assertEqual((g.width, g.height), (size + 2 * g.left, size + g.top))
    self.assertEqual(art.overlay_geometry(120), art.OverlayGeometry(192, 150, 36, 30, (-36.0, -30.0, 192.0, 150.0)))

def test_margin_frame_keeps_cat_pixels_identical(self):
    for size in (72, 120, 210):
        plain = art.load_frame(ASSETS, "ginger", "excited", size, back="dragon-wings", hat="crown")
        wide = art.load_frame(ASSETS, "ginger", "excited", size, back="dragon-wings", hat="crown", margin=True)
        g = art.overlay_geometry(size)
        self.assertEqual(wide.size, (g.width, g.height))
        self.assertEqual(wide.crop((g.left, g.top, g.left + size, g.top + size)).tobytes(), plain.tobytes())
        # nothing is drawn in the margin without animation
        self.assertEqual(wide.crop((0, 0, g.width, g.top)).getextrema()[3], (0, 0))
```

- [ ] **Step 2: Run** `$PY -m unittest tests.test_cat_artwork -v` — expect FAIL (`overlay_geometry` missing).
- [ ] **Step 3: Implement** the interfaces above in `cat_artwork.py`. resvg renders `width × height` from the root attributes; pass `width=geometry.width, height=geometry.height` to `svg_to_bytes`.
- [ ] **Step 4: Run** the module — expect PASS, and `tests.test_accessory_artwork` still PASS.
- [ ] **Step 5: Commit** `feat: optional overlay margin canvas for cat frames`

---

### Task 2: Overlay window uses the margin

**Files:**
- Modify: `cat_type.py` (`_load_frames`, `_show`, `apply_settings`, `_MacOSNativeOverlaySurface`, `_shape_linux_overlay`, new placement helper)
- Test: `tests/test_behavior.py` (placement), `tests/test_overlay_rendering.py` (Windows-only size assertions)

**Interfaces:**
- Consumes: `overlay_geometry`, `load_frame(..., margin=True)`, `vector_png(..., margin=True)` from Task 1.
- Produces:
  - `overlay_window_position(caret: ScreenRect, cat_size: int, work_area: ScreenRect, placement: str) -> tuple[int, int]` = `choose_overlay_position(caret, cat_size, cat_size, work_area, placement=placement)` minus `(geometry.left, geometry.top)`.
  - `CatTypeApp.cat_size: int` (= `round(BASE_SIZE * size_percent / 100)`); `frame_width/frame_height` become the margin canvas size.
  - `_MacOSNativeOverlaySurface.set_cat_size(points: int)`; it renders at `round(points * backingScaleFactor())` with `margin=True`.

- [ ] **Step 1: Write the failing tests** (in `tests/test_behavior.py`)

```python
def test_margin_window_keeps_the_cat_where_it_was(self):
    area = ScreenRect(0, 0, 1920, 1080)
    for caret in (ScreenRect(400, 300, 402, 320), ScreenRect(2, 4, 4, 24), ScreenRect(1915, 1060, 1917, 1078)):
        for placement in VALID_PLACEMENTS:
            for size in (72, 120, 210):
                g = overlay_geometry(size)
                x, y = overlay_window_position(caret, size, area, placement)
                self.assertEqual((x + g.left, y + g.top),
                                 choose_overlay_position(caret, size, size, area, placement=placement))
```

Update the Windows-only assertions in `tests/test_overlay_rendering.py` that expect `(size, size)` frames to expect `(g.width, g.height)`, and window captures to use those dimensions (these run on Windows CI only).

- [ ] **Step 2: Run** `$PY -m unittest tests.test_behavior -v` — expect FAIL.
- [ ] **Step 3: Implement.** `_load_frames` passes `margin=True`. `_show` uses `overlay_window_position(snapshot.rect, self.cat_size, area, self.settings.placement)`. Linux shaping loads with `margin=True`. macOS surface gets `set_cat_size(self.cat_size)` wherever it gets `set_outfit` and on size change.
- [ ] **Step 4: Run** `tests.test_behavior`, `tests.test_macos_overlay_focus`, `tests.test_vector_platform_surfaces` — expect PASS.
- [ ] **Step 5: Smoke check on macOS**: `$PY cat_type.py --debug`, type in any text field; the cat appears in the same spot as before. Quit with Ctrl+Alt+Q.
- [ ] **Step 6: Commit** `feat: overlay window gains a transparent margin around the cat`

---

### Task 3: Enter and Backspace become cat gestures

**Files:**
- Modify: `cat_type.py` (`PawAction`, `classify_windows_key`, `classify_portable_key`, `AnimationState.record_key`)
- Test: `tests/test_behavior.py`

**Interfaces:**
- Produces: `PawAction = Literal["left", "right", "both", "alternate", "stomp", "erase"]`. Windows: `0x0D → "stomp"`, `0x08 → "erase"`. Portable: key name `"enter"` → `"stomp"`, `"backspace"` → `"erase"`. `AnimationState.record_key` treats `"stomp"` as `"both"` and `"erase"` as `"right"` for poses. `AppEvent` fields unchanged.

- [ ] **Step 1: Write the failing tests**

```python
def test_enter_and_backspace_are_gestures_not_key_names(self):
    self.assertEqual(classify_windows_key(0x0D), "stomp")
    self.assertEqual(classify_windows_key(0x08), "erase")
    self.assertEqual(classify_portable_key(FakePortableKey(name="enter")), "stomp")
    self.assertEqual(classify_portable_key(FakePortableKey(name="backspace")), "erase")

def test_gestures_map_onto_existing_poses(self):
    state = AnimationState()
    state.record_key(1.0, "stomp"); self.assertEqual(state.frame_name(1.01), "excited")
    state.record_key(2.0, "erase"); self.assertEqual(state.frame_name(2.01), "tap-right")
```

Keep `test_app_event_carries_a_paw_action_but_no_key_identity` unchanged. Update the two existing split tests' expected values for `0x0D`, `0x08`, `"enter"`, `"backspace"` if they list them.

- [ ] **Step 2: Run** `$PY -m unittest tests.test_behavior -v` — expect FAIL.
- [ ] **Step 3: Implement.** Check enter/backspace before the left/right sets. `scripts/preview_svg_cat.py`'s `classify_tk_key` is untouched.
- [ ] **Step 4: Run** `tests.test_behavior`, `tests.test_cat_comparison` — expect PASS.
- [ ] **Step 5: Commit** `feat: Enter and Backspace become stomp and erase gestures`

---

### Task 4: Director with the cat's own animations

**Files:**
- Create: `cat_animation.py`
- Test: `tests/test_cat_animation.py` (add to `TEST_MODULES`)

**Interfaces:**
- Produces:

```python
@dataclass(frozen=True)
class FrameState:
    pose: str = "idle"
    eyes: str = "open"            # "open" | "blink" | "oops"
    mouth_open: bool = False      # forced open mouth (fire)
    squash: int = 0               # index into SQUASH
    motion: tuple[tuple[str, int], ...] = ()   # (slot, frame) for non-rest frames, sorted by slot
    burst: str | None = None      # item id whose effect plays
    burst_frame: int = 0
    side: str = "right"           # burst direction; "right" unless burst is set
    below: bool = False           # cat sits below the caret; only meaningful with burst

    @property
    def still(self) -> bool: ...  # True when equal to FrameState(pose=self.pose)

SQUASH = {0: (1.0, 1.0), 1: (1.06, 0.90), 2: (0.96, 1.06), 3: (1.02, 0.98), 4: (1.03, 0.94)}  # (sx, sy) about (60, 102)
TIMINGS = {"blink_every": (2.5, 5.0), "blink": 0.12, "oops_keys": 4, "oops_window": 1.5,
           "oops": 0.6, "pop_in": ((0.06, 1), (0.12, 2), (0.18, 3)), "stomp": ((0.08, 4), (0.16, 3))}

class AnimationDirector:
    def __init__(self, outfit: Mapping[str, str], *, rng: random.Random | None = None) -> None
    def set_outfit(self, outfit: Mapping[str, str]) -> None
    def appear(self, now: float, *, side: str = "right", below: bool = False) -> None
    def record_key(self, now: float, gesture: str) -> None   # gesture is a PawAction
    def frame_state(self, now: float, pose: str, *, fading: bool) -> FrameState
    def likely_states(self) -> tuple[FrameState, ...]
```

Rules: blink starts at `appear + uniform(*blink_every)` then every `uniform(*blink_every)` after the previous blink, lasts `blink`; suppressed while oops shows. Oops: `oops_keys` erase gestures within `oops_window` ⇒ `eyes="oops"` for `oops`. Pop-in squash sequence runs from `appear`; a stomp gesture starts the stomp sequence and overrides pop-in. `likely_states()` (this task): every pose × eyes open/blink.

- [ ] **Step 1: Write the failing tests** — use `random.Random(1)` and read the first blink time from a director built the same way, never hard-code it.

```python
def test_still_when_nothing_happens(self):
    d = AnimationDirector({}, rng=random.Random(1)); d.appear(10.0)
    self.assertEqual(d.frame_state(10.5, "tap-left", fading=False), FrameState(pose="tap-left"))

def test_pop_in_squash_steps_then_settles(self):
    d = AnimationDirector({}); d.appear(10.0)
    self.assertEqual([d.frame_state(10.0 + t, "idle", fading=False).squash for t in (0.01, 0.07, 0.13, 0.2)], [1, 2, 3, 0])

def test_stomp_squashes_and_overrides_pop_in(self):
    d = AnimationDirector({}); d.appear(10.0); d.record_key(10.05, "stomp")
    self.assertEqual(d.frame_state(10.06, "excited", fading=False).squash, 4)
    self.assertEqual(d.frame_state(10.15, "excited", fading=False).squash, 3)
    self.assertEqual(d.frame_state(10.25, "idle", fading=False).squash, 0)

def test_blink_happens_within_the_window_and_lasts_120ms(self): ...
    # scan 10.0..15.0 in 10 ms steps: first "blink" at t0 with 2.5 <= t0-10 <= 5.0, blink frames span ~0.12 s

def test_four_quick_erases_show_oops_and_suppress_blink(self):
    d = AnimationDirector({}); d.appear(10.0)
    for t in (11.0, 11.2, 11.4, 11.6): d.record_key(t, "erase")
    self.assertEqual(d.frame_state(11.7, "tap-right", fading=False).eyes, "oops")
    self.assertEqual(d.frame_state(12.3, "idle", fading=False).eyes, "open")

def test_three_erases_or_slow_erases_do_not_oops(self): ...
```

- [ ] **Step 2: Run** `$PY -m unittest tests.test_cat_animation -v` — expect FAIL (module missing).
- [ ] **Step 3: Implement** `cat_animation.py` as above.
- [ ] **Step 4: Run** — expect PASS.
- [ ] **Step 5: Commit** `feat: animation director for blink, stomp, oops and pop-in`

---

### Task 5: Renderer draws the cat's FrameState

**Files:**
- Modify: `cat_artwork.py`
- Test: `tests/test_cat_artwork.py`

**Interfaces:**
- Consumes: `FrameState`, `SQUASH` from Task 4.
- Produces: `posed_svg(..., state: FrameState | None = None)`, `vector_png(..., state=None)`, `load_frame(..., state=None)`; `state.pose` must equal `name` (raise `ValueError` otherwise). `state=None` or `state.still` renders exactly as today.

Drawing:
- `eyes="blink"`: replace `#eyes` children with `M37.8 62.5 Q42 65.5 46.2 62.5` and `M73.8 62.5 Q78 65.5 82.2 62.5`, stroke `#111111`, width 2.2, no fill.
- `eyes="oops"`: replace with `M38 58.5 L45 62 L38 65.5` and `M82 58.5 L75 62 L82 65.5` (same stroke), and append a sweat drop `<path id="sweat" d="M97 38 Q101.5 45 97 48.5 Q92.5 45 97 38 Z" fill="#8fd3f4" stroke="#171717" stroke-width="1.4"/>` as the last element.
- `mouth_open`: show `mouth-excited`, hide `mouth-idle`.
- `squash != 0`: wrap every non-`defs` root child in `<g id="cat-squash" transform="translate(60 102) scale(sx sy) translate(-60 -102)">`.

- [ ] **Step 1: Write the failing tests**

```python
def test_blink_changes_only_the_eye_area(self):
    still = art.load_frame(ASSETS, "gray", "idle", 120)
    blink = art.load_frame(ASSETS, "gray", "idle", 120, state=FrameState(eyes="blink"))
    diff = ImageChops.difference(still, blink).getbbox()
    self.assertIsNotNone(diff); self.assertTrue(diff[0] >= 34 and diff[2] <= 87 and diff[1] >= 55 and diff[3] <= 70)

def test_squash_keeps_the_baseline_and_lowers_the_top(self):
    squashed = art.load_frame(ASSETS, "gray", "excited", 120, state=FrameState(pose="excited", squash=4))
    top = lambda img: img.getchannel("A").getbbox()[1]
    plain = art.load_frame(ASSETS, "gray", "excited", 120)
    self.assertGreater(top(squashed), top(plain))
    self.assertEqual(squashed.getchannel("A").getbbox()[3], plain.getchannel("A").getbbox()[3])

def test_still_state_matches_today_for_every_cat(self):
    for variant in CAT_VARIANTS:
        self.assertEqual(art.vector_png(path(variant), "tap-left", 120, state=FrameState(pose="tap-left")),
                         art.vector_png(path(variant), "tap-left", 120))

def test_mismatched_state_pose_is_rejected(self): ...
def test_oops_draws_sweat_inside_the_canvas_for_every_cat(self): ...
```

- [ ] **Step 2: Run** `$PY -m unittest tests.test_cat_artwork -v` — expect FAIL.
- [ ] **Step 3: Implement.** `state` joins the `_cached_vector_png` key (FrameState is hashable).
- [ ] **Step 4: Run** `tests.test_cat_artwork`, `tests.test_accessory_artwork` — expect PASS.
- [ ] **Step 5: Commit** `feat: render blink, oops, open mouth and squash`

---

### Task 6: Frame cache and overlay wiring

**Files:**
- Create: `overlay_frames.py`
- Modify: `cat_type.py`, `cat_settings.py`
- Test: `tests/test_overlay_frames.py` (add to `TEST_MODULES`), `tests/test_behavior.py`, `tests/test_settings.py`

**Interfaces:**
- Consumes: `AnimationDirector`, `FrameState` (Task 4); `load_frame(..., margin=True, state=...)` (Tasks 1, 5); gestures (Task 3).
- Produces:

```python
class FrameCache(Generic[T]):
    def __init__(self, render: Callable[[str, FrameState], T], capacity: int = 192) -> None
    def get(self, variant: str, state: FrameState) -> T        # renders on miss, LRU-evicts past capacity
    def warm(self, variant: str, states: Iterable[FrameState]) -> None   # queue, skips cached
    def warm_step(self) -> bool                                 # render one queued state; True if more remain
    def clear(self) -> None                                     # drops pictures and queue
    renders: int                                                # count of render calls
```

- `AppSettings.animations: bool = True`, normalized with `bool()`, saved/loaded like `launch_at_startup`.
- `CatTypeApp.director: AnimationDirector`, `CatTypeApp.animated_frames: FrameCache[ImageTk.PhotoImage]`. Still states keep using `self.frames[variant][pose]`.
- In `_show`: on a new appearance call `director.appear(now, side=..., below=...)` where `side = "right" if caret centre x <= cat centre x else "left"` and `below = cat top >= caret bottom`; then queue `animated_frames.warm(variant, director.likely_states())` and schedule `_warm_frames` via `after_idle`. Each tick: `state = director.frame_state(now, animation.frame_name(now), fading=animation.opacity(now) < 1.0)` if `settings.animations` else `FrameState(pose=animation.frame_name(now))`. `_last_rendered_frame` becomes `(variant, state)`.
- `_handle_key_activity` calls `director.record_key(happened_at, paw)`.
- `apply_settings`: on outfit or size change, `animated_frames.clear()` and `director.set_outfit(...)`; the macOS surface clears its pictures (it already does for outfits; also on size).
- macOS surface keys pictures by `(variant, state, size)` in its own `FrameCache`; `set_frame(variant, state)`.
- Linux shape rectangles cached in a `FrameCache[list[tuple[int, int, int, int]]]` keyed the same way.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_overlay_frames.py
def test_get_renders_once_and_evicts_least_recent(self):
    cache = FrameCache(lambda v, s: (v, s), capacity=2)
    a, b, c = FrameState(eyes="blink"), FrameState(squash=1), FrameState(squash=2)
    cache.get("gray", a); cache.get("gray", a); self.assertEqual(cache.renders, 1)
    cache.get("gray", b); cache.get("gray", a); cache.get("gray", c)
    cache.get("gray", b); self.assertEqual(cache.renders, 4)    # b was evicted, a survived

def test_warm_renders_one_per_step_and_then_serves_without_render(self): ...
def test_clear_drops_pictures_and_queue(self): ...
def test_alternate_variants_stay_within_capacity(self): ...   # 6 variants × 50 states, len <= capacity

# tests/test_behavior.py (uses the existing fake-app helpers in this file)
def test_tick_uses_still_frames_when_animations_are_off(self): ...
    # director mid-burst/blink, settings.animations=False => _last_rendered_frame[1] == FrameState(pose=...)
def test_outfit_change_clears_animated_frames(self): ...
def test_key_activity_reaches_the_director(self): ...
def test_fire_side_points_away_from_the_caret(self): ...   # above-right => "right", above-left => "left", below => below=True

# tests/test_settings.py
def test_animations_setting_defaults_on_and_round_trips(self): ...
```

- [ ] **Step 2: Run** `$PY -m unittest tests.test_overlay_frames tests.test_behavior tests.test_settings -v` — expect FAIL.
- [ ] **Step 3: Implement** the interfaces above. `_warm_frames` calls `warm_step()` once and re-schedules itself with `after_idle` while it returns True; cancel it in `shutdown` and `_hide(reset_anchor=True)`.
- [ ] **Step 4: Run** those modules plus `tests.test_macos_overlay_focus`, `tests.test_startup_performance` — expect PASS.
- [ ] **Step 5: Smoke check on macOS**: run the app, type; the cat blinks, Enter squashes it, four quick Backspaces show the squint and sweat drop.
- [ ] **Step 6: Commit** `feat: overlay plays director states from a bounded frame cache`

---

### Task 7: Animations switch in Settings

**Files:**
- Modify: `settings_window.py` (`__init__` vars near line 461, `_build_behavior_card`, `_settings_from_controls`, and the trace list near line 507)
- Test: `tests/test_settings_window.py`

**Interfaces:**
- Consumes: `AppSettings.animations` (Task 6).
- Produces: `SettingsWindow.animations: tk.BooleanVar`, `SettingsWindow.animations_toggle: Toggle` placed right after `enabled_toggle` with a divider, title `"Animate my cat"`, description `"Blinks, stomps, and item effects like dragon fire."`.

- [ ] **Step 1: Write the failing test** — flipping `animations_toggle.switch` saves `animations=False` through the same save path as `launch_at_startup` (follow the existing `("launch_at_startup", True, True)` parametrised test near line 2652 and add `("animations", False, False)`).
- [ ] **Step 2: Run** `$PY -m unittest tests.test_settings_window -v` — expect FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** — expect PASS.
- [ ] **Step 5: Commit** `feat: Animate my cat switch on the Behavior shelf`

---

### Task 8: Item motion — renderer support, director, and wings

**Files:**
- Modify: `cat_animation.py`, `cat_artwork.py`, `assets/accessories/{dragon,angel,golden,butterfly}-wings.svg`
- Test: `tests/test_cat_animation.py`, `tests/test_effect_artwork.py` (create; add to `TEST_MODULES`)

**Interfaces:**
- Produces:
  - SVG contract: a moving part is a `<g>` with **no** `transform` of its own and `data-motion-frames="T0;T1;…"` (one SVG transform per frame; `T0` is rest and may be empty). Optional `data-motion-visible="1 3"` shows an element only on those frames. Mirrored parts (the right wing inside its `scale(-1 1)` group) get the same attribute and mirror automatically.
  - `@dataclass(frozen=True) class MotionSpec: kind: str; frames: int`
  - `ITEM_MOTIONS: dict[str, MotionSpec]` — this task: the four wings → `MotionSpec("flap", 4)`.
  - Director `frame_state` fills `motion` with `(slot, frame)` for non-rest frames. `flap`: loop `frame = int(phase * 4)` with period 0.6 s, 0.35 s while `pose == "excited"`; the phase is continuous across the change.
  - `likely_states()` adds, per pose, each motion frame with other motions at rest.
  - Renderer: for each `(slot, frame)` in `state.motion`, inside that slot's layers (`accessory-<slot>` and `accessory-<slot>-front`) set `transform` from `data-motion-frames[frame]` and apply `data-motion-visible`.

Wing frames (rotation about the wing root at about (40, 60), left wing; builder tunes): `""; rotate(-6 40 60); rotate(-12 40 60); rotate(-6 40 60)`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_effect_artwork.py
def test_every_motion_item_declares_matching_frames(self):
    for item, spec in ITEM_MOTIONS.items():
        root = ET.parse(ASSETS / "accessories" / f"{item}.svg").getroot()
        frames = [el.get("data-motion-frames").split(";") for el in root.iter() if el.get("data-motion-frames")]
        self.assertTrue(frames, item)
        self.assertTrue(all(len(f) == spec.frames for f in frames), item)
        self.assertTrue(all(el.get("transform") is None for el in root.iter() if el.get("data-motion-frames")), item)

def test_every_motion_frame_renders_differently_and_inside_the_margin(self):
    for item, spec in ITEM_MOTIONS.items():
        slot = ACCESSORY_BY_ID[item].slot
        pictures = set()
        for variant in CAT_VARIANTS:
            for frame in range(spec.frames):
                state = FrameState(motion=((slot, frame),) if frame else ())
                img = load_frame(ASSETS, variant, "idle", 120, margin=True, state=state, **{slot: item})
                self.assertIsNone(_edge_alpha_bbox(img), (item, variant, frame))  # 1-px border stays clear
                pictures.add(img.tobytes())
        self.assertGreaterEqual(len(pictures), spec.frames)

# tests/test_cat_animation.py
def test_wings_flap_faster_when_excited(self): ...
def test_no_motion_without_a_motion_item(self): ...
```

- [ ] **Step 2: Run** `$PY -m unittest tests.test_effect_artwork tests.test_cat_animation -v` — expect FAIL.
- [ ] **Step 3: Implement** the renderer and director support, then wrap each wing's inner parts in a `data-motion-frames` group.
- [ ] **Step 4: Run** those modules plus `tests.test_accessory_artwork` — expect PASS.
- [ ] **Step 5: Look at it**: render a 4-frame strip of the dragon wings at 360 px into the scratchpad and read the PNG; wings move about the root and never detach from the body.
- [ ] **Step 6: Commit** `feat: wings flap while the cat types`

---

### Task 9: Bursts — scheduler, burst layer, and dragon fire

**Files:**
- Create: `assets/effects/dragon-wings.svg`
- Modify: `cat_animation.py`, `cat_artwork.py`, `CatType.spec`
- Test: `tests/test_cat_animation.py`, `tests/test_effect_artwork.py`, `tests/test_accessory_artwork.py` (packaging)

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class BurstSpec: trigger: str; value: float; frames: int; cooldown: float = 0.0; open_mouth: bool = False` with trigger one of `"streak"` (seconds of continuous fast typing), `"keys"` (every N gestures since `appear`), `"stomp"`, `"every"` (seconds since `appear`, repeating).
  - `ITEM_BURSTS: dict[str, BurstSpec]` — this task: `"dragon-wings": BurstSpec("streak", 1.5, 8, cooldown=8.0, open_mouth=True)`.
  - `BURST_PRIORITY = ("dragon-wings", "golden-wings", "wizard-hat", "crown", "chef-hat", "party-hat", "star-glasses", "heart-glasses", "headphones", "sunglasses")` (rarer first).
  - `TIMINGS` adds `"burst_fps": 12, "burst_wait": 1.0, "burst_gap": 2.5`. "Fast typing" = `pose == "excited"` in `frame_state`; the streak resets after 0.4 s without it.
  - Effect SVG contract: `viewBox` equal to the 120-unit margin canvas (`-36 -30 192 150`), one `<g id="frame-N">` per frame, drawn for `side="right"`, solid fills only.
  - Renderer: when `state.burst`, append `<g id="burst">` holding `frame-<burst_frame>` as the last root child (outside `cat-squash`); `side="left"` adds `transform="translate(120 0) scale(-1 1)"`; `below=True` clips the burst group to `y >= 0` with a clipPath rect. `open_mouth` bursts set `mouth_open=True` while playing.
  - `likely_states()` adds every burst frame (pose `"excited"` for `streak`, `"idle"` otherwise, motion at rest, `side`/`below` from `appear`).
  - `CatType.spec` ships `assets/effects` like `assets/accessories`.

Fire art: the flame starts at the mouth (about (64, 70)) and sweeps right past the body edge into the margin, peaking around frame 3–4: orange `#ff8a3d` outer, yellow `#ffd85d` core, outline `#7a3b1f`, solid fills.

- [ ] **Step 1: Write the failing tests**

```python
def test_fire_needs_a_streak_and_then_cools_down(self):
    d = AnimationDirector({"back": "dragon-wings"}); d.appear(10.0)
    self.assertIsNone(d.frame_state(11.0, "excited", fading=False).burst)
    states = [d.frame_state(10.0 + i * 0.05, "excited", fading=False) for i in range(60)]  # 3 s of fast typing
    fire = [s for s in states if s.burst == "dragon-wings"]
    self.assertTrue(fire and all(s.mouth_open for s in fire))
    self.assertEqual(sorted({s.burst_frame for s in fire}), list(range(8)))

def test_one_burst_at_a_time_and_waiting_bursts_expire(self): ...
def test_priority_breaks_ties_and_gap_separates_bursts(self): ...
def test_no_burst_starts_during_pop_in_or_fading(self): ...   # a started burst still finishes during the fade
def test_side_and_below_come_from_appear(self): ...

# tests/test_effect_artwork.py
def test_every_burst_has_its_frames_and_stays_in_the_margin(self): ...   # frame-0..frames-1 exist; every cat; both sides
def test_below_clips_bursts_to_the_cat_box_top(self):
    state = FrameState(pose="excited", burst="party-hat" if ... else "dragon-wings", burst_frame=4, below=True)
    # alpha in rows above g.top is zero
def test_effects_have_no_partial_opacity(self): ...   # no opacity/fill-opacity < 1 attributes

# tests/test_accessory_artwork.py
def test_packaging_includes_effect_vectors(self): ...
```

- [ ] **Step 2: Run** `$PY -m unittest tests.test_cat_animation tests.test_effect_artwork tests.test_accessory_artwork -v` — expect FAIL.
- [ ] **Step 3: Implement** the scheduler, renderer layer and fire art.
- [ ] **Step 4: Run** — expect PASS.
- [ ] **Step 5: Look at it**: render the 8 fire frames for gray and black-white at 360 px, both sides, into the scratchpad and read them. Then run the app with dragon wings on and type fast for 2 s: fire appears, no visible stutter.
- [ ] **Step 6: Commit** `feat: dragon wings breathe fire during a fast streak`

---

### Task 10: Remaining item motions

**Files:**
- Modify: `cat_animation.py`; `assets/accessories/{superhero-cape,royal-cape,adventure-cape,bell-collar,leaf-sprout,daisy-clip,sunflower-clip,fishing-rod,frog-hat}.svg`
- Test: `tests/test_cat_animation.py` (`tests/test_effect_artwork.py` covers the art through `ITEM_MOTIONS` automatically)

**Interfaces:**
- Consumes: the motion contract from Task 8.
- Produces in `ITEM_MOTIONS`:
  - capes → `MotionSpec("flutter", 3)`: frames 1, 2 alternate every 0.1 s while an `"excited"` pose was seen in the last 0.5 s, else 0.
  - `bell-collar`, `leaf-sprout`, `daisy-clip`, `sunflower-clip` → `MotionSpec("swing", 5)`: frame 0 rest, 1 = big toward the viewer's left, 2 = small left, 3 = big right, 4 = small right. A `left` tap swings left, `right`/`erase` right, `both`/`stomp`/`alternate` keep the last direction. Big for 0.1 s after the tap, small until 0.3 s, then rest.
  - `fishing-rod` → `MotionSpec("bob", 2)`: frame 1 for 0.4 s every 3.0 s from `appear`.
  - `frog-hat` → `MotionSpec("echo-blink", 2)`: frame 1 for 0.12 s starting 0.15 s after each cat blink starts (use `data-motion-visible` for the closed frog eyes).

- [ ] **Step 1: Write the failing tests** — one per kind, e.g.:

```python
def test_bell_swings_toward_the_tapping_paw_then_settles(self):
    d = AnimationDirector({"neck": "bell-collar"}); d.appear(10.0); d.record_key(11.0, "left")
    frame = lambda t: dict(d.frame_state(t, "tap-left", fading=False).motion).get("neck", 0)
    self.assertEqual([frame(11.05), frame(11.2), frame(11.4)], [1, 2, 0])
    d.record_key(12.0, "erase"); self.assertEqual(frame(12.05), 3)
```

- [ ] **Step 2: Run** `$PY -m unittest tests.test_cat_animation tests.test_effect_artwork -v` — expect FAIL.
- [ ] **Step 3: Implement** the kinds and annotate each SVG's moving part (the bell and its loop, the clip flower, the cape's lower hem, the bobber, the frog's eyes).
- [ ] **Step 4: Run** — expect PASS, plus `tests.test_accessory_artwork`.
- [ ] **Step 5: Look at it**: render each item's frames at 360 px into the scratchpad and read them; parts stay attached, and the capes' fitted parts still follow the body clip.
- [ ] **Step 6: Commit** `feat: capes flutter, bells and clips swing, rod bobs, frog blinks`

---

### Task 11: Remaining bursts

**Files:**
- Create: `assets/effects/{party-hat,wizard-hat,headphones,crown,sunglasses,star-glasses,golden-wings,heart-glasses,chef-hat}.svg`
- Modify: `cat_animation.py`
- Test: `tests/test_cat_animation.py` (art is covered through `ITEM_BURSTS` by Task 9's tests)

**Interfaces:**
- Produces in `ITEM_BURSTS`:
  - `party-hat`: `BurstSpec("keys", 100, 8)` — confetti from the hat tip (about (61, 9)) up and out into the top margin.
  - `wizard-hat`: `BurstSpec("stomp", 0, 6)` — sparkles around the hat.
  - `headphones`: `BurstSpec("every", 4.0, 8)` — one or two notes rising from an ear cup into the top margin.
  - `crown`, `sunglasses`, `star-glasses`: `BurstSpec("every", 5.0, 5)` — a four-point glint on the item.
  - `golden-wings`: `BurstSpec("every", 5.0, 5)` — glint on a wing tip.
  - `heart-glasses`: `BurstSpec("keys", 50, 8)` — two or three hearts popping up.
  - `chef-hat`: `BurstSpec("every", 6.0, 8)` — a small steam puff (solid pale shapes) above the hat.

- [ ] **Step 1: Write the failing tests** — triggers per kind, e.g.:

```python
def test_party_hat_confetti_on_every_hundredth_gesture(self):
    d = AnimationDirector({"hat": "party-hat"}); d.appear(10.0)
    for i in range(99): d.record_key(10.2 + i * 0.1, "left")
    self.assertIsNone(d.frame_state(20.0, "idle", fading=False).burst)
    d.record_key(20.05, "left")
    self.assertEqual(d.frame_state(20.1, "tap-left", fading=False).burst, "party-hat")

def test_wizard_sparkles_on_stomp(self): ...
def test_periodic_glint_respects_the_gap_with_other_bursts(self): ...
```

- [ ] **Step 2: Run** `$PY -m unittest tests.test_cat_animation tests.test_effect_artwork -v` — expect FAIL.
- [ ] **Step 3: Implement** the table entries and draw the effect files.
- [ ] **Step 4: Run** — expect PASS.
- [ ] **Step 5: Look at it**: render each burst's frames for one light and one dark cat at 360 px into the scratchpad and read them.
- [ ] **Step 6: Commit** `feat: confetti, sparkles, notes, glints, hearts and steam`

---

### Task 12: Full check

- [ ] **Step 1:** `$PY scripts/run_ci_tests.py` — expect the same result as the baseline taken before Task 1, plus the new tests passing.
- [ ] **Step 2:** Run the app on macOS with three outfits: dragon wings + party hat + headphones; royal cape + crown + bell collar; no accessories. Type normally, fast, Enter, Backspace×5, and with the cat placed below-left. Confirm: the cat sits where it did before, effects never cover the line being typed, and only one burst plays at a time.
- [ ] **Step 3:** Turn "Animate my cat" off; the overlay shows only the four poses.
- [ ] **Step 4:** Mark the spec `Status: approved by Peter, 2026-12-06.` and commit.
