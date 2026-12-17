# Compact settings window: design

Date: 2026-12-17
Wireframe (approved through several rounds): `.superpowers/compact-settings-wireframe.html`

## Intent

At 920×800 the settings window feels big and cluttered, and pages scroll more than they need to.
The user wants it to look like Handy's settings: a small window where everything can be seen at a
glance, and a cleaner look overall. Along the way the user simplified the app: the Achievements page
goes, and Wardrobe becomes a compact set of item carousels.

## Goals

- The window opens at **720×600** (Tk client size, as passed to `geometry()`), down from 920×800.
  The fit-to-screen logic still shrinks it on small displays.
- **Every page fits at 720×600 with no scrolling:** Settings, Metrics and Wardrobe.
- The layout follows Handy:
  - small uppercase section headings in muted text
  - one white rounded panel per section
  - one setting per row, label on the left, control on the right
  - thin dividers between rows
- Cat Type's own colours and fonts stay.
- **No page has a title row.**
- **No save-state display anywhere:**
  - no "Changes save automatically"
  - no "Saving…" or "Saved!" pill
  - no save Retry

## Non-goals

- Changing what any setting does, its range, or how it is saved.
- Changing how achievements are earned. They still unlock wardrobe items. Only their page goes.

## Anti-goals

- Hiding a setting the user has today, or putting one behind an extra click. The only text moved
  behind a hover is descriptions.
- Wardrobe thumbnails that crop an item. Every item must be drawn whole.
- Re-introducing content-measuring window fitting for these pages. Rows and carousels have fixed
  heights.

## Window shell

- **Side column, 176px wide:**
  - A short, wide cat stage, 96px tall and the full width of the rail. It shows the current cat and
    outfit, and acts as the live preview for style changes and wardrobe hovers.
  - Below the stage, the nav has three full-width rows with icons: **Settings, Metrics, Wardrobe**.
    The selected row is filled with the accent colour.
- **Footer, full width, right-aligned only:** "Check for updates · v<version>" (plus "· Beta" on beta
  builds).
  - "Check for updates" is a link-style button.
  - While a status applies ("Checking…", "Up to date", "Update ready" and so on), it replaces the
    link text.
  - "Open release page" appears as a footer link only when the status offers a release.
