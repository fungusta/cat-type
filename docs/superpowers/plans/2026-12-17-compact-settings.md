# Compact Settings Window Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Shrink the settings window to 720×600 with a Handy-style layout (section headings, white row panels, label-left/control-right) in which Settings, Metrics and Wardrobe each fit without scrolling. Achievements is removed, and Wardrobe becomes per-slot item carousels.

**Architecture:** Restyle in place. `settings_window.py` gets small builders (`_section`, `_row`) and an `InfoTip` tooltip, replacing the card builders for each page. Every existing Tk variable, callback and save path is kept. `wardrobe_view.py` swaps its tray, filter and grid layout for one `ItemCarousel` per slot, and its tiles draw item-only art produced by a new `cat_artwork.item_art`.

**Tech Stack:** Python 3.11+, Tkinter, Pillow, resvg_py, unittest (run through `scripts/run_ci_tests.py`).

**Spec:** `docs/superpowers/specs/2026-12-17-compact-settings-design.md`. The wireframe it references is `.superpowers/compact-settings-wireframe.html`. Open it in a browser and keep it beside you.

## Global Constraints

- The default window size is **720×600**, as the Tk client size. The minimum is **640×480**. The fit-to-screen logic still shrinks the window on small displays.
- Settings, Metrics and Wardrobe must each fit at 720×600 with **no scrolling** at 100% scaling. Scrolling is only a fallback when the window is shorter.
- **No title row** on any page.
- **No save-state display anywhere:**
  - no save pill or "Saving…"/"Saved!" text
  - no "Changes save automatically"
  - no save Retry
- **No Close button.** The window's ✕ closes it.
- **The nav has three entries: Settings, Metrics, Wardrobe.** Achievements is removed from the window. `achievements.py` (tracking and unlock rules) stays untouched.
- Cat Type's palette and fonts stay as they are in `SettingsWindow` (`BACKGROUND`, `CARD`, `INK`, `MUTED`, `ACCENT`, `ACCENT_DARK`, `BORDER`, `self.fonts[...]`).
- All work happens in a new worktree. **Never touch the uncommitted changes in the main checkout** (the loader and fade-in work on `advert-workday`).
- Copy that must match exactly:
  - "Your cat needs this to notice your typing."
  - "Waiting for Cat Type to be switched on in System Settings."
  - "Set Up…"
  - "Show Setup Steps"
  - "On"
  - "Check for updates"
  - "Mix it up"
  - Section headings: "COMPANION", "APPEARANCE", "TIMING", "KEYSTROKES", "ACTIVITY", "HATS", "GLASSES", "NECKWEAR", "BACK", "EARS"

## Review Focus

1. **A carousel page ends after the worn item is paged away.** Paging must not change the outfit, and the ✓ must still be right when the user pages back. A test for this is in Task 6.
2. **The Input Monitoring state changes while the window is open.** If `set_input_monitoring_status(True)` arrives later, the row must swap to the "On" badge with no button and no hint. A test for this is in Task 4.
3. **A slot has 5 or fewer items.** Both arrows are dimmed and the page indicator reads "1 / 1". A test for this is in Task 6.
4. **An item's SVG reaches outside the cat's 120×120 viewBox** (wings, tall hats). Its art must not be cropped. A test for this is in Task 1.
5. **A save fails.** With the Retry and save pill gone, a failure must still be logged (stderr) and must not raise into Tk. A test for this is in Task 2.

---

### Task 1: Item-only artwork

**Files:**
- Modify: `cat_artwork.py` (add a function after `load_frame`)
- Test: `tests/test_accessory_artwork.py`

**Interfaces:**
- Produces: `item_art(assets_root: Path, item_id: str, size: int) -> Image.Image`. This returns a `size×size` RGBA image of the item alone, trimmed to its painted bounds, scaled to fit while keeping its aspect ratio, and centred.

- [ ] **Step 1: Create the worktree and record a baseline**

