"""Tk wardrobe: one carousel of accessory tiles per slot, with a live try-on."""

from __future__ import annotations

import math
import random
import tkinter as tk
from tkinter import font as tkfont
from pathlib import Path
from typing import Callable, Sequence

from PIL import Image, ImageDraw, ImageTk

from achievements import progress, requirement
from cat_accessories import ACCESSORY_BY_ID, ACCESSORY_SLOTS, Accessory, visible_accessories
from cat_artwork import item_art
from usage_metrics import UsageMetrics
from ui_surfaces import (
    BUTTON_CURSOR, BUTTON_HOVER, RoundedAction, RoundedPanel, Tween, blend, faded_art,
    status_mark_image,
)


LOCKED_FILL = "#FAF7F3"
WORN_FILL = "#FFFBEA"
# The page indicator and dimmed arrows sit back from the headings' muted ink.
FAINT = "#8C8490"
ARROW_OFF = "#D5CDC6"
# Leaving one tile for its neighbour emits Leave then Enter; holding the
# restore briefly keeps the stage from flashing the saved outfit between them.
TRY_ON_RESTORE_MS = 90


def tile_tooltip(item: Accessory, state: str, progress_value: tuple[int, int] | None) -> str:
    """The item's full name (tiles may cut it short), then what a click does,
    or for a locked item what unlocks it and how close it is."""
    return f"{item.name}\n{_tile_action(item, state, progress_value)}"


def _tile_action(item: Accessory, state: str, progress_value: tuple[int, int] | None) -> str:
    if state == "equipped":
        return "Click to take off"
    if state == "unlocked":
        return "Click to wear"
    # Secret items are listed only once unlocked, so a locked tile is never one.
    need = f"{item.target:,} keystrokes" if item.metric == "keystrokes" else requirement(item)
    if progress_value is None:
        return need
    value, target = progress_value
    return f"{need} \u00b7 {value:,} / {target:,}"


_face_cache: dict[tuple[object, ...], Image.Image] = {}


def _tile_face(surface: str, width: int, height: int, fill: str, border: str,
               border_width: int, radius: int = 9) -> Image.Image:
    """An anti-aliased rounded tile face; Tk canvas outlines are aliased."""
    key = (surface, width, height, fill, border, border_width, radius)
    cached = _face_cache.get(key)
    if cached is not None:
        return cached
    scale = 4
    image = Image.new("RGB", (width * scale, height * scale), surface)
    ImageDraw.Draw(image).rounded_rectangle(
        (0, 0, width * scale - 1, height * scale - 1), radius=radius * scale,
        fill=fill, outline=border, width=border_width * scale,
    )
    image = image.resize((width, height), Image.Resampling.LANCZOS)
    if len(_face_cache) > 256:
        _face_cache.clear()
    _face_cache[key] = image
    return image