- **Removed:**
  - the Close button (the window's own ✕ closes it)
  - the footer save text and Retry
  - the page heading row, along with its save pill and actions area
- The window stays resizable, with a minimum of 640×480. If a page is taller than the window, the
  main column scrolls as a fallback only.

## Settings page

| Section    | Row                                 | Control                         |
|------------|-------------------------------------|---------------------------------|
| COMPANION  | Show my cat while I type            | toggle                          |
|            | Animate my cat                      | toggle                          |
|            | Start Cat Type when I sign in       | toggle                          |
|            | Input Monitoring (**macOS only**)   | see below                       |
| APPEARANCE | Cat style                           | dropdown (Mix it up + 6 styles) |
|            | Favorite spot                       | dropdown (4 placements)         |
|            | Cat size                            | slider + value                  |
| TIMING     | Hang around                         | slider + value                  |
|            | Soft fade                           | slider + value                  |

- Each row's description moves into a tooltip on an ⓘ icon next to the label.
- **Input Monitoring row:**
  - **When it's off:** a one-line hint under the label and an accent "Set Up…" button. The hint is
    "Your cat needs this to notice your typing." before any attempt, and "Switch on Cat Type in
    System Settings." after one. The hint never wraps, so the row stays the same height. After one attempt the button reads
    "Show Setup Steps".
  - **When it's on:** only a green "On" badge, with no button and no hint line.
  - The ⓘ tooltip holds the full Privacy text that "Privacy details" shows today. The Privacy details
    toggle button goes away.
- **Cat style:** the large preview and the style buttons become one dropdown. The side-column cat is
  the preview.
- The All-time keystrokes counter is removed from Settings; it lives on Metrics.
- The Updates card is removed and moves to the footer.

## Metrics page

- **KEYSTROKES:** one panel holding the Today, Last 7 days and All time stats side by side, split by
  thin dividers. It replaces the three separate stat cards.
- **ACTIVITY:** one panel.
  - The top row holds the Range segmented control (1d / 7d / 30d), the View segmented control
    (Line / Columns), and period navigation (‹ date range ›) on the right.
  - The chart sits below that row. The hover tooltip and the empty state ("Start typing to see your
    daily rhythm") stay.

## Wardrobe page

- There is no "Your outfit" panel. The side-column cat shows the outfit, and hovering a tile tries the
  item on there, as it does today.
- One section per slot, in this order: **HATS, GLASSES, NECKWEAR, BACK, EARS**. Each is a single
  **carousel row**:
  - ‹ and › arrows, with 5 tiles visible at a time.
  - Arrows are dimmed at either end. The page indicator ("1 / 3") sits right-aligned on the section
    heading.
- **Tiles show the item alone, not on a cat:**
  - Render the item's own SVG (`assets/accessories/<id>.svg`) without the body clip.
  - Trim the transparent margins to the item's bounding box.
  - Scale it to fit the tile's art area, keeping its proportions.
  - The whole item must be visible: nothing cropped by the cat or by the tile.
- **Tile states:**
  - **Locked:** greyed art and a 🔒 mark. The tooltip shows the unlock requirement and progress
    (e.g. "10,000 keystrokes · 3,100 / 10,000"). Secret items show "Secret".
  - **Unlocked:** white tile. Clicking it wears the item, replacing whatever was in that slot.
  - **Worn:** accent border and a ✓ mark. **Clicking it takes the item off** (the slot becomes "none").
- There are no "None" buttons.
- **Mix it up (experiment):** a small 🎲 "Mix it up" pill overlaid on the bottom-right of the
  side-column cat. It shows on the Wardrobe page only and keeps today's behaviour. If it doesn't
  feel right in use it can be dropped. Keep it easy to remove.

## Achievements page

- Removed: the nav entry, the page, and `achievements_view.py`'s use in the window.
- Achievement tracking, unlock rules and any unlock notification stay unchanged.
- Locked wardrobe tiles carry the information the page used to show.

## Approaches considered

1. **Restyle in place, reusing current widgets (chosen).**
   - Replace the Settings, Metrics and Wardrobe page builders with section/row builders and a
     carousel.
   - Keep every Tk variable, callback and save path.
   - This is the smallest change, and it reuses Toggle, CatScale, RoundedAction and the
     AccessoryTile canvas.
2. **Rewrite the window as new modules.** Cleaner long-term, but `settings_window.py` (4,000+ lines)
   has uncommitted work in it, and a rewrite would collide with that work and lose its behaviour.
3. **Only shrink the window and keep the cards.** Rejected: the pages can't fit without scrolling,
   and it doesn't deliver the cleaner look.

## Constraints

- `settings_window.py` has uncommitted loader and fade-in work on branch `advert-workday` that isn't
  part of this change. Work on a separate branch or worktree, and don't overwrite or commit that WIP.
- Update the tests in `tests/test_settings_window.py`, plus the wardrobe and achievements view tests,
  to the new structure. Delete only tests for removed UI, such as the Achievements page, None
  buttons, the save pill and the Close button.
- The layout must fit on Windows, macOS and Linux at 100%. At 125% text scaling, the fallback scroll
  is acceptable.

## Left to the builder

- Nav icons, the ⓘ glyph and the 🔒/✓ marks: text glyphs or small drawn canvases, whichever renders
  reliably on all three platforms.
- How the dropdowns are drawn: a restyled `ttk.Combobox`, or the existing Favorite-spot control reused.
- How tooltips are drawn: a small `Toplevel` shown on hover, with a short delay.
- Exact spacing, within the wireframe's proportions.