```bash
git worktree add .worktrees/compact-settings -b feat/compact-settings HEAD
cp docs/superpowers/specs/2026-12-17-compact-settings-design.md .worktrees/compact-settings/docs/superpowers/specs/
cp docs/superpowers/plans/2026-12-17-compact-settings.md .worktrees/compact-settings/docs/superpowers/plans/
mkdir -p .worktrees/compact-settings/.superpowers && cp .superpowers/compact-settings-wireframe.html .worktrees/compact-settings/.superpowers/
cd .worktrees/compact-settings
git add docs/superpowers/specs/2026-12-17-compact-settings-design.md docs/superpowers/plans/2026-12-17-compact-settings.md
git commit -m "docs: compact settings design and plan"
python scripts/run_ci_tests.py
```
The spec, plan and wireframe were written in the main checkout, which has unrelated uncommitted work, so they are copied across and committed only on the new branch.
Expected: the same pass/fail set as `main`. Note any tests that already fail and leave them alone.

- [ ] **Step 2: Write failing tests**

```python
class ItemArtTests(unittest.TestCase):
    def test_every_item_renders_whole_and_fills_the_tile(self):
        for item in ACCESSORIES:
            with self.subTest(item=item.id):
                image = art.item_art(ASSETS, item.id, 64)
                self.assertEqual(image.size, (64, 64))
                left, top, right, bottom = image.getbbox()
                # Fills the tile along its longer side (within 2px of padding)...
                self.assertGreaterEqual(max(right - left, bottom - top), 60)
                # ...and the trimmed art keeps its proportions, so nothing was cut off.
                source = art.item_art(ASSETS, item.id, 256)
                sl, st, sr, sb = source.getbbox()
                self.assertAlmostEqual((right - left) / (bottom - top),
                                       (sr - sl) / (sb - st), delta=0.12)

    def test_item_art_has_no_cat(self):
        cat = art.load_frame(ASSETS, "white", "idle", 64)
        item = art.item_art(ASSETS, "beanie", 64)
        self.assertNotEqual(cat.tobytes(), item.tobytes())
        self.assertLess(sum(1 for a in item.getchannel("A").getdata() if a) ,
                        sum(1 for a in cat.getchannel("A").getdata() if a))

    def test_unknown_item_raises(self):
        with self.assertRaises(ValueError):
            art.item_art(ASSETS, "not-an-item", 64)
```

- [ ] **Step 3: Run the tests and confirm they fail**

Run: `python -m unittest tests.test_accessory_artwork.ItemArtTests -v`
Expected: FAIL with `AttributeError: module 'cat_artwork' has no attribute 'item_art'`

- [ ] **Step 4: Implement `item_art`**

- Read `assets/accessories/<id>.svg`. Raise `ValueError` if `item_id` is not in `ACCESSORY_BY_ID`.
- Ignore the `data-clip-to-body` and `data-render-layer` markers.
- Widen the root `viewBox` by 60 units on every side so nothing outside 0–120 is clipped.
- Render with `resvg_py.svg_to_bytes` at 4× `size`, then trim with `getbbox()`.
- Fit the result into `size - 4` with `Image.thumbnail`/`resize` (LANCZOS), keeping proportions, and paste it centred onto a transparent `size×size` canvas.
- Cache the PNG bytes with `@lru_cache(maxsize=128)` on `(svg path, size)`, as `_cached_vector_png` does.

- [ ] **Step 5: Run the tests and confirm they pass**

Run: `python -m unittest tests.test_accessory_artwork -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add cat_artwork.py tests/test_accessory_artwork.py
git commit -m "feat(wardrobe): render accessories alone, trimmed and fitted"
```

---

### Task 2: Window shell (size, footer, no title rows, no save display)

**Files:**
- Modify: `settings_window.py`:
  - the class constants (around line 353)
  - the page-heading build (around lines 980–1047)
  - `_build_footer` (around 3329)
  - `_retry_save` and `_set_retry_visible`
  - the save-status refresh (around 3920–3945)
  - `_reflow_page_heading` and `_refresh_page_heading_actions`
  - `_build_updates_card` (delete it)
- Test: `tests/test_settings_window.py`