class AccessoryTile(tk.Canvas):
    """One wardrobe tile drawn on a single canvas: the item's art and its name.

    Every accessory has a tile, so each is one native window rather than a
    frame of labels; the whole wardrobe builds fast.
    """

    THUMBNAIL = 34
    PAD_TOP = 4
    NAME_GAP = 2
    PAD_BOTTOM = 5
    MARK = 14
    TIP_DELAY_MS = 400
    TIP_WRAP = 260

    def __init__(
        self, parent: tk.Misc, *, item: Accessory, art: Image.Image,
        palette: dict[str, str], fonts: dict,
        command: Callable[[], None], on_hover: Callable[[AccessoryTile, bool], None],
    ) -> None:
        self.palette = palette
        self.fonts = fonts
        super().__init__(
            parent, width=40, height=self.tile_height(fonts), background=palette["card"],
            highlightthickness=0, borderwidth=0, takefocus=True, cursor=BUTTON_CURSOR,
        )
        self.item = item
        self.item_id = item.id
        self.slot = item.slot
        self.name = item.name
        self._command = command
        self._on_hover = on_hover
        self._art = art
        self._faded: Image.Image | None = None
        self.state = "unlocked"
        self.is_new = False
        self.progress: tuple[int, int] | None = None
        self._focused = False
        self._pressed = False
        self._drawn_key: tuple[object, ...] | None = None
        self._images: list[ImageTk.PhotoImage] = []
        self.popup: tk.Toplevel | None = None
        self.popup_label: tk.Label | None = None
        self._tip_after_id: str | None = None
        self._hover = Tween(self, lambda _value: self._draw())
        self.bind("<Enter>", lambda _event: self._set_hover(True), add="+")
        self.bind("<Leave>", lambda _event: self._set_hover(False), add="+")
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Return>", self._activate)
        self.bind("<space>", self._activate)
        self.bind("<FocusIn>", lambda _event: self._set_focus(True), add="+")
        self.bind("<FocusOut>", lambda _event: self._set_focus(False), add="+")
        # Paging hides a tile under the pointer; drop its tooltip with it.
        self.bind("<Unmap>", lambda _event: self.hide_tooltip(), add="+")
        self._draw_after_id: str | None = None
        self.bind("<Configure>", lambda _event: self._queue_draw(), add="+")
        self.bind("<Destroy>", self._on_destroy, add="+")

    @classmethod
    def tile_height(cls, fonts: dict) -> int:
        return (cls.PAD_TOP + cls.THUMBNAIL + cls.NAME_GAP
                + fonts["tiny"].metrics("linespace") + cls.PAD_BOTTOM)

    @property
    def status(self) -> str:
        if self.state == "equipped":
            return "Equipped"
        return "Unlocked" if self.state == "unlocked" else "Locked"

    @property
    def tooltip_text(self) -> str:
        return tile_tooltip(self.item, self.state, self.progress)

    def set_state(self, state: str, *, is_new: bool = False,
                  progress_value: tuple[int, int] | None = None) -> None:
        if (state, is_new, progress_value) == (self.state, self.is_new, self.progress):
            return
        self.state, self.is_new, self.progress = state, is_new, progress_value
        if self.popup_label is not None:
            self.popup_label.configure(text=self.tooltip_text)
        self._queue_draw()

    def invoke(self) -> object:
        return self._command()

    def cget(self, key: str) -> object:
        if key == "accessible_role":
            return "button"
        if key == "accessible_name":
            return f"{self.name}, {self.status}" + (", New" if self.is_new else "")
        if key == "accessible_state":
            return "selected" if self.state == "equipped" else "normal"
        return super().cget(key)

    def _set_hover(self, hovered: bool) -> None:
        self._hover.to(1.0 if hovered else 0.0)
        if hovered:
            self._schedule_tooltip()
        else:
            self.hide_tooltip()
        self._on_hover(self, hovered)

    def _set_focus(self, focused: bool) -> None:
        self._focused = focused
        self._draw()

    def _press(self, _event: tk.Event[tk.Misc]) -> None:
        self._pressed = True
        self.hide_tooltip()
        self.focus_set()
        self._draw()

    def _release(self, event: tk.Event[tk.Misc]) -> None:
        was_pressed, self._pressed = self._pressed, False
        self._draw()
        inside = 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height()
        if was_pressed and inside:
            self.invoke()

    def _activate(self, _event: tk.Event[tk.Misc]) -> str:
        self.invoke()
        return "break"

    # Tooltip ---------------------------------------------------------------

    def _schedule_tooltip(self) -> None:
        self._cancel_tooltip()
        self._tip_after_id = self.after(self.TIP_DELAY_MS, self.show_tooltip)

    def _cancel_tooltip(self) -> None:
        if self._tip_after_id is not None:
            try:
                self.after_cancel(self._tip_after_id)
            except tk.TclError:
                pass
            self._tip_after_id = None

    def show_tooltip(self) -> None:
        self._tip_after_id = None
        if self.popup is not None or not self.winfo_exists() or not self.winfo_ismapped():
            return
        palette = self.palette
        popup = tk.Toplevel(self)
        popup.overrideredirect(True)
        popup.configure(background=palette["border"])
        try:
            popup.attributes("-topmost", True)
        except tk.TclError:
            pass
        self.popup_label = tk.Label(
            popup, text=self.tooltip_text, font=self.fonts["small"], justify="left",
            anchor="w", wraplength=self.TIP_WRAP, background=palette["card"],
            foreground=palette["ink"], padx=10, pady=7,
        )
        self.popup_label.pack(padx=1, pady=1)
        popup.update_idletasks()
        width, height = popup.winfo_reqwidth(), popup.winfo_reqheight()
        anchor_x, anchor_y = self.winfo_rootx(), self.winfo_rooty()
        # Imported late: settings_window imports this module.
        from settings_window import work_area_at

        left, top, right, bottom = work_area_at(self, anchor_x, anchor_y)
        x = max(left + 4, min(anchor_x + (self.winfo_width() - width) // 2, right - width - 4))
        y = anchor_y + self.winfo_height() + 4
        if y + height > bottom - 4:
            y = max(top + 4, anchor_y - height - 4)
        popup.geometry(f"{width}x{height}{x:+d}{y:+d}")
        self.popup = popup

    def hide_tooltip(self) -> None:
        self._cancel_tooltip()
        if self.popup is not None:
            try:
                self.popup.destroy()
            except tk.TclError:
                pass
        self.popup = None
        self.popup_label = None

    # Drawing ---------------------------------------------------------------

    def _queue_draw(self) -> None:
        # A new grid settles over several Configure events; paint once after.
        if self._draw_after_id is None:
            self._draw_after_id = self.after_idle(self._draw)

    def _cancel_draw(self) -> None:
        if self._draw_after_id is not None:
            self.after_cancel(self._draw_after_id)
            self._draw_after_id = None

    def _on_destroy(self, event: tk.Event[tk.Misc]) -> None:
        if event.widget is self:
            self._cancel_draw()
            self.hide_tooltip()

    def _fitted_name(self, width: int) -> str:
        """The name on one line, ending in an ellipsis when it is too wide."""
        font: tkfont.Font = self.fonts["tiny"]
        if font.measure(self.name) <= width:
            return self.name
        text = self.name
        while text and font.measure(text.rstrip() + "\u2026") > width:
            text = text[:-1]
        return text.rstrip() + "\u2026"

    def _draw(self) -> None:
        self._cancel_draw()
        width, height = self.winfo_width(), self.winfo_height()
        if width <= 1 or height <= 1:
            return
        hover = self._hover.value
        key = (width, height, self.state, self.is_new, hover, self._focused, self._pressed)
        if key == self._drawn_key:
            return
        self._drawn_key = key
        palette, fonts = self.palette, self.fonts
        if self.state == "equipped":
            fill, border, border_width = WORN_FILL, palette["accent"], 2
        elif self.state == "unlocked":
            fill = blend("#FFFFFF", BUTTON_HOVER, hover * 0.8)
            border, border_width = palette["border"], 1
        else:
            fill = blend(LOCKED_FILL, "#FFFFFF", hover * 0.6)
            border, border_width = palette["border"], 1
        if self._focused:
            border = palette["ink"]
        self.delete("all")
        self._images = []
        face = ImageTk.PhotoImage(_tile_face(
            palette["card"], width, height, fill, border, border_width), master=self)
        self._images.append(face)
        self.create_image(0, 0, anchor="nw", image=face)
        top = self.PAD_TOP + (1 if self._pressed else 0)
        art = self._art
        if self.state == "locked":
            if self._faded is None:
                self._faded = faded_art(self._art, LOCKED_FILL)
            art = self._faded
        thumbnail = ImageTk.PhotoImage(art, master=self)
        self._images.append(thumbnail)
        self.create_image(width // 2, top, anchor="n", image=thumbnail)
        mark = {"equipped": "check", "locked": "lock"}.get(self.state)
        if mark is not None:
            badge = ImageTk.PhotoImage(status_mark_image(fill, self.MARK, mark), master=self)
            self._images.append(badge)
            self.create_image(width - 4, 4, anchor="ne", image=badge, tags=(mark,))
        if self.is_new:
            # A small Butter dot marks an item earned since the wardrobe last saw it.
            self.create_oval(6, 6, 13, 13, fill=palette["accent"], outline=palette["accent_dark"],
                             tags=("new",))
        name_width = max(1, width - 4)
        self.create_text(
            width // 2, self.PAD_TOP + self.THUMBNAIL + self.NAME_GAP, anchor="n",
            text=self._fitted_name(name_width), font=fonts["tiny"],
            fill=palette["ink"] if self.state != "locked" else palette["muted"],
        )


class ItemCarousel(tk.Frame):
    """One slot's tiles, ``PAGE_SIZE`` at a time, between ‹ and › arrows."""

    PAGE_SIZE = 5
    GAP = 4
    # The carousel's RoundedPanel insets (left, top, right, bottom). The
    # face sits 2px in from the sides, 1px from the top and 4px from the
    # bottom; 8px in from its sides a content corner needs only 2px of
    # height to stay inside the 12px corner arcs (sqrt(4² + 10²) < 11), so
    # the panel stays short.
    PANEL_INSETS = (10, 3, 10, 6)

    def __init__(self, parent: tk.Misc, *, palette: dict[str, str], fonts: dict) -> None:
        super().__init__(parent, background=palette["card"])
        self.page = 0
        self.page_count = 1
        self.indicator = tk.StringVar(master=self, value="1 / 1")
        self._tiles: list[tk.Misc] = []
        # Drawn glyph links, like the Metrics period arrows: a tk.Button
        # would draw a grey native bezel on macOS. Tiles page with the
        # arrow keys, so the arrows stay out of the tab order.
        arrow = dict(
            link=True, link_color=palette["ink"], disabled_color=ARROW_OFF,
            font=fonts["section"], min_width=24, takefocus=False,
        )
        self.prev_button = RoundedAction(
            self, text="\u2039", command=self.previous_page,
            accessible_name="Previous page", **arrow)
        self.strip = tk.Frame(self, background=palette["card"])
        self.next_button = RoundedAction(
            self, text="\u203a", command=self.next_page,
            accessible_name="Next page", **arrow)
        self.prev_button.grid(row=0, column=0)
        self.strip.grid(row=0, column=1, sticky="ew", padx=2)
        self.next_button.grid(row=0, column=2)
        self.grid_columnconfigure(1, weight=1)
        for column in range(self.PAGE_SIZE):
            self.strip.grid_columnconfigure(column, weight=1, uniform="tile")
        self._show()

    @property
    def tiles(self) -> tuple[tk.Misc, ...]:
        return tuple(self._tiles)

    def set_tiles(self, tiles: Sequence[tk.Misc]) -> None:
        """Show ``tiles`` in order, keeping the current page when it still exists."""
        for tile in self._tiles:
            if tile not in tiles and tile.winfo_exists():
                tile.grid_remove()
        self._tiles = list(tiles)
        self.page_count = max(1, math.ceil(len(self._tiles) / self.PAGE_SIZE))
        self.page = min(self.page, self.page_count - 1)
        self._show()

    def _page_tiles(self) -> list[tk.Misc]:
        start = self.page * self.PAGE_SIZE
        return self._tiles[start:start + self.PAGE_SIZE]

    def visible_ids(self) -> tuple[str, ...]:
        return tuple(tile.item_id for tile in self._page_tiles())

    def next_page(self) -> None:
        if self.page < self.page_count - 1:
            self.page += 1
            self._show()

    def previous_page(self) -> None:
        if self.page > 0:
            self.page -= 1
            self._show()

    def show_item(self, item_id: str) -> tk.Misc:
        """Page to ``item_id``'s tile and return it."""
        index = next(i for i, tile in enumerate(self._tiles) if tile.item_id == item_id)
        if index // self.PAGE_SIZE != self.page:
            self.page = index // self.PAGE_SIZE
            self._show()
        return self._tiles[index]

    def neighbour(self, item_id: str, step: int) -> tk.Misc | None:
        """The tile ``step`` places from ``item_id``, paged into view; None past an end."""
        index = next(i for i, tile in enumerate(self._tiles) if tile.item_id == item_id) + step
        if not 0 <= index < len(self._tiles):
            return None
        return self.show_item(self._tiles[index].item_id)

    def _show(self) -> None:
        visible = self._page_tiles()
        for tile in self._tiles:
            if tile not in visible:
                tile.grid_remove()
        for column, tile in enumerate(visible):
            tile.grid(row=0, column=column, sticky="nsew", padx=self.GAP // 2)
        self.indicator.set(f"{self.page + 1} / {self.page_count}")
        for button, enabled in ((self.prev_button, self.page > 0),
                                (self.next_button, self.page < self.page_count - 1)):
            button.configure(state="normal" if enabled else "disabled",
                             cursor=BUTTON_CURSOR if enabled else "")


class WardrobeView(tk.Frame):
    SECTION_TITLES = {"hat": "HATS", "glasses": "GLASSES", "neck": "NECKWEAR",
                      "back": "BACK", "ears": "EARS"}

    def __init__(
        self, parent: tk.Misc, *, assets_root: Path,
        slots: dict[str, tk.StringVar], unlocked: set[str],
        on_change: Callable[[], None],
        palette: dict[str, str], fonts: dict,
        on_content_change: Callable[[], None] | None = None,
        on_try_on: Callable[[dict[str, str] | None, str], None] | None = None,
        metrics: Callable[[], UsageMetrics] | None = None,
    ) -> None:
        super().__init__(parent, background=palette["background"])
        self.palette = palette
        self.slots = slots
        self.assets_root = assets_root
        self.fonts = fonts
        self._on_content_change = on_content_change or (lambda: None)
        self._on_try_on = on_try_on or (lambda _outfit, _name: None)
        self._metrics = metrics
        self.on_change = on_change
        self.unlocked = set(unlocked)
        self._visible_items: tuple[Accessory, ...] = ()
        self._visible_ids: tuple[str, ...] = ()
        self._new_ids: set[str] = set()
        self.tiles: dict[str, AccessoryTile] = {}
        self.carousels: dict[str, ItemCarousel] = {}
        self.section_headings: dict[str, tk.Label] = {}
        self._try_on_tile: AccessoryTile | None = None
        self._restore_after_id: str | None = None
        self.bind("<Destroy>", self._cancel_restore, add="+")
        for slot in ACCESSORY_SLOTS:
            self._build_section(slot)
        self.update_unlocks(unlocked)
        # Open each carousel on the page holding what the cat is wearing.
        for slot, carousel in self.carousels.items():
            worn = self.slots[slot].get()
            if worn in self.tiles and ACCESSORY_BY_ID[worn].slot == slot:
                carousel.show_item(worn)

    # Layout ----------------------------------------------------------------

    def _build_section(self, slot: str) -> None:
        """An uppercase heading with its page indicator, over a carousel panel."""
        palette, fonts = self.palette, self.fonts
        header = tk.Frame(self, background=palette["background"])
        header.pack(fill="x", padx=4, pady=(2 if not self.carousels else 6, 3))
        panel = RoundedPanel(
            self, background=palette["background"], fill=palette["card"],
            border=palette["border"], radius=12, insets=ItemCarousel.PANEL_INSETS,
        )
        panel.pack(fill="x")
        carousel = self.carousels[slot] = ItemCarousel(panel.content, palette=palette, fonts=fonts)
        carousel.pack(fill="x")
        # Tk has no letter-spacing; hair spaces open the caps up slightly.
        heading = self.section_headings[slot] = tk.Label(
            header, text="\u200a".join(self.SECTION_TITLES[slot]), font=fonts["tiny"],
            background=palette["background"], foreground=palette["muted"],
            anchor="w", borderwidth=0, padx=0, pady=0,
        )
        heading.pack(side="left")
        tk.Label(
            header, textvariable=carousel.indicator, font=fonts["tiny"],
            background=palette["background"], foreground=FAINT,
            borderwidth=0, padx=0, pady=0,
        ).pack(side="right")

    def _thumbnail(self, item_id: str) -> Image.Image:
        """The item alone, whole, fitted to the tile's art square."""
        return item_art(self.assets_root, item_id, AccessoryTile.THUMBNAIL)

    def _tile_for(self, item: Accessory) -> AccessoryTile:
        tile = self.tiles.get(item.id)
        if tile is None:
            tile = self.tiles[item.id] = AccessoryTile(
                self.carousels[item.slot].strip, item=item, art=self._thumbnail(item.id),
                palette=self.palette, fonts=self.fonts,
                command=lambda item_id=item.id: self._activate_item(item_id),
                on_hover=self._hover_tile,
            )
            tile.bind("<Left>", lambda _event, item_id=item.id: self._step_focus(item_id, -1))
            tile.bind("<Right>", lambda _event, item_id=item.id: self._step_focus(item_id, 1))
        return tile

    def _step_focus(self, item_id: str, step: int) -> str:
        """Arrow keys walk a slot's tiles, paging the carousel as they go."""
        tile = self.carousels[ACCESSORY_BY_ID[item_id].slot].neighbour(item_id, step)
        if tile is not None:
            tile.focus_set()
        return "break"

    def _slot_items(self, slot: str) -> tuple[Accessory, ...]:
        return tuple(item for item in self._visible_items if item.slot == slot)

    # State -----------------------------------------------------------------

    def _progress_for(self, item: Accessory) -> tuple[int, int] | None:
        if self._metrics is None or item.metric == "beta":
            return None
        return progress(item, self._metrics()), item.target

    def refresh_progress(self) -> None:
        """Refresh locked tiles' progress (and open tooltips) from the latest totals."""
        self._refresh_status()

    def _refresh_status(self) -> None:
        for item in self._visible_items:
            tile = self.tiles[item.id]
            if item.id not in self.unlocked:
                tile.set_state("locked", is_new=False, progress_value=self._progress_for(item))
            else:
                equipped = self.slots[item.slot].get() == item.id
                tile.set_state("equipped" if equipped else "unlocked", is_new=item.id in self._new_ids)

    def _activate_item(self, item_id: str) -> None:
        if item_id not in self.unlocked:
            # The tooltip says what unlocks it; a click only ends the try-on.
            self._end_try_on()
            return
        item = ACCESSORY_BY_ID[item_id]
        worn = self.slots[item.slot].get() == item_id
        self.slots[item.slot].set("none" if worn else item_id)
        self._choose()

    def _choose(self) -> None:
        self._new_ids.difference_update(variable.get() for variable in self.slots.values())
        self._refresh_status()
        self.on_change()

    def mix_it_up(self) -> None:
        """Choose one unlocked accessory for each slot, then persist it."""
        visible = visible_accessories(self.unlocked)
        changed = False
        for slot, variable in self.slots.items():
            choices = [item.id for item in visible if item.slot == slot and item.id in self.unlocked]
            if choices:
                choice = random.choice(choices)
                if variable.get() != choice:
                    variable.set(choice)
                    changed = True
        if changed:
            self._choose()

    # Try-on ----------------------------------------------------------------

    def _hover_tile(self, tile: AccessoryTile, hovered: bool) -> None:
        if hovered:
            self._cancel_restore()
            self._try_on_tile = tile
            outfit = {slot: variable.get() for slot, variable in self.slots.items()}
            outfit[tile.slot] = tile.item_id
            self._on_try_on(outfit, tile.name)
        elif tile is self._try_on_tile and self._restore_after_id is None:
            self._restore_after_id = self.after(TRY_ON_RESTORE_MS, self._end_try_on)

    def _end_try_on(self) -> None:
        self._cancel_restore()
        if self._try_on_tile is not None:
            self._try_on_tile = None
            self._on_try_on(None, "")

    def _cancel_restore(self, event: tk.Event | None = None) -> None:
        if event is not None and event.widget is not self:
            return
        if self._restore_after_id is not None:
            self.after_cancel(self._restore_after_id)
            self._restore_after_id = None

    # Public ----------------------------------------------------------------

    def focus_item(self, item_id: str) -> AccessoryTile:
        """Page the item's carousel to it and give its tile keyboard focus."""
        tile = self.carousels[ACCESSORY_BY_ID[item_id].slot].show_item(item_id)
        tile.focus_set()
        return tile

    def update_unlocks(self, unlocked: set[str], newly_unlocked: tuple[Accessory, ...] = ()) -> None:
        self.unlocked = set(unlocked)
        visible = visible_accessories(self.unlocked)
        self._visible_items = visible
        visible_ids = tuple(item.id for item in visible)
        for item in visible:
            self._tile_for(item)
        hidden = [item_id for item_id in self.tiles if item_id not in visible_ids]
        for slot, carousel in self.carousels.items():
            carousel.set_tiles([self.tiles[item.id] for item in self._slot_items(slot)])
        for item_id in hidden:
            self.tiles.pop(item_id).destroy()
        if visible_ids != self._visible_ids:
            self._on_content_change()
        self._visible_ids = visible_ids
        if newly_unlocked:
            fresh = {item.id for item in newly_unlocked}
            self._new_ids.update(fresh)
            # Page each carousel to its first new tile, which may sit past page 1.
            for slot, carousel in self.carousels.items():
                first = next((tile for tile in carousel.tiles if tile.item_id in fresh), None)
                if first is not None:
                    carousel.show_item(first.item_id)
        self._refresh_status()