**Interfaces:**
- Produces:
  - `SettingsWindow.footer_update_link: RoundedAction`, a link-styled button whose text is either "Check for updates" or the current update status.
  - `SettingsWindow.footer_version_label: tk.Label` with the text `"· v{APP_VERSION}"`, plus `" · Beta"` when `IS_BETA_BUILD`.
  - `SettingsWindow.footer_release_link: RoundedAction`, packed only when an update offers a release.
  - `set_update_status(text, checking=False)` keeps its signature and now drives the footer.

- [ ] **Step 1: Write failing tests** (in a new `CompactShellTests(unittest.TestCase)` that uses `settle_settings_window`)

```python
def test_default_size_is_compact(self):
    self.assertEqual((SettingsWindow.PREFERRED_WIDTH, SettingsWindow.PREFERRED_HEIGHT), (720, 600))
    self.assertEqual((SettingsWindow.MIN_WIDTH, SettingsWindow.MIN_HEIGHT), (640, 480))

def test_no_title_row_close_button_or_save_display(self):
    view = SettingsWindow(self.root, AppSettings(), Mock()); settle_settings_window(view)
    for name in ("page_heading", "save_status_label", "retry_button", "close_button",
                 "update_status_label", "check_for_updates_button"):
        self.assertFalse(hasattr(view, name), name)

def test_footer_shows_update_link_and_version(self):
    view = SettingsWindow(self.root, AppSettings(), Mock(), on_check_for_updates=Mock())
    settle_settings_window(view)
    self.assertEqual(view.footer_update_link.cget("text"), "Check for updates")
    self.assertIn(f"v{APP_VERSION}", view.footer_version_label.cget("text"))
    view.set_update_status("Checking…", checking=True)
    self.assertEqual(view.footer_update_link.cget("text"), "Checking…")

def test_failed_save_is_logged_not_shown(self):
    store = Mock(); store.save.side_effect = OSError("disk full")
    view = SettingsWindow(self.root, AppSettings(), store); settle_settings_window(view)
    with patch("sys.stderr") as err:
        view.enabled.set(not view.enabled.get()); self.root.update()
    self.assertTrue(err.write.called)
```

Before running these, match the constructor keyword names (`on_check_for_updates` and so on) to the real `SettingsWindow.__init__`.

- [ ] **Step 2: Run the tests and confirm they fail**

Run: `python -m unittest tests.test_settings_window.CompactShellTests -v`
Expected: FAIL (sizes are 920×800 and the attributes still exist)

- [ ] **Step 3: Make the changes**

- Set the constants to `PREFERRED_WIDTH=720`, `PREFERRED_HEIGHT=600`, `MIN_WIDTH=640` and `MIN_HEIGHT=480`.
- Delete the page heading frame and everything on it: the heading label, the actions frame, `save_status_surface`/`save_status_label`, and `_reflow_page_heading`. Move "Mix it up" out of the heading; Task 6 gives it a new home.
- Keep the `save_status` StringVar and the logic that sets it, so the save flow stays the same, but nothing displays it.
- When a save fails, write one line to `sys.stderr`.
- Rebuild `_build_footer` as a right-aligned row holding `footer_update_link`, `footer_version_label` and `footer_release_link`.
- Delete Retry, Close and `_build_updates_card`, and rewire `set_update_status` to the footer.

- [ ] **Step 4: Run the whole `test_settings_window` module**

Run: `python -m unittest tests.test_settings_window -v`
Expected:
- The new tests pass.
- Tests that assert on removed UI (heading, save pill, Retry, Close, Updates card) fail. **Delete only those.**
- Tests that assert on behaviour still present get their selectors updated.

- [ ] **Step 5: Commit**

```bash
git add settings_window.py tests/test_settings_window.py
git commit -m "feat(settings): 720x600 shell, footer updates, drop title rows and save display"
```

---

### Task 3: Side rail (short stage, three-entry nav, Achievements removed)

**Files:**
- Modify: `settings_window.py`:
  - `_build_page_switcher` (around 1350)
  - `_page_factories`
  - `_create_achievements_page` (delete it)
  - `_show_achievement` (delete it)
  - `ACHIEVEMENTS_BADGE` and the badge code
  - `update_achievements`
  - the `from achievements_view import AchievementsView` import
- Modify: `cat_type.py`:
  - lines around 2588 and 2660: the tray suffix becomes `" · New item"`, and opening settings while there are unseen unlocks opens the Wardrobe page
  - line 3034: drop the call to `update_achievements` if it is removed, or keep it as a pass-through to the wardrobe
- Modify: `scripts/run_ci_tests.py`: remove `tests.test_achievements_layout` if that test module only covers `achievements_view`
- Test: `tests/test_settings_window.py` and `tests/test_behavior.py` (tray text)

**Interfaces:**
- Consumes: none.
- Produces:
  - `SettingsWindow.PAGE_LABELS = ("Settings", "Metrics", "Wardrobe")`
  - `SettingsWindow.RAIL_WIDTH = 176`
  - `SettingsWindow.RAIL_STAGE_HEIGHT = 96`
  - `SettingsWindow.rail_preview: tk.Canvas` sized `(RAIL_WIDTH - 24) × RAIL_STAGE_HEIGHT`
  - `SettingsWindow.show_page(label: str) -> None`, the public form of setting `active_page` and calling `_switch_page`
  - `update_unlocks(unlocked, newly_unlocked)` on `SettingsWindow`, which forwards to the wardrobe. This replaces `update_achievements`; update the caller in `cat_type.py`.

- [ ] **Step 1: Write failing tests**

```python
def test_nav_has_three_pages(self):
    view = SettingsWindow(self.root, AppSettings(), Mock()); settle_settings_window(view)
    self.assertEqual(tuple(view.page_buttons), ("Settings", "Metrics", "Wardrobe"))
    self.assertFalse(hasattr(view, "achievements"))

def test_rail_stage_is_short_and_wide(self):
    view = SettingsWindow(self.root, AppSettings(), Mock()); settle_settings_window(view)
    self.assertEqual(int(view.rail_preview.cget("height")), SettingsWindow.RAIL_STAGE_HEIGHT)
    self.assertGreater(int(view.rail_preview.cget("width")), SettingsWindow.RAIL_STAGE_HEIGHT)
```
Add one more test to `tests/test_behavior.py`: with `_unseen_achievements` non-empty, the tray label is `"Settings… · New item"`.

- [ ] **Step 2: Run the tests and confirm they fail**
- [ ] **Step 3: Implement**

- Draw the nav rows as full-width `RoundedChoice`s with a leading icon glyph: ⚙ Settings, 📈 Metrics, 👕 Wardrobe. If emoji don't render on a platform, fall back to plain text.
- The selected row is filled with `ACCENT`.
- Delete the rail's square-stage sizing (`_rail_stage_max`, `_rail_stage_min` and the shrink logic) along with the stage.

- [ ] **Step 4: Run `python scripts/run_ci_tests.py`, then fix or delete tests that cover the removed page**
- [ ] **Step 5: Commit**: `feat(settings): three-page rail with short cat stage; remove Achievements page`

---

### Task 4: Settings page (sections, rows, tooltips, Input Monitoring)

**Files:**
- Modify: `settings_window.py`:
  - add `InfoTip`, `_section` and `_row`
  - replace `_build_appearance_card`, `_build_behavior_card`, `_build_companion_card`, `_build_size_card` and `_build_timing_card`, and the `_shelf_builders` list, with `_build_settings_sections`
  - add the Input Monitoring row
  - remove `_toggle_privacy_details`
- Test: `tests/test_settings_window.py`

**Interfaces:**
- Produces:
  - `class InfoTip(tk.Label)`, built as `InfoTip(parent, text: str, *, palette: dict, font)`. It draws an ⓘ and shows a borderless `Toplevel` holding `text` 400 ms after `<Enter>`, then hides it on `<Leave>`. `InfoTip.text` is the tooltip string.
  - `SettingsWindow._section(parent: tk.Misc, title: str) -> tk.Frame`. This packs an uppercase muted heading and a white rounded panel, and returns the panel's content frame.
  - `SettingsWindow._row(panel: tk.Frame, label: str, tip: str | None = None) -> tk.Frame`. This packs a row with a fixed 44px (scaled) height and a top divider (except on the first row), and returns the right-aligned control frame.
  - `SettingsWindow.settings_section_titles: list[str]`
  - `SettingsWindow.cat_style_menu`, the dropdown bound to `self.cat_style`
  - `SettingsWindow.input_monitoring_button`, `input_monitoring_badge` and `input_monitoring_hint`

- [ ] **Step 1: Write failing tests**

```python
def test_settings_sections_and_rows(self):
    view = SettingsWindow(self.root, AppSettings(), Mock()); settle_settings_window(view)
    self.assertEqual(view.settings_section_titles, ["COMPANION", "APPEARANCE", "TIMING"])
    self.assertFalse(hasattr(view, "cat_style_buttons"))
    view.cat_style_menu.set("Ginger tabby"); self.root.update()
    self.assertEqual(view.cat_style.get(), "Ginger tabby")

@unittest.skipUnless(sys.platform == "darwin", "macOS only")  # also run with _requires_input_monitoring patched True
def test_input_monitoring_row_states(self):
    view = self._view_requiring_input_monitoring()
    view.set_input_monitoring_status(False)
    self.assertEqual(view.input_monitoring_button.cget("text"), "Set Up…")
    self.assertEqual(view.input_monitoring_hint.cget("text"), "Your cat needs this to notice your typing.")
    view.set_input_monitoring_status(False, request_attempted=True)
    self.assertEqual(view.input_monitoring_button.cget("text"), "Show Setup Steps")
    view.set_input_monitoring_status(True); self.root.update()
    self.assertFalse(view.input_monitoring_button.winfo_ismapped())
    self.assertFalse(view.input_monitoring_hint.winfo_ismapped())
    self.assertTrue(view.input_monitoring_badge.winfo_ismapped())
    self.assertEqual(view.input_monitoring_badge.cget("text"), "On")

def test_rows_carry_their_descriptions_as_tooltips(self):
    view = SettingsWindow(self.root, AppSettings(), Mock()); settle_settings_window(view)
    tips = [w.text for w in view.columns.winfo_children() if isinstance(w, InfoTip)]  # walk recursively
    self.assertIn("Blinks, stomps, and item effects like dragon fire.", tips)
```
`_view_requiring_input_monitoring` patches whatever sets `_requires_input_monitoring` to `True`, so the test also runs on Windows. With that patch in place, drop the `skipUnless`.

- [ ] **Step 2: Run the tests and confirm they fail**
- [ ] **Step 3: Implement**

- Fill the rows in the order the spec's table gives.
- Each row's tooltip is the description text it has today. "Show my cat while I type" gets "Keep the companion visible as you work."
- The Input Monitoring row's tooltip is the full Privacy text from today's `privacy_explanation`.
- The Cat style dropdown lists `"Mix it up"` followed by `CAT_STYLE_LABELS`. Changing it calls the same handler the style buttons call today, which updates the rail cat.
- Favorite spot keeps its current control, restyled to 190px.
- Sliders reuse `CatScale` at 150px, with the value label to their right.
- Remove the keystroke counter from Settings. Metrics keeps its own.

- [ ] **Step 4: Run `python -m unittest tests.test_settings_window -v` and update or delete the old card tests**
- [ ] **Step 5: Commit**: `feat(settings): Handy-style sections with tooltips and Input Monitoring row`

---

### Task 5: Metrics page

**Files:**
- Modify: `settings_window.py`:
  - `_build_metrics_page` (around 1905)
  - `_build_metrics_controls` (around 2014)
  - `_reflow_metrics_navigation` (around 2217)
- Test: `tests/test_settings_window.py`

**Interfaces:**
- Consumes: `_section` from Task 4.
- Produces: `metrics_section_titles == ["KEYSTROKES", "ACTIVITY"]` and `metrics_stat_labels: dict[str, tk.Label]` with keys `"Today"`, `"Last 7 days"` and `"All time"`.
  - The range, view and period navigation widgets share one row frame: `metrics_toolbar`.
  - The Previous and Next buttons become ‹ and › glyph buttons. They keep `_navigate_metrics_period` and their disabled states.

- [ ] **Step 1: Write failing tests**

```python
def test_metrics_layout(self):
    view = SettingsWindow(self.root, AppSettings(), Mock()); view.show_page("Metrics"); settle_settings_window(view)
    self.assertEqual(view.metrics_section_titles, ["KEYSTROKES", "ACTIVITY"])
    self.assertEqual(set(view.metrics_stat_labels), {"Today", "Last 7 days", "All time"})
    rows = {w.winfo_y() for w in view.metrics_toolbar.winfo_children() if w.winfo_ismapped()}
    self.assertEqual(len({y // 10 for y in rows}), 1)  # one row
```

- [ ] **Step 2: Run and confirm it fails** · **Step 3: Implement.** Delete `_reflow_metrics_navigation`'s wrap-to-two-rows logic. · **Step 4: Run the module and confirm it passes** · **Step 5: Commit**: `feat(metrics): one stats strip and a one-row activity toolbar`

---

### Task 6: Wardrobe carousels and the Mix it up pill

**Files:**
- Modify: `wardrobe_view.py`:
  - delete the tray, filter bar, notice, `none_tiles`, `_choose_none`, `_flow_filters`, `_apply_filter`, `_layout_tiles` and `_bind_heading_layout`
  - add `ItemCarousel`
  - change `_activate_item` and `_thumbnail`
- Modify: `settings_window.py`:
  - `_create_wardrobe_page`
  - the rail: add `mix_it_up_pill`
  - `_refresh_page_heading_actions` (delete it)
- Test: `tests/test_wardrobe.py`, `tests/test_wardrobe_integration.py`

**Interfaces:**
- Consumes:
  - `item_art(assets_root, item_id, size)` from Task 1
  - `SettingsWindow.rail_preview` and `show_page` from Task 3
- Produces:
  - `WardrobeView.SECTION_TITLES = {"hat": "HATS", "glasses": "GLASSES", "neck": "NECKWEAR", "back": "BACK", "ears": "EARS"}`
  - `WardrobeView.carousels: dict[str, ItemCarousel]`
  - `class ItemCarousel(tk.Frame)` with:
    - `PAGE_SIZE = 5`
    - `page: int`, zero-based
    - `page_count: int`, at least 1
    - `next_page()` and `previous_page()`, which do nothing at either end
    - `prev_button` and `next_button`, disabled at the ends
    - `indicator: tk.StringVar`, `"{page+1} / {page_count}"`
    - `visible_ids() -> tuple[str, ...]`
  - `AccessoryTile.THUMBNAIL` drops to about 36px. Tiles are about 86 wide and about 64 tall: art plus a one-line name.
  - `AccessoryTile` gets a hover tooltip:
    - locked: `"{target:,} keystrokes · {value:,} / {target:,}"`, or `"Secret"` for hidden items
    - unlocked: `"Click to wear"`
    - worn: `"Click to take off"`
  - `SettingsWindow.mix_it_up_pill`, a small pill placed at the rail stage's bottom-right with `place()`. It shows only when `active_page == "Wardrobe"` and calls `wardrobe.mix_it_up`. Keep it self-contained (one builder plus one show/hide call in `_switch_page`) so it can be deleted cleanly.

- [ ] **Step 1: Write failing tests** (`tests/test_wardrobe.py`)

```python
def test_clicking_worn_item_takes_it_off(self):
    view = self._view(unlocked={"crown"}, hat="crown")
    view.tiles["crown"].invoke()
    self.assertEqual(view.slots["hat"].get(), "none")
    self.on_change.assert_called_once()

def test_clicking_unlocked_item_wears_it(self):
    view = self._view(unlocked={"crown", "beanie"}, hat="crown")
    view.tiles["beanie"].invoke()
    self.assertEqual(view.slots["hat"].get(), "beanie")

def test_clicking_locked_item_changes_nothing(self):
    view = self._view(unlocked=set(), hat="none")
    view.tiles["crown"].invoke()
    self.assertEqual(view.slots["hat"].get(), "none")

def test_no_none_tiles_or_filters(self):
    view = self._view(unlocked=set())
    self.assertFalse(hasattr(view, "none_tiles")); self.assertFalse(hasattr(view, "filter_buttons"))

def test_one_carousel_per_slot_with_five_per_page(self):
    view = self._view(unlocked=set())
    self.assertEqual(list(view.carousels), list(ACCESSORY_SLOTS))
    for slot, carousel in view.carousels.items():
        self.assertLessEqual(len(carousel.visible_ids()), ItemCarousel.PAGE_SIZE)
        self.assertEqual(carousel.indicator.get(), f"1 / {carousel.page_count}")
        self.assertEqual(str(carousel.prev_button.cget("state")), "disabled")

def test_paging_keeps_outfit_and_worn_mark(self):          # Review Focus 1
    view = self._view(unlocked={"crown"}, hat="crown")
    carousel = view.carousels["hat"]
    while carousel.page < carousel.page_count - 1: carousel.next_page()
    while carousel.page > 0: carousel.previous_page()
    self.assertEqual(view.slots["hat"].get(), "crown")
    self.assertEqual(view.tiles["crown"].state, "equipped")

def test_short_slot_has_single_page(self):                  # Review Focus 3
    carousel = self._carousel_with(n_items=3)
    self.assertEqual(carousel.indicator.get(), "1 / 1")
    self.assertEqual(str(carousel.next_button.cget("state")), "disabled")

def test_tiles_use_item_only_art(self):
    with patch("wardrobe_view.item_art", wraps=item_art) as spy:
        self._view(unlocked=set())
    self.assertTrue(spy.called)
```
In `tests/test_wardrobe_integration.py`, add a test that the Mix it up pill is mapped on Wardrobe and unmapped on Settings, and that clicking it calls `mix_it_up`.

- [ ] **Step 2: Run and confirm the tests fail**

Run: `python -m unittest tests.test_wardrobe tests.test_wardrobe_integration -v`

- [ ] **Step 3: Implement**

- Change `_activate_item`:
  - Locked item: end the try-on and return. It no longer navigates anywhere.
  - Worn item: set the slot to `"none"` and call `_choose()`.
  - Any other unlocked item: wear it, then call `_choose()`.
- Remove the `on_achievement` parameter and update its caller.
- `_thumbnail(slot, item_id)` returns `item_art(self.assets_root, item_id, AccessoryTile.THUMBNAIL)`.
- Hover try-on on the rail cat stays as it is.
- The section heading is `SECTION_TITLES[slot]`, with `carousel.indicator` right-aligned on the same line.
- When `update_unlocks` makes new items visible, rebuild that slot's pages and keep the current page clamped to range.

- [ ] **Step 4: Run `python scripts/run_ci_tests.py`.** Delete tests that only cover the tray, filters, None tiles or "View achievement" navigation.
- [ ] **Step 5: Commit**: `feat(wardrobe): per-slot item carousels, click-to-unequip, Mix it up pill`

---

### Task 7: No-scroll fit check and visual check

**Files:**
- Test: `tests/test_settings_window.py`
- Create: `.superpowers/compact-settings-preview.py`, a throwaway script that screenshots each page (copy the pattern from `.superpowers/settings-preview.py`)

**Interfaces:** consumes `show_page` and `PAGE_LABELS`.

- [ ] **Step 1: Write the test**

```python
def test_every_page_fits_without_scrolling_at_default_size(self):
    view = SettingsWindow(self.root, AppSettings(), Mock()); settle_settings_window(view)
    for page in SettingsWindow.PAGE_LABELS:
        with self.subTest(page=page):
            view.show_page(page); settle_settings_window(view)
            bbox = view.scroll_canvas.bbox("all")
            self.assertLessEqual(bbox[3] - bbox[1], view.scroll_canvas.winfo_height() + 1)
```

- [ ] **Step 2: Run it.** If it fails, tighten paddings to the wireframe's proportions. Never fix a failure by enlarging the window.
- [ ] **Step 3: Run `python scripts/run_ci_tests.py`.** Expected: all tests pass apart from the baseline failures recorded in Task 1.
- [ ] **Step 4: Run the preview script, screenshot all three pages, and compare them side by side with the wireframe.** Send the screenshots to the user.
- [ ] **Step 5: Commit**: `test(settings): every page fits at 720x600`
