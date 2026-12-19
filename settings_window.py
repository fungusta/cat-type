from __future__ import annotations

import math
import sys
import time
import tkinter as tk
import webbrowser
from datetime import date, datetime, timedelta
from pathlib import Path
from tkinter import font as tkfont
from tkinter import ttk
from typing import Callable

from PIL import Image, ImageDraw, ImageTk

from app_version import APP_VERSION, IS_BETA_BUILD
from auto_update import UpdateUiState
from cat_artwork import load_frame
from cat_settings import CAT_VARIANTS, AppSettings
from usage_metrics import UsageMetrics
import metrics_chart
from settings_copy import (
    ABOUT_LINKS,
    ABOUT_SECTION,
    CODE_ACTION,
    CODE_PROMPT,
    CODE_SECTION,
    CAT_STYLE_LABELS,
    INPUT_MONITORING_ACTIONS,
    INPUT_MONITORING_HINTS,
    PLACEMENT_LABELS,
    PRIVACY_TEXT,
    ROWS,
    code_message,
)
from cat_accessories import ACCESSORY_BY_ID, Accessory, normalize_accessory
from wardrobe_view import WardrobeView
from ui_surfaces import (
    BUTTON_CURSOR,
    BUTTON_HOVER,
    MOTION_NORMAL_MS,
    RoundedPanel,
    RoundedChoice,
    RoundedAction,
    RoundedBadge,
    Tween,
    blend,
    link_icon_image,
)
from window_chrome import ThemedTitleBar, NativeWindowChrome


class Toggle(tk.Frame):
    """A small, friendly switch with a full-row click target."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        variable: tk.BooleanVar,
        title: str = "",
        description: str = "",
        background: str,
        accent: str,
        ink: str,
        title_font: tkfont.Font,
        description_font: tkfont.Font | None = None,
    ) -> None:
        super().__init__(
            parent,
            background=background,
            cursor=BUTTON_CURSOR,
            takefocus=True,
            highlightthickness=0,
        )
        self.variable = variable
        self.accent = accent
        self.focus_ring = ink

        copy = tk.Frame(self, background=background, cursor=BUTTON_CURSOR)
        title_label = tk.Label(
            copy,
            text=title,
            background=background,
            foreground=ink,
            font=title_font,
            cursor=BUTTON_CURSOR,
            justify="left",
            anchor="w",
        )
        if title:
            title_label.pack(anchor="w")
        if description:
            description_label = tk.Label(
                copy,
                text=description,
                background=background,
                foreground="#575059",
                font=description_font or title_font,
                justify="left",
                anchor="w",
                wraplength=220,
            )
            description_label.pack(anchor="w", pady=(2, 0))

        self._focused = False
        self._motion = Tween(
            self,
            lambda _value: self._draw(),
            duration_ms=MOTION_NORMAL_MS,
            value=1.0 if variable.get() else 0.0,
        )
        self.switch = tk.Canvas(
            self,
            width=58,
            height=34,
            background=background,
            highlightthickness=0,
            cursor=BUTTON_CURSOR,
        )
        # A bare switch (no copy) sits in a row that carries its own label.
        self.switch.pack(side="right", padx=(12, 0) if title or description else 0)
        if title or description:
            copy.pack(side="left", fill="x", expand=True)

        def wrap_copy(event: tk.Event[tk.Misc]) -> None:
            width = max(1, event.width)
            for label in copy.winfo_children():
                if abs(int(float(str(label.cget("wraplength")))) - width) > 1:
                    label.configure(wraplength=width)

        copy.bind("<Configure>", wrap_copy)

        for widget in (self, copy, *copy.winfo_children(), self.switch):
            widget.bind("<Button-1>", self._toggle)
        for sequence in ("<space>", "<Return>", "<KP_Enter>"):
            self.bind(sequence, self._toggle)
        self.bind("<FocusIn>", lambda _event: self._set_focus(True))
        self.bind("<FocusOut>", lambda _event: self._set_focus(False))
        self.variable.trace_add(
            "write",
            lambda *_args: self._motion.to(1.0 if self.variable.get() else 0.0),
        )
        self._draw()

    def _set_focus(self, focused: bool) -> None:
        self._focused = focused
        self._draw()

    def _toggle(self, _event: tk.Event[tk.Misc]) -> None:
        self.variable.set(not self.variable.get())

    def _draw(self) -> None:
        # ``position`` eases between off (0) and on (1) so the knob glides.
        position = self._motion.value
        track = blend("#D9D1C8", self.accent, position)
        scale = 4
        width = 58
        height = 34
        image = Image.new(
            "RGBA",
            (width * scale, height * scale),
            (0, 0, 0, 0),
        )
        draw = ImageDraw.Draw(image)
        if self._focused:
            draw.rounded_rectangle(
                (1 * scale, 1 * scale, 57 * scale, 33 * scale),
                radius=16 * scale,
                outline=self.accent,
                width=2 * scale,
            )
        draw.rounded_rectangle(
            (4 * scale, 4 * scale, 54 * scale, 30 * scale),
            radius=13 * scale,
            fill=track,
            outline=self.focus_ring if self._focused else blend(track, "#7A5C2E", 0.12),
            width=scale,
        )
        knob_left = 7 + (24 * position)
        knob_box = (
            knob_left * scale,
            7 * scale,
            (knob_left + 20) * scale,
            27 * scale,
        )
        shadow_box = (
            knob_box[0],
            knob_box[1] + scale,
            knob_box[2],
            knob_box[3] + scale,
        )
        draw.ellipse(shadow_box, fill=(74, 52, 40, 40))
        draw.ellipse(
            knob_box,
            fill="#FFFFFF",
        )
        image = image.resize(
            (width, height),
            getattr(Image, "Resampling", Image).LANCZOS,
        )
        self._switch_image = ImageTk.PhotoImage(image, master=self.switch)
        self.switch.delete("all")
        self.switch.create_image(0, 0, anchor="nw", image=self._switch_image)


class CatScale(tk.Canvas):
    """A theme-stable slider with mouse and keyboard controls."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        variable: tk.Variable,
        minimum: float,
        maximum: float,
        command: Callable[[str], None],
        background: str,
        trough: str,
        accent: str,
        accent_dark: str,
    ) -> None:
        super().__init__(
            parent,
            height=24,
            background=background,
            highlightthickness=0,
            cursor=BUTTON_CURSOR,
            takefocus=True,
        )
        self.variable = variable
        self.minimum = float(minimum)
        self.maximum = float(maximum)
        self.command = command
        self.trough = trough
        self.accent = accent
        self.accent_dark = accent_dark
        self._integer_value = isinstance(variable, tk.IntVar)
        self._step = 1.0 if self._integer_value else 0.1

        self.bind("<Configure>", lambda _event: self._draw())
        self.bind("<Button-1>", self._set_from_pointer)
        self.bind("<B1-Motion>", self._set_from_pointer)
        self.bind("<FocusIn>", lambda _event: self._draw())
        self.bind("<FocusOut>", lambda _event: self._draw())
        self.bind("<Left>", lambda event: self._nudge(event, -self._step))
        self.bind("<Down>", lambda event: self._nudge(event, -self._step))
        self.bind("<Right>", lambda event: self._nudge(event, self._step))
        self.bind("<Up>", lambda event: self._nudge(event, self._step))
        self.bind("<Home>", lambda event: self._set_from_key(event, self.minimum))
        self.bind("<End>", lambda event: self._set_from_key(event, self.maximum))
        self.variable.trace_add("write", self._on_variable_changed)
        self.after_idle(self._draw)

    def set_width(self, width: int) -> None:
        self.configure(width=max(1, int(width)))

    def _fraction(self) -> float:
        span = self.maximum - self.minimum
        if span <= 0:
            return 0.0
        value = min(self.maximum, max(self.minimum, float(self.variable.get())))
        return (value - self.minimum) / span

    def _draw(self) -> None:
        if not self.winfo_exists():
            return
        self.delete("all")
        width = max(1, self.winfo_width())
        height = 24
        left = 10
        right = max(left, width - 10)
        y = 12
        knob_x = left + ((right - left) * self._fraction())
        focused = self.focus_get() is self
        # Canvas primitives are not anti-aliased; rasterize at 4x instead.
        s = 4
        image = Image.new("RGBA", (width * s, height * s), self.cget("background"))
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle(
            ((left - 2) * s, (y - 2) * s, (right + 2) * s, (y + 2) * s),
            radius=2 * s,
            fill=self.trough,
        )
        if knob_x > left:
            draw.rounded_rectangle(
                ((left - 2) * s, (y - 2) * s, knob_x * s, (y + 2) * s),
                radius=2 * s,
                fill=self.accent,
            )
        if focused:
            draw.ellipse(
                ((knob_x - 11.5) * s, (y - 11.5) * s,
                 (knob_x + 11.5) * s, (y + 11.5) * s),
                outline=self.accent,
                width=2 * s,
            )
        draw.ellipse(
            ((knob_x - 8) * s, (y - 7) * s, (knob_x + 8) * s, (y + 9) * s),
            fill=(74, 52, 40, 36),
        )
        draw.ellipse(
            ((knob_x - 8) * s, (y - 8) * s, (knob_x + 8) * s, (y + 8) * s),
            fill="#FFFFFF",
            outline=self.accent_dark if focused else "#DDD3C9",
            width=s,
        )
        self._image = ImageTk.PhotoImage(
            image.resize((width, height), Image.Resampling.LANCZOS),
            master=self,
        )
        self.create_image(0, 0, anchor="nw", image=self._image)

    def _set_value(self, value: float) -> None:
        clamped = min(self.maximum, max(self.minimum, value))
        self.variable.set(round(clamped) if self._integer_value else clamped)

    def _set_from_pointer(self, event: tk.Event[tk.Misc]) -> str:
        self.focus_set()
        left = 10
        right = max(left + 1, self.winfo_width() - 10)
        fraction = min(1.0, max(0.0, (event.x - left) / (right - left)))
        self._set_value(self.minimum + ((self.maximum - self.minimum) * fraction))
        return "break"

    def _nudge(self, event: tk.Event[tk.Misc], amount: float) -> str:
        return self._set_from_key(event, float(self.variable.get()) + amount)

    def _set_from_key(
        self,
        _event: tk.Event[tk.Misc],
        value: float,
    ) -> str:
        self._set_value(value)
        return "break"

    def _on_variable_changed(self, *_args: object) -> None:
        self._draw()
        self.command(str(self.variable.get()))


def work_area_at(widget: tk.Misc, x: int, y: int) -> tuple[int, int, int, int]:
    """The (left, top, right, bottom) work area of the monitor holding (x, y).

    Uses Cat Type's per-monitor lookup, imported late because cat_type
    imports this module; falls back to the virtual root, which spans every
    monitor, so a window on a secondary screen is never pulled to the primary.
    """
    try:
        from cat_type import ScreenRect, work_area_for

        area = work_area_for(ScreenRect(x, y, x + 1, y + 1))
        return area.left, area.top, area.right, area.bottom
    except Exception:
        left, top = widget.winfo_vrootx(), widget.winfo_vrooty()
        return left, top, left + widget.winfo_vrootwidth(), top + widget.winfo_vrootheight()


class LinkRow(tk.Frame):
    """A full-width row that opens a web page: icon, label, and an arrow out."""

    ICON = 17
    ARROW = 11

    def __init__(
        self, parent: tk.Misc, *, text: str, icon: str, command: Callable[[], object],
        palette: dict[str, str], focus: str, font: tkfont.Font, height: int, padx: int,
        scale: Callable[[int], int], gaps: tuple[int, int] = (0, 0),
    ) -> None:
        self._rest = str(parent.cget("background"))
        super().__init__(
            parent, background=self._rest, height=height, cursor=BUTTON_CURSOR, takefocus=True,
            highlightthickness=2, highlightbackground=self._rest, highlightcolor=focus,
        )
        self.pack_propagate(False)
        self.text = text
        self._command = command
        self._images = [
            ImageTk.PhotoImage(link_icon_image(kind, scale(size), color), master=self)
            for kind, size, color in (
                (icon, self.ICON, palette["ink"]), ("external", self.ARROW, palette["muted"]))
        ]
        plain = dict(background=self._rest, borderwidth=0, padx=0, pady=0, cursor=BUTTON_CURSOR)
        # The panel's own inner gap above a first row or below a last one is
        # balanced here, so the words sit in the middle of what people see.
        pady = (gaps[1], gaps[0])
        padx = max(0, padx - 2)
        self._parts = (
            tk.Label(self, image=self._images[0], **plain),
            tk.Label(self, text=text, font=font, foreground=palette["ink"], **plain),
            tk.Label(self, image=self._images[1], **plain),
        )
        self._parts[0].pack(side="left", padx=(padx, 0), pady=pady)
        self._parts[1].pack(side="left", padx=(scale(11), 0), pady=pady)
        self._parts[2].pack(side="right", padx=(0, padx), pady=pady)
        for widget in (self, *self._parts):
            widget.bind("<ButtonRelease-1>", self._released, add="+")
        self.bind("<Enter>", lambda _event: self._paint(BUTTON_HOVER), add="+")
        self.bind("<Leave>", self._left, add="+")
        for key in ("<Return>", "<KP_Enter>", "<space>"):
            self.bind(key, self._pressed_key, add="+")

    def invoke(self) -> None:
        self._command()

    def _released(self, event: tk.Event[tk.Misc]) -> None:
        # Letting go outside the row cancels the click.
        x, y = event.x_root - self.winfo_rootx(), event.y_root - self.winfo_rooty()
        if 0 <= x < self.winfo_width() and 0 <= y < self.winfo_height():
            self.invoke()

    def _pressed_key(self, _event: tk.Event[tk.Misc]) -> str:
        self.invoke()
        return "break"

    def _left(self, event: tk.Event[tk.Misc]) -> None:
        # Moving onto the icon or words is still inside the row.
        if str(event.detail) != "NotifyInferior":
            self._paint(self._rest)

    def _paint(self, color: str) -> None:
        self.configure(background=color, highlightbackground=color)
        for part in self._parts:
            part.configure(background=color)


class InfoTip(tk.Label):
    """An ⓘ beside a setting's label that explains the setting on hover."""

    DELAY_MS = 400
    WRAP = 280

    def __init__(self, parent: tk.Misc, text: str, *, palette: dict[str, str], font: object) -> None:
        super().__init__(
            parent, text="ⓘ", font=font, background=str(parent.cget("background")),
            foreground=palette["muted"], takefocus=True,
            highlightthickness=0, borderwidth=0, padx=0, pady=0,
        )
        self.text = text
        self._palette = palette
        self._font = font
        self._after_id: str | None = None
        self.popup: tk.Toplevel | None = None
        self.bind("<Enter>", self._schedule, add="+")
        self.bind("<Leave>", self._hide, add="+")
        self.bind("<FocusIn>", self._show, add="+")
        self.bind("<FocusOut>", self._hide, add="+")
        self.bind("<Destroy>", self._hide, add="+")

    def _schedule(self, _event: tk.Event[tk.Misc] | None = None) -> None:
        self._cancel()
        self._after_id = self.after(self.DELAY_MS, self._show)

    def _cancel(self) -> None:
        if self._after_id is not None:
            try:
                self.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None

    def _show(self, _event: tk.Event[tk.Misc] | None = None) -> None:
        self._after_id = None
        if self.popup is not None or not self.winfo_exists() or not self.winfo_ismapped():
            return
        popup = tk.Toplevel(self)
        popup.overrideredirect(True)
        popup.configure(background=self._palette["border"])
        try:
            popup.attributes("-topmost", True)
        except tk.TclError:
            pass
        tk.Label(
            popup, text=self.text, font=self._font, justify="left", anchor="w",
            wraplength=self.WRAP, background=self._palette["card"],
            foreground=self._palette["ink"], padx=10, pady=7,
        ).pack(padx=1, pady=1)
        popup.update_idletasks()
        width, height = popup.winfo_reqwidth(), popup.winfo_reqheight()
        anchor_x, anchor_y = self.winfo_rootx(), self.winfo_rooty()
        left, top, right, bottom = work_area_at(self, anchor_x, anchor_y)
        # Below the icon, kept inside the monitor that holds it; above it
        # when there is no room below.
        x = max(left + 4, min(anchor_x - 8, right - width - 4))
        y = anchor_y + self.winfo_height() + 6
        if y + height > bottom - 4:
            y = max(top + 4, anchor_y - height - 6)
        popup.geometry(f"{width}x{height}{x:+d}{y:+d}")
        self.popup = popup

    def _hide(self, _event: tk.Event[tk.Misc] | None = None) -> None:
        self._cancel()
        if self.popup is not None:
            try:
                self.popup.destroy()
            except tk.TclError:
                pass
            self.popup = None


class SelectBox(tk.Canvas):
    """A flat dropdown face that opens a menu of ``values`` for ``variable``."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        variable: tk.StringVar,
        values: tuple[str, ...],
        palette: dict[str, str],
        font: object,
        width: int,
        height: int,
    ) -> None:
        super().__init__(
            parent, width=width, height=height, background=str(parent.cget("background")),
            highlightthickness=0, borderwidth=0, takefocus=True, cursor=BUTTON_CURSOR,
        )
        self.variable = variable
        self.values = tuple(values)
        self._palette = palette
        self._font = font
        self._focused = False
        self._size = (width, height)
        self._menu: tk.Menu | None = None
        self.bind("<ButtonRelease-1>", lambda _event: self.open_menu())
        for sequence in ("<Return>", "<space>", "<Down>"):
            self.bind(sequence, lambda _event: (self.open_menu(), "break")[1])
        self.bind("<FocusIn>", lambda _event: self._set_focus(True), add="+")
        self.bind("<FocusOut>", lambda _event: self._set_focus(False), add="+")
        self._trace = variable.trace_add("write", lambda *_args: self._draw())
        self.bind("<Destroy>", self._forget_trace, add="+")
        self._draw()

    def _forget_trace(self, event: tk.Event[tk.Misc]) -> None:
        if event.widget is self:
            try:
                self.variable.trace_remove("write", self._trace)
            except tk.TclError:
                pass

    def _set_focus(self, focused: bool) -> None:
        self._focused = focused
        self._draw()

    def set_width(self, width: int) -> None:
        self._size = (max(1, int(width)), self._size[1])
        super().configure(width=self._size[0])
        self._draw()

    def set(self, value: str) -> None:
        self.variable.set(value)

    def get(self) -> str:
        return self.variable.get()

    def cget(self, key: str) -> object:
        if key == "values":
            return self.values
        if key == "text":
            return self.variable.get()
        return super().cget(key)

    def open_menu(self) -> None:
        # Built once and reused; a new tk.Menu per open would never be freed.
        menu = self._menu
        if menu is None:
            palette = self._palette
            menu = self._menu = tk.Menu(
                self, tearoff=False, background=palette["card"], foreground=palette["ink"],
                activebackground=palette["peach"], activeforeground=palette["ink"],
                font=self._font,
            )
            for value in self.values:
                menu.add_radiobutton(label=value, variable=self.variable, value=value)
        try:
            menu.tk_popup(self.winfo_rootx(), self.winfo_rooty() + self.winfo_height())
        finally:
            menu.grab_release()

    def _draw(self) -> None:
        self.delete("all")
        width, height = self._size
        scale = 4
        image = Image.new("RGB", (width * scale, height * scale), str(self.cget("background")))
        ImageDraw.Draw(image).rounded_rectangle(
            (0, 0, width * scale - 1, height * scale - 1), radius=8 * scale,
            fill=self._palette["blush"],
            outline=self._palette["ink"] if self._focused else self._palette["border"],
            width=(2 if self._focused else 1) * scale,
        )
        image = image.resize((width, height), getattr(Image, "Resampling", Image).LANCZOS)
        self._face = ImageTk.PhotoImage(image, master=self)
        self.create_image(0, 0, anchor="nw", image=self._face)
        face = tkfont.Font(self, font=self._font)
        chevron = face.measure("▾") + 10
        text = self.variable.get()
        # Keep long labels on the face rather than under the chevron.
        while len(text) > 1 and face.measure(text) > width - 10 - chevron:
            text = text[:-2] + "…"
        self.create_text(10, height // 2, anchor="w", text=text,
                         fill=self._palette["ink"], font=self._font)
        self.create_text(width - 10, height // 2, anchor="e", text="▾",
                         fill=self._palette["muted"], font=self._font)




class SettingsWindow:
    BACKGROUND = "#FFF9F3"
    CARD = "#FFFFFF"
    INK = "#302A33"
    MUTED = "#575059"
    ACCENT = "#F2D66B"
    ACCENT_DARK = "#5C4A1F"
    PEACH = "#FFF1B8"
    BLUSH = "#FAF7F2"
    BORDER = "#E8E1DA"
    FOCUS = "#302A33"
    SCROLL_THUMB = "#D8CFC6"
    TRACK = "#ECE5DE"
    CHIP = "#F5F0EA"
    PREFERRED_WIDTH = 720
    PREFERRED_HEIGHT = 600
    MIN_WIDTH = 640
    MIN_HEIGHT = 480
    SCREEN_HORIZONTAL_MARGIN = 40
    SCREEN_VERTICAL_MARGIN = 80
    # Measured on the page area only; the pinned rail sits outside it.
    TWO_COLUMN_BREAKPOINT = 600
    RAIL_STAGE_INSET = 6
    CONTENT_LAYOUT_SETTLE_PASSES = 2
    CONTENT_FIT_SETTLE_PASSES = 8
    # With the 1px rule above it, the footer is the wireframe's 34px strip.
    FOOTER_VERTICAL_PADDING: tuple[int, int] = (4, 6)
    FOOTER_RULE_HEIGHT = 1
    # The loader covers the page while cards build and the window settles.
    # A minimum keeps a fast load from flashing the spinner for one frame.
    LOADER_MIN_VISIBLE_MS = 350
    # The window opens transparent and appears once complete. Only a load
    # slower than this shows it early, with the loader covering the page.
    LOADER_DELAY_MS = 600
    WINDOW_FADE_STEPS = 6
    WINDOW_FADE_FRAME_MS = 16
    SETTLE_FRAME_MS = 16
    SETTLE_TIMEOUT_MS = 800
    LOADER_FRAME_MS = 24
    LOADER_SIZE = 40

    def __init__(
        self,
        parent: tk.Misc,
        settings: AppSettings,
        on_save: Callable[[AppSettings], None],
        icon_path: str | None = None,
        keystroke_count: int = 0,
        usage_metrics: UsageMetrics | None = None,
        on_check_for_updates: Callable[[], None] | None = None,
        on_open_release_page: Callable[[], None] | None = None,
        update_status: str = "",
        update_state: UpdateUiState | None = None,
        on_close: Callable[[], None] | None = None,
        requires_input_monitoring: bool = False,
        input_monitoring_granted: bool | None = None,
        input_monitoring_request_attempted: bool = False,
        on_request_input_monitoring: Callable[[], object] | None = None,
        unlocked_accessories: set[str] | None = None,
        newly_unlocked: tuple[Accessory, ...] = (),
        on_redeem_code: Callable[[str], object] | None = None,
    ) -> None:
        self._on_save = on_save
        # Takes a typed code and returns an ``achievements.Redemption``.
        self._on_redeem_code = on_redeem_code
        self.unlocked_accessories = set(unlocked_accessories or ())
        self._assets_root = Path(icon_path).parent if icon_path else Path(__file__).resolve().parent / "assets"
        self._on_check_for_updates = on_check_for_updates
        self._on_open_release_page = on_open_release_page
        self._on_close = on_close
        self._requires_input_monitoring = requires_input_monitoring
        self._input_monitoring_granted = bool(input_monitoring_granted)
        self._input_monitoring_request_attempted = (
            input_monitoring_request_attempted
        )
        self._on_request_input_monitoring = on_request_input_monitoring
        self._saving = False
        self._save_failed = False
        self._save_after_id: str | None = None
        self._after_id: str | None = None
        self._preview_hydration_after_id: str | None = None
        self._preview_attempts: dict[tuple[str, str], int] = {}
        self._preview_errors: set[tuple[str, str]] = set()
        self._shelves_after_id: str | None = None
        self._startup_fit_remaining = 6
        # Any page switch ends startup: from then on the window never moves
        # or grows on its own, even when Settings is first built later.
        self._startup_fit_disarmed = False
        self._startup_hydration_started = False
        self._settings_loaded = False
        self._loader_after_id: str | None = None
        self._loader_reveal_after_id: str | None = None
        self._loader_shown_at = 0.0
        self._loader_phase = 0
        # Windows shows a toplevel before Tk paints it and grows it in
        # visible steps, so there it is built transparent and faded in. On
        # macOS setting -alpha this early creates the native window and runs
        # events inside __init__, and many X11 setups ignore -alpha, so
        # those show the window at once with the loader covering the page.
        self._build_hidden = sys.platform == "win32"
        self._window_revealed = not self._build_hidden
        self._preview_hydration_started = False
        self._settle_after_id: str | None = None
        self._settle_signature: tuple[object, ...] | None = None
        self._settle_deadline = 0.0
        self._window_fade_step = 0
        self._window_fade_after_id: str | None = None
        self._loader_delay_after_id: str | None = None
        self._scroll_sync_after_id: str | None = None
        self._pending_wardrobe_new_ids = {item.id for item in newly_unlocked}
        self._preview_step = 0
        self._preview_variant = "gray"
        self._preview_frames: dict[str, dict[str, ImageTk.PhotoImage]] = {}
        self._rail_preview_frames: dict[str, dict[str, ImageTk.PhotoImage]] = {}
        # A wardrobe tile under the pointer dresses the stage cat without
        # saving; ``None`` returns the stage to the saved outfit's loop.
        self._try_on_frame: ImageTk.PhotoImage | None = None
        self._layout_mode: str | None = None
        self.usage_metrics = (usage_metrics or UsageMetrics()).normalized()
        if keystroke_count > self.usage_metrics.total_keystrokes:
            self.usage_metrics.total_keystrokes = keystroke_count

        self.window = tk.Toplevel(parent)
        self.window.title("Cat Type Settings")
        # Built and sized out of sight; see _reveal_window.
        if self._build_hidden:
            self._set_window_alpha(0.0)
        self.window.geometry(
            f"{self.PREFERRED_WIDTH}x{self.PREFERRED_HEIGHT}"
        )
        self.window.minsize(self.MIN_WIDTH, self.MIN_HEIGHT)
        self.window.resizable(True, True)
        self.window.configure(background=self.BACKGROUND)
        self.window.protocol("WM_DELETE_WINDOW", self._close_from_chrome)
        self._windowing_system = str(self.window.tk.call("tk", "windowingsystem"))
        if self._windowing_system == "aqua":
            # Tk only accepts an appearance once the native window exists.
            self.window.bind("<Map>", self._keep_light_title_bar, add="+")
        self._configure_fonts()
        if icon_path:
            try:
                self.window.iconbitmap(default=icon_path)
            except tk.TclError:
                pass

        self.enabled = tk.BooleanVar(value=settings.enabled)
        self.cat_style = tk.StringVar(
            value=self._label_for(CAT_STYLE_LABELS, settings.cat_style)
        )
        self.outfit_vars = {slot: tk.StringVar(value=self._allowed_accessory(value, slot))
                           for slot, value in settings.outfit().items()}
        for slot, variable in self.outfit_vars.items():
            setattr(self, slot, variable)
        self.size_percent = tk.IntVar(value=settings.size_percent)
        self.hold_seconds = tk.DoubleVar(value=settings.hold_seconds)
        self.placement = tk.StringVar(
            value=self._label_for(PLACEMENT_LABELS, settings.placement)
        )
        self.launch_at_startup = tk.BooleanVar(value=settings.launch_at_startup)
        self.animations = tk.BooleanVar(value=settings.animations)
        self.sounds = tk.BooleanVar(value=settings.sounds)
        self.sound_volume = tk.IntVar(value=settings.sound_volume)
        self.keystroke_count_text = tk.StringVar(
            value=f"{self.usage_metrics.total_keystrokes:,}"
        )
        self.active_page = tk.StringVar(value="Settings")
        self.metrics_range_days = tk.IntVar(value=7)
        self.metrics_period_offset = 0
        self.metrics_view = tk.StringVar(value=settings.metrics_view)
        self.metrics_interval_text = tk.StringVar(value="")
        self.metrics_today_text = tk.StringVar(value="0")
        self.metrics_week_text = tk.StringVar(value="0")
        self.metrics_total_text = tk.StringVar(
            value=f"{self.usage_metrics.total_keystrokes:,}"
        )
        self._metrics_selected_index: int | None = None
        self._metrics_positions: list[tuple[float, float]] = []
        self._metrics_values: list[int] = []
        self._metrics_exact_labels: list[str] = []
        self._metrics_partial_index: int | None = None
        self._metrics_plot_bounds = (0, 0, 0, 0)
        # The update phase the footer link shows (Update, Restart, ...).
        self._update_state: UpdateUiState | None = update_state
        # A status that offers nothing to act on reads for a moment, then the
        # footer link returns to "Check for updates".
        self._update_status_expired = False
        self._update_revert_after_id: str | None = None
        self.update_status_text = tk.StringVar(
            value=update_status if update_state is None else update_state.status
        )
        self._update_checking = update_state is not None and update_state.phase in {
            "checking", "downloading"}
        self.input_monitoring_status_text = tk.StringVar(value="")

        self._configure_styles()
        self._build()
        self.window.bind("<Escape>", self._close_from_shortcut)
        self.window.bind("<Control-s>", self._save_from_shortcut)
        if sys.platform == "darwin":
            self.window.bind("<Command-s>", self._save_from_shortcut)
        self._center_shell()
        self.window.lift()
        self.window.focus_force()
        self._preview_icon_path = str(self._assets_root / "cat-type.png")
        selected = next((variant for label, variant in CAT_STYLE_LABELS.items() if label == self.cat_style.get()), CAT_VARIANTS[0])
        ordered = (selected,) + tuple(variant for variant in CAT_VARIANTS if variant != selected) if selected in CAT_VARIANTS else CAT_VARIANTS
        self._preview_queue = [(variant, pose) for variant in ordered for pose in ("idle", "tap-left", "tap-right", "excited")]
        self._preview_first_variant = ordered[0]
        self._preview_hydration_paused = False
        self._animate_preview()
        if self._build_hidden:
            self._loader_delay_after_id = self.window.after(
                self.LOADER_DELAY_MS, self._reveal_window_with_loader,
            )
        self._last_saved_settings = self._settings_from_controls()
        for variable in (
            self.enabled,
            self.cat_style,
            self.hold_seconds,
            self.placement,
            self.launch_at_startup,
            self.animations,
            self.sounds,
            self.metrics_view,
            *self.outfit_vars.values(),
        ):
            variable.trace_add("write", self._save)
        self.size_percent.trace_add("write", self._schedule_save)
        self.sound_volume.trace_add("write", self._schedule_save)

    def _configure_fonts(self) -> None:
        available = set(tkfont.families(self.window))

        def pick(*families: str) -> str:
            return next(
                (family for family in families if family in available),
                "TkDefaultFont",
            )

        # Humanist system faces: Segoe UI Variable on Windows 11, Avenir Next
        # on macOS, then common Linux UI families. Optical-size families carry
        # their own semibold weight; older fallbacks synthesize it with bold.
        display = pick(
            "Segoe UI Variable Display Semib",
            "Avenir Next Demi Bold",
            "Segoe UI Semibold",
        )
        strong = pick(
            "Segoe UI Variable Text Semibold",
            "Avenir Next Medium",
            "Segoe UI Semibold",
        )
        body = pick(
            "Segoe UI Variable Text",
            "Avenir Next",
            "Inter",
            "Cantarell",
            "Noto Sans",
            "Helvetica Neue",
            "Segoe UI",
            "Arial",
            "TkDefaultFont",
        )

        def weighted(family: str) -> tuple[str, str]:
            if family == "TkDefaultFont":
                return body, "bold"
            return family, "normal"

        display, display_weight = weighted(display)
        strong, strong_weight = weighted(strong)
        self.fonts = {
            # Headline numbers in the Metrics KEYSTROKES strip (24px at 100%).
            "stat": tkfont.Font(
                self.window,
                family=display,
                size=18,
                weight=display_weight,
            ),
            "section": tkfont.Font(
                self.window,
                family=display,
                size=14,
                weight=display_weight,
            ),
            "control": tkfont.Font(
                self.window,
                family=strong,
                size=11,
                weight=strong_weight,
            ),
            "body": tkfont.Font(
                self.window,
                family=body,
                size=11,
            ),
            # Unselected nav rows; the selected one uses "control".
            "nav": tkfont.Font(
                self.window,
                family=body,
                size=11,
            ),
            "small": tkfont.Font(
                self.window,
                family=body,
                size=10,
            ),
            "tiny": tkfont.Font(
                self.window,
                family=body,
                size=9,
            ),
            "button": tkfont.Font(
                self.window,
                family=strong,
                size=11,
                weight=strong_weight,
            ),
            "symbol": tkfont.Font(
                self.window,
                family=pick(
                    "Apple Symbols",
                    "Segoe UI Symbol",
                    "Noto Sans Symbols",
                    body,
                ),
                size=12,
            ),
        }

    @staticmethod
    def _label_for(mapping: dict[str, str], value: str) -> str:
        return next(
            (label for label, stored in mapping.items() if stored == value),
            next(iter(mapping)),
        )

    def _configure_styles(self) -> None:
        style = ttk.Style(self.window)
        themes = style.theme_names()
        if "clam" in themes:
            style.theme_use("clam")

        self.combobox_style = "Cat.TCombobox"
        self.scale_style = "Cat.Horizontal.TScale"
        self.scrollbar_style = "Cat.Vertical.TScrollbar"
        self.primary_button_style = "Cat.Accent.TButton"
        self.secondary_button_style = "Cat.TButton"
        style.configure(
            "Cat.TRadiobutton",
            background=self.CARD,
            foreground=self.INK,
            indicatorcolor=self.BLUSH,
            font=self.fonts["control"],
            padding=(0, 4),
        )
        style.map(
            "Cat.TRadiobutton",
            background=[("active", self.CARD)],
            foreground=[("disabled", self.MUTED)],
            indicatorcolor=[
                ("selected", self.ACCENT),
                ("active", self.PEACH),
                ("!selected", self.BLUSH),
            ],
        )
        style.configure(
            "Cat.TCombobox",
            padding=7,
            fieldbackground=self.BLUSH,
            background=self.BLUSH,
            foreground=self.INK,
            bordercolor=self.BORDER,
            lightcolor=self.BORDER,
            darkcolor=self.BORDER,
            arrowcolor=self.ACCENT_DARK,
            font=self.fonts["body"],
        )
        style.map(
            "Cat.TCombobox",
            fieldbackground=[("readonly", self.BLUSH)],
            selectbackground=[("readonly", self.BLUSH)],
            selectforeground=[("readonly", self.INK)],
        )
        style.configure(
            "Cat.Horizontal.TScale",
            background=self.ACCENT,
            troughcolor="#E8D8D0",
            bordercolor=self.CARD,
            lightcolor="#E8D8D0",
            darkcolor="#D9C5BC",
            sliderthickness=18,
            sliderlength=18,
            sliderrelief="flat",
            gripcount=0,
        )
        # A slim, arrowless thumb in a quiet neutral; it darkens to ink only
        # while hovered, dragged, or keyboard focused.
        style.layout(self.scrollbar_style, [(
            "Vertical.Scrollbar.trough",
            {"sticky": "ns", "children": [
                ("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"}),
            ]},
        )])
        style.configure(
            self.scrollbar_style, background=self.SCROLL_THUMB, troughcolor=self.BACKGROUND,
            bordercolor=self.BACKGROUND, lightcolor=self.SCROLL_THUMB,
            darkcolor=self.SCROLL_THUMB, gripcount=0, arrowsize=10, relief="flat")
        hovered = [("pressed", self.INK), ("active", self.MUTED), ("focus", self.INK)]
        style.map(self.scrollbar_style, background=hovered, lightcolor=hovered,
                  darkcolor=hovered)
        style.configure(
            "Cat.TButton",
            background=self.CARD,
            foreground=self.INK,
            bordercolor=self.INK,
            lightcolor=self.CARD,
            darkcolor=self.INK,
            font=self.fonts["button"],
            padding=(14, 8),
            relief="raised",
            borderwidth=2,
        )
        style.map(
            "Cat.TButton",
            background=[
                ("active", self.PEACH),
                ("pressed", self.BLUSH),
                ("disabled", self.BLUSH),
            ],
            foreground=[("disabled", self.MUTED)],
            relief=[("pressed", "sunken"), ("!pressed", "raised")],
        )
        style.configure(
            "Cat.Accent.TButton",
            background=self.ACCENT,
            foreground=self.INK,
            bordercolor=self.INK,
            lightcolor=self.ACCENT,
            darkcolor=self.INK,
            font=self.fonts["button"],
            padding=(14, 8),
            relief="raised",
            borderwidth=2,
        )
        style.map(
            "Cat.Accent.TButton",
            background=[
                ("active", self.PEACH),
                ("pressed", self.PEACH),
                ("disabled", "#E9E3DC"),
            ],
            foreground=[("disabled", self.MUTED)],
            relief=[("pressed", "sunken"), ("!pressed", "raised")],
        )

    def _load_preview_frames(
        self, icon_path: str | None,
        variants: tuple[str, ...] | None = None,
        poses: tuple[str, ...] | None = None,
    ) -> None:
        if not icon_path:
            return
        assets_root = Path(icon_path).parent
        # One render per pose serves both the 148px shelf preview and the
        # smaller rail stage.
        render_size = max(148, self._rail_art_size())
        for variant in (variants or CAT_VARIANTS):
            vector_frames = self._preview_frames.setdefault(variant, {})
            rail_frames = self._rail_preview_frames.setdefault(variant, {})
            for name in (poses or ("idle", "tap-left", "tap-right", "excited")):
                image = load_frame(
                    assets_root, variant, name, render_size,
                    **self._selected_outfit(),
                )
                vector_frames[name] = ImageTk.PhotoImage(
                    self._resized_art(image, 148),
                    master=self.window,
                )
                rail_frames[name] = ImageTk.PhotoImage(
                    self._resized_art(image, self._rail_art_size()),
                    master=self.window,
                )
            self._preview_frames[variant] = vector_frames
            self._rail_preview_frames[variant] = rail_frames

    @staticmethod
    def _resized_art(image: Image.Image, size: int) -> Image.Image:
        if image.size == (size, size):
            return image
        return image.resize((size, size), getattr(Image, "Resampling", Image).LANCZOS)

    def _rail_art_size(self) -> int:
        # The cat art is square; the short stage's height bounds it.
        return max(1, self.RAIL_STAGE_HEIGHT - self.RAIL_STAGE_INSET * 2)

    def _scroll_from_keyboard(self, event) -> str:
        commands = {"Up": (-1, "units"), "Down": (1, "units"),
                    "Prior": (-1, "pages"), "Next": (1, "pages")}
        if event.keysym in commands:
            self.scroll_canvas.yview_scroll(*commands[event.keysym])
        elif event.keysym == "Home":
            self.scroll_canvas.yview_moveto(0.0)
        elif event.keysym == "End":
            self.scroll_canvas.yview_moveto(1.0)
        return "break"

    def _close_from_chrome(self) -> None:
        self.close()

    def _toggle_maximize(self) -> None:
        self._window_chrome.toggle_maximize()
        self.title_bar.set_maximized(self._window_chrome.is_maximized())

    def _begin_window_drag(self, event) -> None:
        # The title bar's top edge belongs to the resize border.
        if self._window_chrome.resize_edge(event.x_root, event.y_root) is None:
            self._window_chrome.begin_drag(event)

    def _show_resize_cursor(self, event) -> None:
        hit = self._window_chrome.resize_edge(event.x_root, event.y_root)
        cursor = self._window_chrome.RESIZE_CURSORS.get(hit, "")
        if str(self.window.cget("cursor")) != cursor:
            self.window.configure(cursor=cursor)

    def _begin_window_resize(self, event) -> str | None:
        hit = self._window_chrome.resize_edge(event.x_root, event.y_root)
        if hit is None:
            return None
        self._window_chrome.begin_resize(hit, event)
        return "break"

    def _drag_window(self, event) -> None:
        # Windows owns the modal move loop, including snap and drag-to-restore.
        if not self._window_chrome.hwnd:
            self.title_bar.drag_move(event)

    def _keep_light_title_bar(self, event=None) -> None:
        """Keep the native macOS title bar light above the cream window.

        In Dark Mode Aqua would otherwise draw a charcoal bar, where the
        Windows themed title bar shares the window's light surface.
        """
        if event is not None and event.widget is not self.window:
            return
        try:
            self.window.tk.call(
                "::tk::unsupported::MacWindowStyle", "appearance",
                self.window._w, "aqua",
            )
        except tk.TclError:
            pass  # Older Tk keeps the system appearance.

    def _sync_window_chrome(self, event) -> None:
        if event.widget is self.window and not getattr(self, "_chrome_failed", False):
            self._window_chrome.minimum_size = self.window.minsize()
            if not self._window_chrome.install():
                self._chrome_failed = True
                self.window.overrideredirect(False)
                self.title_bar.pack_forget()
                return
            self.title_bar.set_maximized(self._window_chrome.is_maximized())

    def _build(self) -> None:
        self._window_chrome = NativeWindowChrome(self.window)
        self.title_bar = ThemedTitleBar(
            self.window, on_minimize=self._window_chrome.minimize,
            on_toggle_maximize=self._toggle_maximize, on_close=self._close_from_chrome)
        if sys.platform == "win32":
            self.window.overrideredirect(True)
            self.title_bar.pack(side="top", fill="x")
            for region in (self.title_bar, self.title_bar.title):
                region.bind("<ButtonPress-1>", self._begin_window_drag)
                region.bind("<B1-Motion>", self._drag_window)
            self.window.bind("<Configure>", self._sync_window_chrome, add="+")
            self.window.bind("<Map>", self._sync_window_chrome, add="+")
            # Bound on the toplevel tag, which every child carries, so the
            # border works over whatever widget reaches the window's edge.
            self.window.bind("<Motion>", self._show_resize_cursor, add="+")
            self.window.bind("<ButtonPress-1>", self._begin_window_resize, add="+")
        # Unsupported window systems retain a native frame without duplicate controls.
        self.body = tk.Frame(self.window, background=self.BACKGROUND)
        self.body.pack(fill="both", expand=True)

        self.footer = self._build_footer(self.body)

        self.scroll_host = tk.Frame(
            self.body,
            background=self.BACKGROUND,
        )
        self.scroll_host.pack(side="top", fill="both", expand=True)

        self.scrollbar = ttk.Scrollbar(
            self.scroll_host,
            orient="vertical",
            style=self.scrollbar_style,
            takefocus=True,
        )
        self.scrollbar.pack(side="right", fill="y")

        self.scroll_canvas = tk.Canvas(
            self.scroll_host,
            background=self.BACKGROUND,
            highlightthickness=0,
            yscrollcommand=self.scrollbar.set,
        )
        self.scroll_canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.configure(command=self.scroll_canvas.yview)
        for key in ("Up", "Down", "Prior", "Next", "Home", "End"):
            self.scrollbar.bind(f"<KeyPress-{key}>", self._scroll_from_keyboard)

        self.scroll_content = tk.Frame(
            self.scroll_canvas,
            background=self.BACKGROUND,
        )
        self._scroll_content_id = self.scroll_canvas.create_window(
            (0, 0),
            window=self.scroll_content,
            anchor="nw",
        )
        self.scroll_content.bind(
            "<Configure>",
            self._on_content_configure,
        )
        self.scroll_canvas.bind(
            "<Configure>",
            self._on_canvas_configure,
        )
        # The Metrics chart trims itself to the viewport height it is given.
        self.scroll_canvas.bind(
            "<Configure>",
            lambda _event: self._schedule_metrics_chart_fit(),
            add="+",
        )
        self.window.bind(
            "<MouseWheel>",
            self._on_mouse_wheel,
            add="+",
        )
        try:
            # Tk 8.7+ reports macOS trackpad travel separately from wheels.
            self.window.bind(
                "<TouchpadScroll>",
                self._on_touchpad_scroll,
                add="+",
            )
        except tk.TclError:
            pass
        self.window.bind(
            "<Button-4>",
            self._on_mouse_wheel,
            add="+",
        )
        self.window.bind(
            "<Button-5>",
            self._on_mouse_wheel,
            add="+",
        )

        self._build_page_switcher(self.scroll_host, self.scroll_content)
        self.scroll_content.grid_columnconfigure(0, weight=1)
        self.scroll_content.grid_rowconfigure(0, weight=1)

        self.columns = tk.Frame(self.page_host, background=self.BACKGROUND)
        self.columns.pack(fill="x")
        self.columns.grid_columnconfigure(0, weight=1)
        self.settings_rows: list[tk.Frame] = []
        self.settings_section_titles: list[str] = []
        self._settings_built = False

        self._page_views: dict[str, tk.Misc] = {"Settings": self.columns}
        self._page_factories: dict[str, Callable[[], tk.Misc]] = {
            "Metrics": self._create_metrics_page,
            "Wardrobe": self._create_wardrobe_page,
            "About": self._create_about_page,
        }
        self._build_mix_it_up_pill()
        self._refresh_usage_metrics()
        self._build_settings_loader()

    def _build_settings_loader(self) -> None:
        # Placed over the page area rather than packed into it, so the cards
        # build and the window resizes underneath, out of sight.
        self.settings_loader = tk.Frame(self.scroll_host, background=self.BACKGROUND)
        center = tk.Frame(self.settings_loader, background=self.BACKGROUND)
        center.place(relx=.5, rely=.4, anchor="center")
        dpi_scale = float(self.window.tk.call("tk", "scaling")) / (96 / 72)
        size = max(24, round(self.LOADER_SIZE * dpi_scale))
        stroke = max(3, round(size / 9))
        inset = stroke / 2 + 1
        self.settings_loader_spinner = tk.Canvas(
            center, width=size, height=size,
            background=self.BACKGROUND, highlightthickness=0,
        )
        self.settings_loader_spinner.pack()
        box = (inset, inset, size - inset, size - inset)
        self.settings_loader_spinner.create_oval(
            *box, outline=self.TRACK, width=stroke,
        )
        self._loader_arc = self.settings_loader_spinner.create_arc(
            *box, start=90, extent=-110, style="arc",
            outline=self.ACCENT, width=stroke,
        )
        tk.Label(
            center, text="Loading settings…",
            background=self.BACKGROUND, foreground=self.MUTED,
            font=self.fonts["small"],
        ).pack(pady=(12, 0))
        self._show_settings_loader()

    def _show_settings_loader(self) -> None:
        if self._settings_loaded or self.settings_loader.winfo_manager():
            return
        # The extra width reaches over the scrollbar beside the canvas, which
        # otherwise flickers on and off as the cards land.
        self.settings_loader.place(
            in_=self.scroll_canvas, x=0, y=0, relwidth=1, relheight=1,
            width=self.scrollbar.winfo_reqwidth(),
        )
        self.settings_loader.lift()
        self._loader_shown_at = time.monotonic()
        self._spin_settings_loader()

    def _spin_settings_loader(self) -> None:
        self._loader_after_id = None
        if not self.settings_loader.winfo_manager():
            return
        if self.animations.get():
            # The arc chases its own tail: the head turns steadily while the
            # length breathes, so the motion never reads as a static wheel.
            self._loader_phase += 1
            start = 90 - self._loader_phase * 9
            extent = -(150 + 100 * math.sin(self._loader_phase * .09))
            self.settings_loader_spinner.itemconfigure(
                self._loader_arc, start=start % 360, extent=extent,
            )
            self._loader_after_id = self.window.after(
                self.LOADER_FRAME_MS, self._spin_settings_loader,
            )

    def _hide_settings_loader(self) -> None:
        for name in ("_loader_after_id", "_loader_reveal_after_id"):
            pending = getattr(self, name)
            if pending is not None:
                self.window.after_cancel(pending)
                setattr(self, name, None)
        self.settings_loader.place_forget()

    def _finish_settings_hydration(self) -> None:
        self._shelves_after_id = None
        self._settings_loaded = True
        self._settle_signature = None
        self._settle_deadline = time.monotonic() + self.SETTLE_TIMEOUT_MS / 1000
        self._check_layout_settled()

    def _check_layout_settled(self) -> None:
        # The cards reflow on <Configure> events, which only the event loop
        # delivers, so the window needs a few turns to reach its final size.
        # Fitting and polling here, out of sight, until neither the window
        # nor the content changes keeps those steps off screen.
        self._settle_after_id = None
        if not self._startup_fit_disarmed:
            self._fit_hydrated_content()
        signature = (self.window.geometry(), self.scroll_canvas.bbox("all"))
        settled = signature == self._settle_signature
        if not settled and time.monotonic() < self._settle_deadline:
            self._settle_signature = signature
            self._settle_after_id = self.window.after(
                self.SETTLE_FRAME_MS, self._check_layout_settled,
            )
            return
        self._startup_fit_remaining = 0
        if not self._window_revealed:
            # Still transparent: the page is whole, so skip the loader.
            self._hide_settings_loader()
            self._reveal_window()
        else:
            elapsed = (time.monotonic() - self._loader_shown_at) * 1000
            remaining = max(0, round(self.LOADER_MIN_VISIBLE_MS - elapsed))
            self._loader_reveal_after_id = self.window.after(remaining, self._reveal_settings)

    def _set_window_alpha(self, alpha: float) -> None:
        try:
            self.window.attributes("-alpha", alpha)
        except tk.TclError:
            pass

    def _reveal_window_with_loader(self) -> None:
        self._loader_delay_after_id = None
        # Once the cards exist the settle check reveals the page itself;
        # showing the loader now would flash it for a frame.
        if not self._window_revealed and not self._settings_loaded:
            self._reveal_window()

    def _reveal_window(self) -> None:
        if self._window_revealed:
            return
        self._window_revealed = True
        if self._loader_delay_after_id is not None:
            self.window.after_cancel(self._loader_delay_after_id)
            self._loader_delay_after_id = None
        # Paint everything while still transparent, so the first visible
        # frame is the finished one rather than an unpainted rectangle.
        self.window.update_idletasks()
        # The loader's minimum time counts from when it can first be seen.
        self._loader_shown_at = time.monotonic()
        if self._preview_hydration_paused:
            self._preview_hydration_paused = False
            self._preview_hydration_after_id = self.window.after_idle(self._hydrate_preview_step)
        if self.animations.get():
            self._window_fade_step = 0
            self._fade_window_in()
        else:
            self._set_window_alpha(1.0)

    def _fade_window_in(self) -> None:
        self._window_fade_after_id = None
        self._window_fade_step += 1
        progress = min(1.0, self._window_fade_step / self.WINDOW_FADE_STEPS)
        # Ease out: most of the change lands early, so it never feels slow.
        self._set_window_alpha(1 - (1 - progress) ** 2)
        if progress < 1:
            self._window_fade_after_id = self.window.after(
                self.WINDOW_FADE_FRAME_MS, self._fade_window_in,
            )

    def _reveal_settings(self) -> None:
        self._loader_reveal_after_id = None
        self._hide_settings_loader()

    def _start_hydration(self, _event: tk.Event[tk.Misc]) -> None:
        if self._startup_hydration_started:
            return
        self._startup_hydration_started = True
        # Queued first, so all three cards build before the first cat pose.
        self._shelves_after_id = self.window.after_idle(self._build_settings_shelves)
        self._start_preview_hydration()

    def _start_preview_hydration(self) -> None:
        # Cat previews render one pose per idle turn, between the hidden
        # settle checks rather than ahead of the cards.
        if self._preview_hydration_started:
            return
        self._preview_hydration_started = True
        self._preview_hydration_after_id = self.window.after_idle(self._hydrate_preview_step)

    def _build_settings_shelves(self) -> None:
        self._shelves_after_id = None
        if self.active_page.get() != "Settings":
            return
        if not self._settings_built:
            self._settings_built = True
            self._build_settings_sections(self.columns)
            self._invalidate_scrollbar_reflow()
            self._display_preview()
        self._finish_settings_hydration()

    def _fit_hydrated_content(self) -> None:
        self._shelves_after_id = None
        bounds = self.scroll_canvas.bbox("all")
        if bounds is None:
            return
        available = self.window.winfo_screenheight() - self.SCREEN_VERTICAL_MARGIN
        maximum_height = self.window.maxsize()[1]
        if maximum_height > 0:
            available = min(available, maximum_height)
        chrome_height = self.title_bar.winfo_reqheight() if self.title_bar.winfo_manager() else 0
        required = (bounds[3] - bounds[1] + self.footer.winfo_reqheight()
                    + sum(self.FOOTER_VERTICAL_PADDING) + self.FOOTER_RULE_HEIGHT + chrome_height)
        # Only startup sizing calls this, while the window is still ours to
        # size. Measuring from the preferred height rather than the current
        # one lets the window shrink back after the page was briefly taller
        # mid-build (its cards reflow as they land).
        desired = min(available, max(min(self.PREFERRED_HEIGHT, available), required))
        width = self.window.winfo_width()
        x = max(4, (self.window.winfo_screenwidth() - width) // 2)
        y = max(4, (self.window.winfo_screenheight() - desired - 32) // 2)
        self._last_fitted_window_height = desired
        self.window.geometry(f"{width}x{desired}+{x}+{y}")

    def _reward_palette(self) -> dict[str, str]:
        return {"background": self.BACKGROUND, "card": self.CARD, "peach": self.PEACH,
                "ink": self.INK, "muted": self.MUTED, "accent": self.ACCENT,
                "accent_dark": self.ACCENT_DARK, "border": self.BORDER}

    def _create_metrics_page(self) -> tk.Misc:
        self._build_metrics_page(self.page_host)
        return self.metrics_page

    def _create_wardrobe_page(self) -> tk.Misc:
        self.wardrobe = WardrobeView(
            self.page_host, assets_root=self._assets_root,
            slots=self.outfit_vars, unlocked=self.unlocked_accessories,
            on_change=self._refresh_outfit_preview,
            palette=self._reward_palette(), fonts=self.fonts,
            on_content_change=self._invalidate_scrollbar_reflow,
            on_try_on=self._try_on_outfit, metrics=lambda: self.usage_metrics)
        self.wardrobe.update_unlocks(self.unlocked_accessories, tuple(
            ACCESSORY_BY_ID[item] for item in self._pending_wardrobe_new_ids))
        self._pending_wardrobe_new_ids.clear()
        self._display_preview()
        return self.wardrobe

    def _create_about_page(self) -> tk.Misc:
        """Links that open in the browser, and a box for unlock codes."""
        self.about_page = page = tk.Frame(self.page_host, background=self.BACKGROUND)
        padx = self._scaled(self.ROW_PADX) - self.PANEL_SIDE_GAP
        links = self._section(page, ABOUT_SECTION)
        self.about_links: dict[str, LinkRow] = {}
        for index, (label, url, icon) in enumerate(ABOUT_LINKS):
            if index:
                self._divider(links).pack(fill="x")
            gaps = (self.PANEL_TOP_GAP if index == 0 else 0,
                    self.PANEL_BOTTOM_GAP if index == len(ABOUT_LINKS) - 1 else 0)
            row = self.about_links[label] = LinkRow(
                links, text=label, icon=icon, command=lambda url=url: webbrowser.open(url),
                palette=self._reward_palette(), focus=self.FOCUS, font=self.fonts["body"],
                height=max(self._scaled(self.ROW_HEIGHT),
                           self.fonts["body"].metrics("linespace") + 16) - sum(gaps),
                padx=padx, scale=self._scaled, gaps=gaps,
            )
            row.pack(fill="x")
        if self._on_redeem_code is not None:
            codes = tk.Frame(self._section(page, CODE_SECTION), background=self.CARD)
            codes.pack(fill="x", padx=padx, pady=(8, 10))
            wrapped = [tk.Label(
                codes, text=CODE_PROMPT, font=self.fonts["body"], background=self.CARD,
                foreground=self.INK, anchor="w", justify="left", borderwidth=0, padx=0, pady=0,
            )]
            wrapped[0].pack(fill="x")
            row = tk.Frame(codes, background=self.CARD)
            row.pack(fill="x", pady=(8, 0))
            self.code_text = tk.StringVar(master=self.window, value="")
            self.code_entry = tk.Entry(
                row, textvariable=self.code_text, font=self.fonts["body"], width=18,
                relief="flat", borderwidth=0, background=self.BACKGROUND,
                foreground=self.INK, insertbackground=self.INK,
                highlightthickness=2, highlightbackground=self.BORDER,
                highlightcolor=self.FOCUS,
            )
            self.code_entry.pack(side="left", ipady=5, ipadx=6)
            self.code_entry.bind("<Return>", self._redeem_code_from_key)
            self.code_entry.bind("<KP_Enter>", self._redeem_code_from_key)
            self.redeem_button = RoundedAction(
                row, text=CODE_ACTION, command=self._redeem_code,
                style=self.primary_button_style, cursor=BUTTON_CURSOR, takefocus=True,
            )
            self.redeem_button.pack(side="left", padx=(10, 0))
            self.code_feedback = tk.StringVar(master=self.window, value="")
            wrapped.append(tk.Label(
                codes, textvariable=self.code_feedback, font=self.fonts["small"],
                background=self.CARD, foreground=self.MUTED, anchor="w", justify="left",
                borderwidth=0, padx=0, pady=0,
            ))
            wrapped[-1].pack(fill="x", pady=(6, 0))

            def rewrap(event: tk.Event[tk.Misc]) -> None:
                for label in wrapped:
                    label.configure(wraplength=max(120, event.width))

            codes.bind("<Configure>", rewrap, add="+")
        return page

    def _redeem_code_from_key(self, _event: tk.Event[tk.Misc]) -> str:
        self._redeem_code()
        return "break"

    def _redeem_code(self) -> None:
        """Hand the typed code to the app and say what it did."""
        if self._on_redeem_code is None:
            return
        result = self._on_redeem_code(self.code_text.get())
        status = getattr(result, "status", "unknown")
        names = tuple(item.name for item in getattr(result, "items", ()))
        self.code_feedback.set(code_message(status, names))
        if status == "unlocked":
            self.code_text.set("")
        self._invalidate_scrollbar_reflow()

    def _ensure_page(self, label: str) -> tk.Misc:
        if label not in self._page_views:
            self._page_views[label] = self._page_factories[label]()
        return self._page_views[label]

    def _hydrate_preview_step(self) -> None:
        self._preview_hydration_after_id = None
        if not self._preview_queue:
            return
        item = self._preview_queue.pop(0)
        variant, pose = item
        try:
            self._load_preview_frames(self._preview_icon_path, (variant,), (pose,))
            self._display_preview()
        except Exception:
            # Parser, rasterizer, Pillow, and Tk failures use different error
            # types. Keep this optional rendering boundary recoverable.
            self._preview_errors.add(item)
            attempts = self._preview_attempts.get(item, 0) + 1
            self._preview_attempts[item] = attempts
            # One automatic retry, behind other poses, keeps a failed renderer
            # from monopolizing Tk's idle queue. Further retries are explicit.
            if attempts < 2:
                self._preview_queue.append(item)
        else:
            self._preview_errors.discard(item)
            self._preview_attempts.pop(item, None)
        finally:
            self._refresh_preview_error()
            if self._preview_queue and self._preview_waits_for_reveal():
                # Tk lays out geometry on the same idle queue, so the other
                # cats would slow the hidden settle. _reveal_window resumes.
                self._preview_hydration_paused = True
            elif self._preview_queue:
                self._preview_hydration_after_id = self.window.after_idle(self._hydrate_preview_step)

    def _preview_waits_for_reveal(self) -> bool:
        # The shown cat's poses render first, so the window never opens on
        # a text placeholder; every other cat can wait until it is visible.
        return (not self._window_revealed
                and self._preview_queue[0][0] != self._preview_first_variant)

    def _refresh_preview_error(self) -> None:
        if bool(self._preview_errors) != bool(self.preview_error_surface.winfo_manager()):
            self._invalidate_scrollbar_reflow()
        if self._preview_errors:
            self.preview_error_text.set("Some cat previews couldn't load.")
            self.preview_error_surface.grid(
                row=4, column=0, sticky="ew", pady=(12, 0),
                padx=(self.RAIL_PADDING, self.RAIL_PADDING - 1),
            )
        else:
            self.preview_error_text.set("")
            self.preview_error_surface.grid_remove()

    def _retry_preview_hydration(self) -> None:
        for item in sorted(self._preview_errors):
            self._preview_attempts.pop(item, None)
            if item not in self._preview_queue:
                self._preview_queue.append(item)
        if self._preview_queue and self._preview_hydration_after_id is None:
            self._preview_hydration_after_id = self.window.after_idle(self._hydrate_preview_step)

    def _build_page_switcher(self, rail_parent: tk.Frame, page_parent: tk.Frame) -> None:
        stage_width = self.RAIL_WIDTH - self.RAIL_PADDING * 2
        stage_height = self.RAIL_STAGE_HEIGHT
        # A flat sidebar, divided from the page by a hairline on its right.
        # Pinned outside the scrolling page so the cat is always in view.
        self.page_switcher = tk.Frame(rail_parent, background=self.BORDER)
        self.page_switcher.pack(side="left", fill="y", before=self.scroll_canvas)
        # The hairline is part of RAIL_WIDTH, so the right padding gives it a pixel.
        tabs = self.rail_content = tk.Frame(
            self.page_switcher, background=self.BACKGROUND,
            padx=0, pady=14,
        )
        tabs.pack(side="left", fill="both", expand=True, padx=(0, 1))
        tabs.grid_columnconfigure(0, weight=1)
        rail_padx = (self.RAIL_PADDING, self.RAIL_PADDING - 1)
        nav = tk.Frame(tabs, background=self.BACKGROUND)
        nav.grid(row=1, column=0, sticky="ew", padx=rail_padx)
        nav.grid_columnconfigure(0, weight=1)
        # Native radio chrome can add a pixel or two around the drawn face;
        # leave room for it so every row spans exactly the stage's width.
        probe_image = tk.PhotoImage(master=self.window, width=10, height=10)
        probe = tk.Radiobutton(nav, image=probe_image, indicatoron=False,
                               borderwidth=0, highlightthickness=0, padx=0, pady=0)
        chrome = max(0, probe.winfo_reqwidth() - 10)
        probe.destroy()
        self.page_host = tk.Frame(page_parent, background=self.BACKGROUND)
        self.page_host.grid(row=0, column=0, sticky="nsew", padx=20, pady=10)
        self.page_buttons: dict[str, tk.Radiobutton] = {}
        for index, label in enumerate(self.PAGE_LABELS):
            # Sized in the selected (semibold) face, the widest a label gets.
            button = RoundedChoice(
                nav,
                text=label,
                variable=self.active_page,
                value=label,
                command=self._switch_page,
                indicatoron=False,
                relief="flat",
                borderwidth=0,
                highlightthickness=2,
                highlightbackground=self.BORDER,
                highlightcolor=self.FOCUS,
                background=self.BACKGROUND,
                selectcolor=self.ACCENT,
                activebackground=self.PEACH,
                activeforeground=self.INK,
                foreground=self.INK,
                font=self.fonts["control"],
                padx=12,
                pady=9,
                cursor=BUTTON_CURSOR,
                takefocus=True,
                min_width=stage_width - chrome,
                variant="ghost",
                icon=label.lower(),
                align="left",
            )
            button.grid(row=index, column=0, sticky="ew", pady=(0 if index == 0 else 4, 0))
            self.page_buttons[label] = button
        # At high scaling a label can outgrow the default row; every row then
        # takes the widest one's width, and the stage widens to match.
        row_width = max(button._size[0] for button in self.page_buttons.values())
        for button in self.page_buttons.values():
            button.set_min_width(row_width)
        stage_width = row_width + chrome
        self.rail_preview = tk.Canvas(
            tabs,
            width=stage_width,
            height=stage_height,
            background=self.BACKGROUND,
            highlightthickness=0,
        )
        self.rail_preview.grid(row=0, column=0, sticky="w", padx=rail_padx, pady=(0, 10))
        self._draw_rail_stage(stage_width, stage_height)
        self._rail_preview_image = self.rail_preview.create_image(stage_width // 2, stage_height // 2)
        # A text placeholder identifies the current cat before vector rendering.
        placeholder = self.cat_style.get()
        if CAT_STYLE_LABELS.get(placeholder) == "alternate":
            placeholder = self._label_for(CAT_STYLE_LABELS, self._preview_variant)
        self._rail_preview_placeholder = self.rail_preview.create_text(
            stage_width // 2, stage_height // 2, text=placeholder, width=stage_width - 16,
            fill=self.MUTED, font=self.fonts["small"], justify="center",
        )
        self.rail_preview.bind("<Map>", self._start_hydration, add="+")
        self.preview_error_surface = tk.Frame(tabs, background=self.BACKGROUND)
        self.preview_error_text = tk.StringVar(master=self.window, value="")
        tk.Label(
            self.preview_error_surface, textvariable=self.preview_error_text,
            background=self.BACKGROUND, foreground=self.INK,
            font=self.fonts["small"], wraplength=stage_width,
            justify="left", anchor="w",
        ).pack(fill="x", pady=(0, 6))
        self.preview_retry_button = RoundedAction(
            self.preview_error_surface, text="Retry previews",
            command=self._retry_preview_hydration,
            style=self.secondary_button_style, takefocus=True,
        )
        self.preview_retry_button.pack(anchor="w")
        self._refresh_page_buttons()

    PAGE_LABELS = ("Settings", "Metrics", "Wardrobe", "About")
    RAIL_WIDTH = 176
    RAIL_PADDING = 12
    RAIL_STAGE_HEIGHT = 96
    RAIL_STAGE_RADIUS = 12

    def _draw_rail_stage(self, width: int, height: int) -> None:
        """The stage behind the rail cat: a peach card with soft corners."""
        scale = 4
        image = Image.new("RGB", (width * scale, height * scale), self.BACKGROUND)
        ImageDraw.Draw(image).rounded_rectangle(
            (0, 0, width * scale - 1, height * scale - 1),
            radius=self.RAIL_STAGE_RADIUS * scale, fill=self.PEACH,
        )
        image = image.resize((width, height), getattr(Image, "Resampling", Image).LANCZOS)
        self._rail_stage_image = ImageTk.PhotoImage(image, master=self.window)
        self.rail_preview.create_image(0, 0, image=self._rail_stage_image, anchor="nw", tags="stage")
        self.rail_preview.tag_lower("stage")

    def _refresh_page_buttons(self) -> None:
        selected = self.active_page.get()
        for label, button in self.page_buttons.items():
            is_selected = label == selected
            button.configure(
                background=self.BACKGROUND,
                selectcolor=self.ACCENT,
                foreground=self.ACCENT_DARK if is_selected else self.INK,
                font=self.fonts["control" if is_selected else "nav"],
                highlightbackground=self.FOCUS if is_selected else self.BORDER,
            )

    def show_page(self, label: str) -> None:
        """Bring ``label``'s page forward, as choosing it in the rail does."""
        self.active_page.set(label)
        self._switch_page()

    def _switch_page(self) -> None:
        self._invalidate_scrollbar_reflow()
        selected = self.active_page.get()
        self._startup_fit_disarmed = True
        self._startup_fit_remaining = 0
        if selected != "Settings":
            # Other pages build at once; only the settings cards need covering.
            self._hide_settings_loader()
            self._reveal_window()
        else:
            self._show_settings_loader()
            if (self._startup_hydration_started and self._shelves_after_id is None
                    and not self._settings_built):
                self._shelves_after_id = self.window.after_idle(self._build_settings_shelves)
        self._refresh_page_buttons()
        for page in self._page_views.values():
            page.pack_forget()
        self._try_on_outfit(None)
        self._show_mix_it_up_pill(selected == "Wardrobe")
        self._ensure_page(selected).pack(fill="x")
        if selected == "Metrics":
            self._refresh_usage_metrics()
            self._schedule_metrics_chart_fit()
        elif selected == "Wardrobe":
            self.wardrobe.refresh_progress()
        self.scroll_canvas.yview_moveto(0)
        if self._scroll_sync_after_id is not None:
            self.window.after_cancel(self._scroll_sync_after_id)
        self._scroll_sync_after_id = self.window.after_idle(self._sync_scrollbar_visibility)

    # "Mix it up" is an experiment: a small pill on the rail cat's stage,
    # on the Wardrobe page only. Removing it takes this builder, the show
    # method below and their two calls.
    MIX_PILL_MARGIN = 6

    def _build_mix_it_up_pill(self) -> None:
        font = tkfont.Font(self.window, font=self.fonts["tiny"])
        font.configure(weight="bold")
        icon = font.metrics("ascent") - 1
        height = font.metrics("linespace") + 8
        width = 9 + icon + 5 + font.measure("Mix it up") + 11
        pill = self.mix_it_up_pill = tk.Canvas(
            self.rail_preview, width=width, height=height, background=self.PEACH,
            highlightthickness=0, borderwidth=0, takefocus=True, cursor=BUTTON_CURSOR,
        )
        looks = {"hover": False, "focus": False, "pressed": False, "images": []}

        def draw() -> None:
            scale = 4
            fill = blend(self.ACCENT, "#FFFFFF", 0.3) if looks["hover"] else self.ACCENT
            edge = self.FOCUS if looks["focus"] else blend(self.ACCENT, self.ACCENT_DARK, 0.35)
            face = Image.new("RGB", (width * scale, height * scale), self.PEACH)
            ImageDraw.Draw(face).rounded_rectangle(
                (0, 0, width * scale - 1, height * scale - 1), radius=height * scale // 2,
                fill=fill, outline=edge, width=scale,
            )
            # A die drawn as a rounded square with five pips.
            die = Image.new("RGBA", (icon * scale, icon * scale), (0, 0, 0, 0))
            pen = ImageDraw.Draw(die)
            side = icon * scale
            pen.rounded_rectangle((scale // 2, scale // 2, side - scale, side - scale),
                                  radius=side // 4, outline=self.ACCENT_DARK, width=scale + scale // 2)
            pip = side * 0.09
            for fx, fy in ((.3, .3), (.7, .3), (.5, .5), (.3, .7), (.7, .7)):
                pen.ellipse((side * fx - pip, side * fy - pip, side * fx + pip, side * fy + pip),
                            fill=self.ACCENT_DARK)
            resample = Image.Resampling.LANCZOS
            looks["images"] = [ImageTk.PhotoImage(face.resize((width, height), resample), master=pill),
                               ImageTk.PhotoImage(die.resize((icon, icon), resample), master=pill)]
            shift = 1 if looks["pressed"] else 0
            pill.delete("all")
            pill.create_image(0, 0, anchor="nw", image=looks["images"][0])
            pill.create_image(9, height // 2 + shift, anchor="w", image=looks["images"][1])
            pill.create_text(9 + icon + 5, height // 2 + shift, anchor="w", text="Mix it up",
                             font=font, fill=self.ACCENT_DARK)

        def set_look(name: str, value: bool) -> None:
            looks[name] = value
            draw()

        def release(event: tk.Event[tk.Misc]) -> None:
            was_pressed = looks["pressed"]
            set_look("pressed", False)
            if was_pressed and 0 <= event.x < width and 0 <= event.y < height:
                self._mix_wardrobe()

        def activate(_event: tk.Event[tk.Misc]) -> str:
            self._mix_wardrobe()
            return "break"

        pill.bind("<Enter>", lambda _event: set_look("hover", True))
        pill.bind("<Leave>", lambda _event: set_look("hover", False))
        pill.bind("<FocusIn>", lambda _event: set_look("focus", True))
        pill.bind("<FocusOut>", lambda _event: set_look("focus", False))
        pill.bind("<ButtonPress-1>", lambda _event: set_look("pressed", True))
        pill.bind("<ButtonRelease-1>", release)
        pill.bind("<Return>", activate)
        pill.bind("<space>", activate)
        draw()

    def _show_mix_it_up_pill(self, visible: bool) -> None:
        if visible:
            margin = self.MIX_PILL_MARGIN
            self.mix_it_up_pill.place(relx=1.0, rely=1.0, x=-margin, y=-margin, anchor="se")
        else:
            self.mix_it_up_pill.place_forget()

    def _mix_wardrobe(self) -> None:
        self.wardrobe.mix_it_up()

    def _handle_input_monitoring_action(self) -> None:
        if self._input_monitoring_granted:
            return
        if self._on_request_input_monitoring is not None:
            self._on_request_input_monitoring()

    def set_input_monitoring_status(
        self,
        granted: bool,
        *,
        request_attempted: bool = False,
    ) -> None:
        self._input_monitoring_granted = bool(granted)
        self._invalidate_scrollbar_reflow()
        self._input_monitoring_request_attempted = bool(request_attempted)
        if not hasattr(self, "input_monitoring_button"):
            return
        if granted:
            # Only the green badge remains once the permission is on.
            self.input_monitoring_status_text.set("On")
            self.input_monitoring_button.pack_forget()
            self.input_monitoring_hint.pack_forget()
            self.input_monitoring_badge.pack(side="right")
            return
        stage = "requested" if request_attempted else "start"
        hint = INPUT_MONITORING_HINTS[stage]
        self.input_monitoring_status_text.set(hint)
        self.input_monitoring_hint.configure(text=hint)
        self.input_monitoring_hint.pack(anchor="w", fill="x", pady=(2, 0))
        self.input_monitoring_badge.pack_forget()
        self.input_monitoring_button.configure(
            text=INPUT_MONITORING_ACTIONS[stage],
            state=(
                "normal"
                if self._on_request_input_monitoring is not None
                else "disabled"
            ),
        )
        self.input_monitoring_button.pack(side="right")

    def _build_metrics_page(self, parent: tk.Frame) -> None:
        self.metrics_page = page = tk.Frame(parent, background=self.BACKGROUND)
        self._metrics_chart_full_height = max(
            self.METRICS_CHART_HEIGHT, self.fonts["small"].metrics("linespace") * 12,
        )
        self.metrics_section_titles: list[str] = []

        def section(title: str) -> tk.Frame:
            self.metrics_section_titles.append(title)
            return self._section(page, title)

        self._build_metrics_stats(section("KEYSTROKES"))
        activity = self.metrics_activity_content = section("ACTIVITY")
        self._build_metrics_controls(activity)
        self.metrics_chart = tk.Canvas(
            activity,
            # Full height leaves room for a two-line tooltip at any text
            # scaling; _fit_metrics_chart trims it before the page would scroll.
            height=self._metrics_chart_full_height,
            background=self.CARD,
            highlightthickness=2,
            highlightbackground=self.CARD,
            highlightcolor=self.FOCUS,
            takefocus=True,
        )
        self.metrics_chart.pack(fill="x", padx=self.ROW_PADX - self.PANEL_SIDE_GAP - 2)
        self.metrics_chart.bind(
            "<Configure>",
            lambda _event: self._draw_metrics(),
        )
        self.metrics_chart.bind("<Motion>", self._inspect_metrics_from_pointer)
        self.metrics_chart.bind("<Button-1>", self._focus_metrics_from_pointer)
        self.metrics_chart.bind("<Leave>", self._leave_metrics_chart)
        self.metrics_chart.bind("<FocusIn>", self._focus_metrics_chart)
        self.metrics_chart.bind("<FocusOut>", self._hide_metrics_inspection)
        self.metrics_chart.bind(
            "<Left>",
            lambda event: self._move_metrics_inspection(event, -1),
        )
        self.metrics_chart.bind(
            "<Right>",
            lambda event: self._move_metrics_inspection(event, 1),
        )
        self.metrics_chart.bind(
            "<Home>",
            lambda event: self._jump_metrics_inspection(event, to_end=False),
        )
        self.metrics_chart.bind(
            "<End>",
            lambda event: self._jump_metrics_inspection(event, to_end=True),
        )

    METRICS_CHART_HEIGHT = 272

    def _schedule_metrics_chart_fit(self) -> None:
        if getattr(self, "_metrics_chart_fit_after_id", None) is None and hasattr(self, "metrics_chart"):
            self._metrics_chart_fit_after_id = self.window.after_idle(self._fit_metrics_chart)

    def _fit_metrics_chart(self) -> None:
        """Give the chart what the viewport has left, up to its full height.

        At 100% the page fits with the full chart; with larger text the
        chart gives up height before the page would need to scroll, down to
        a floor that still holds a two-line tooltip and the axis labels.
        """
        self._metrics_chart_fit_after_id = None
        if self.active_page.get() != "Metrics" or not self.metrics_chart.winfo_exists():
            return
        self.window.update_idletasks()
        viewport = self.scroll_canvas.winfo_height()
        if viewport <= 1:
            return
        chart = self.metrics_chart
        current = int(chart.cget("height"))
        others = self.scroll_content.winfo_reqheight() - chart.winfo_reqheight()
        frame = chart.winfo_reqheight() - current
        floor = max(180, self.fonts["small"].metrics("linespace") * 8)
        target = max(floor, min(self._metrics_chart_full_height, viewport - others - frame))
        if target != current:
            chart.configure(height=target)
            # A real content change: let the scrollbar retry hiding.
            self._invalidate_scrollbar_reflow()

    def _build_metrics_stats(self, panel: tk.Frame) -> None:
        """Three totals side by side in one panel, split by hairlines."""
        self.metrics_stats = panel
        self.metrics_stat_labels: dict[str, tk.Label] = {}
        self.metrics_stat_cells: list[tk.Frame] = []
        self.metrics_stat_dividers: list[tk.Frame] = []
        padx = self.ROW_PADX - self.PANEL_SIDE_GAP
        for index, (label, value) in enumerate((
            ("Today", self.metrics_today_text),
            ("Last 7 days", self.metrics_week_text),
            ("All time", self.metrics_total_text),
        )):
            if index:
                self.metrics_stat_dividers.append(
                    tk.Frame(panel, background=self.BORDER, width=1, height=1)
                )
            cell = tk.Frame(panel, background=self.CARD, padx=padx, pady=6)
            tk.Label(
                cell, text=label, background=self.CARD, foreground=self.MUTED,
                font=self.fonts["tiny"], anchor="w", borderwidth=0, padx=0, pady=0,
            ).pack(fill="x")
            number = tk.Label(
                cell, textvariable=value, background=self.CARD, foreground=self.INK,
                font=self.fonts["stat"], anchor="w", borderwidth=0, padx=0, pady=0,
            )
            number.pack(fill="x", pady=(2, 0))
            value.trace_add("write", lambda *_args: self._reflow_metric_stats())
            self.metrics_stat_cells.append(cell)
            self.metrics_stat_labels[label] = number
        self._metric_stats_layout: tuple[object, ...] | None = None
        panel.bind("<Configure>", lambda _event: self._reflow_metric_stats(), add="+")
        self._reflow_metric_stats()

    def _reflow_metric_stats(self) -> None:
        """Keep the totals side by side.

        A number too wide for its third first drops to the smaller heading
        face; only if that still cannot fit do the totals stack.
        """
        panel = self.metrics_stats
        width = panel.winfo_width()
        values = tuple(label.cget("text") for label in self.metrics_stat_labels.values())
        count = len(self.metrics_stat_cells)
        padding = (self.ROW_PADX - self.PANEL_SIDE_GAP) * 2

        def fits(font: tkfont.Font) -> bool:
            widest = max(font.measure(text) for text in values) + padding
            return width <= 1 or widest * count + (count - 1) <= width

        font = next((face for face in (self.fonts["stat"], self.fonts["section"]) if fits(face)), None)
        stacked = font is None
        font = font or self.fonts["stat"]
        layout = (stacked, str(font), width if stacked else None)
        if layout == self._metric_stats_layout:
            return
        self._metric_stats_layout = layout
        for number in self.metrics_stat_labels.values():
            number.configure(font=font)
        self._schedule_metrics_chart_fit()
        for widget in (*self.metrics_stat_cells, *self.metrics_stat_dividers):
            widget.grid_forget()
        for column in range(count * 2 - 1):
            panel.grid_columnconfigure(column, weight=0, uniform="")
        if stacked:
            panel.grid_columnconfigure(0, weight=1)
            for index, cell in enumerate(self.metrics_stat_cells):
                if index:
                    self.metrics_stat_dividers[index - 1].grid(row=index * 2 - 1, column=0, sticky="ew")
                cell.grid(row=index * 2, column=0, sticky="ew")
            wrap = max(1, width - padding)
        else:
            for index, cell in enumerate(self.metrics_stat_cells):
                if index:
                    self.metrics_stat_dividers[index - 1].grid(row=0, column=index * 2 - 1, sticky="ns")
                panel.grid_columnconfigure(index * 2, weight=1, uniform="metric-stats")
                cell.grid(row=0, column=index * 2, sticky="nsew")
            wrap = 0
        for cell in self.metrics_stat_cells:
            for label in cell.winfo_children():
                label.configure(wraplength=wrap)

    def _metrics_tight(self, pixels: int, floor: int) -> int:
        """Spacing that tightens as text grows, so the toolbar keeps to one row."""
        return max(floor, round(pixels / self._ui_scale()))

    def _segmented(
        self,
        parent: tk.Misc,
        variable: tk.Variable,
        choices: tuple[tuple[str, object], ...],
        command: Callable[[], None],
    ) -> tuple[RoundedPanel, dict[object, tk.Radiobutton]]:
        """A compact segmented control: joined choices inside one rounded hairline.

        Native radio buttons keep keyboard and selection behaviour. They sit
        inset from the drawn face (not the canvas edge) far enough that their
        square corners stay inside its rounded ones; the 1px gaps between
        them are the dividers.
        """
        if not hasattr(self, "_segment_blank"):
            # The selected choice is bold; each is sized for its bold label so
            # selection never shifts its neighbours. A blank image lets Tk
            # take that width in pixels rather than characters.
            self._segment_bold = tkfont.Font(self.window, font=self.fonts["small"])
            self._segment_bold.configure(weight="bold")
            self._segment_blank = tk.PhotoImage(master=self.window, width=1, height=1)
        bold, blank = self._segment_bold, self._segment_blank
        radius = self._scaled(8)
        insets = RoundedPanel.face_insets(radius)
        panel = RoundedPanel(parent, background=self.CARD, fill=self.CARD,
                             border=self.BORDER, radius=radius, insets=insets)
        panel.content.configure(background=self.BORDER)
        pad = self._metrics_tight(20, 12)
        height = self.fonts["small"].metrics("linespace") + 8
        buttons: dict[object, tk.Radiobutton] = {}
        for index, (label, value) in enumerate(choices):
            button = tk.Radiobutton(
                panel.content, text=label, variable=variable, value=value, command=command,
                indicatoron=False, image=blank, compound="center",
                width=bold.measure(label) + pad, height=height,
                relief="flat", offrelief="flat", overrelief="", borderwidth=0,
                # The focus ring is a palette-coloured 1px inset; unfocused it
                # takes the segment's own fill, so it never shifts the layout.
                highlightthickness=1, highlightcolor=self.FOCUS,
                highlightbackground=self.CARD,
                background=self.CARD, selectcolor=self.ACCENT,
                activebackground=self.PEACH, activeforeground=self.INK,
                foreground=self.INK, font=self.fonts["small"],
                padx=0, pady=0, cursor=BUTTON_CURSOR, takefocus=True,
            )
            button.pack(side="left", padx=(0 if index == 0 else 1, 0))
            buttons[value] = button
        # Size the canvas to its segments. RoundedPanel's own first measure
        # runs before the content frame has a size, so set it now and again
        # after that measure; each button's request is known at once.
        width = sum(button.winfo_reqwidth() for button in buttons.values()) + len(buttons) - 1
        height = max(button.winfo_reqheight() for button in buttons.values())
        size = {"width": width + insets[0] + insets[2], "height": height + insets[1] + insets[3]}
        panel.configure(**size)
        panel.after_idle(lambda: panel.winfo_exists() and panel.configure(**size))
        return panel, buttons

    def _build_metrics_controls(self, parent: tk.Frame) -> None:
        """Range, view and period navigation on one 44px toolbar row."""
        self.metrics_toolbar = toolbar = tk.Frame(
            parent, background=self.CARD, height=self._scaled(self.ROW_HEIGHT),
        )
        toolbar.pack(fill="x")
        toolbar.pack_propagate(False)
        self.metrics_range_control, self.metrics_range_buttons = self._segmented(
            toolbar, self.metrics_range_days, (("1d", 1), ("7d", 7), ("30d", 30)),
            self._change_metrics_range,
        )
        self.metrics_view_control, self.metrics_view_buttons = self._segmented(
            toolbar, self.metrics_view, (("Line", "line"), ("Columns", "columns")),
            self._change_metrics_view,
        )
        self.metrics_period = period = tk.Frame(toolbar, background=self.CARD)
        # A 24px target at any scaling; the glyph itself grows with the text.
        glyph_width = 24
        self.metrics_previous_button = RoundedAction(
            period, text="‹", command=lambda: self._navigate_metrics_period(-1),
            link=True, link_color=self.INK, font=self.fonts["section"],
            min_width=glyph_width, accessible_name="Previous period", takefocus=True,
        )
        self.metrics_interval_label = tk.Label(
            period, textvariable=self.metrics_interval_text, background=self.CARD,
            foreground=self.MUTED, font=self.fonts["small"], borderwidth=0, padx=4, pady=0,
        )
        self.metrics_next_button = RoundedAction(
            period, text="›", command=lambda: self._navigate_metrics_period(1),
            link=True, link_color=self.INK, font=self.fonts["section"],
            min_width=glyph_width, accessible_name="Next period", takefocus=True,
        )
        self.metrics_previous_button.pack(side="left")
        self.metrics_interval_label.pack(side="left")
        self.metrics_next_button.pack(side="left")
        self._metrics_toolbar_layout: tuple[object, ...] | None = None
        toolbar.bind("<Configure>", lambda _event: self._layout_metrics_toolbar(), add="+")
        self.metrics_interval_text.trace_add(
            "write", lambda *_args: self._layout_metrics_toolbar()
        )
        self._layout_metrics_toolbar()
        self._refresh_metrics_range_buttons()
        self._refresh_metrics_view_buttons()

    def _metrics_toolbar_room(self) -> int:
        """The width left for the date range text on a one-row toolbar."""
        padx = self.ROW_PADX - self.PANEL_SIDE_GAP
        gap = self._metrics_tight(8, 6)
        used = (padx * 2 + gap * 2 + self.metrics_range_control.winfo_reqwidth()
                + self.metrics_view_control.winfo_reqwidth()
                + self.metrics_previous_button.winfo_reqwidth()
                + self.metrics_next_button.winfo_reqwidth() + 8)
        return self.metrics_toolbar.winfo_width() - used

    def _metrics_interval_for_width(self) -> str:
        """The full dates while they fit one row; else without the current year."""
        full, short = getattr(self, "_metrics_interval_choices", (self.metrics_interval_text.get(),) * 2)
        room = self._metrics_toolbar_room()
        if self.metrics_toolbar.winfo_width() <= 1 or self.fonts["small"].measure(full) <= room:
            return full
        return short if self.fonts["small"].measure(short) <= room else full

    def _refit_metrics_interval(self) -> None:
        self._metrics_interval_after_id = None
        text = self._metrics_interval_for_width()
        if self.metrics_interval_text.get() != text:
            self.metrics_interval_text.set(text)

    def _layout_metrics_toolbar(self) -> None:
        """Lay the toolbar out on as few rows as fit.

        "row": everything on one 44px row, as at the 720px window.
        "two": both segmented controls on top, the date range below at the right.
        "stack": each group on its own line, the date wrapping if it must;
        a last resort for very large text in a narrow window.
        """
        toolbar = self.metrics_toolbar
        width = toolbar.winfo_width()
        padx = self.ROW_PADX - self.PANEL_SIDE_GAP
        gap = self._metrics_tight(8, 6)
        glyphs = (self.metrics_previous_button.winfo_reqwidth()
                  + self.metrics_next_button.winfo_reqwidth())
        segments = (self.metrics_range_control.winfo_reqwidth() + gap
                    + self.metrics_view_control.winfo_reqwidth())

        text = self.metrics_interval_text.get()
        if text != self._metrics_interval_for_width():
            # Not from inside this variable's own trace: Tk's label would miss it.
            if getattr(self, "_metrics_interval_after_id", None) is None:
                self._metrics_interval_after_id = self.window.after_idle(self._refit_metrics_interval)
        interval = self.fonts["small"].measure(text) + 8
        if width <= 1 or interval - 8 <= self._metrics_toolbar_room():
            mode = "row"
        elif padx * 2 + segments <= width:
            mode = "two"
        else:
            mode = "stack"
        room = width - padx * 2 - glyphs - 8
        wrap = max(1, room) if mode != "row" and interval > room else 0
        layout = (mode, wrap)
        if layout == self._metrics_toolbar_layout:
            return
        self._metrics_toolbar_layout = layout
        self.metrics_interval_label.configure(wraplength=wrap, justify="center")
        for group in (self.metrics_range_control, self.metrics_view_control, self.metrics_period):
            group.pack_forget()
        if mode == "row":
            toolbar.pack_propagate(False)
            toolbar.configure(height=self._scaled(self.ROW_HEIGHT))
            self.metrics_range_control.pack(side="left", padx=(padx, 0))
            self.metrics_view_control.pack(side="left", padx=(gap, 0))
            self.metrics_period.pack(side="right", padx=(gap, padx))
        elif mode == "two":
            toolbar.pack_propagate(True)
            # Packed first, the date range takes a full-width strip at the bottom.
            self.metrics_period.pack(side="bottom", anchor="e", padx=padx, pady=(4, 6))
            self.metrics_range_control.pack(side="left", padx=(padx, 0), pady=(8, 0))
            self.metrics_view_control.pack(side="left", padx=(gap, 0), pady=(8, 0))
        else:
            toolbar.pack_propagate(True)
            self.metrics_range_control.pack(side="top", anchor="w", padx=padx, pady=(8, 0))
            self.metrics_view_control.pack(side="top", anchor="w", padx=padx, pady=(6, 0))
            self.metrics_period.pack(side="top", anchor="e", padx=padx, pady=6)
        # A row count change is a real content change, like the chart's own
        # refit: a stack seen while the page was still narrow must not leave
        # the scrollbar latched on once the toolbar is back on one row.
        self._invalidate_scrollbar_reflow()
        self._schedule_metrics_chart_fit()

    def _change_metrics_range(self) -> None:
        self.metrics_period_offset = 0
        self._metrics_selected_index = None
        self._refresh_metrics_range_buttons()
        self._draw_metrics()

    def _navigate_metrics_period(self, direction: int) -> None:
        next_offset = min(0, self.metrics_period_offset + direction)
        if next_offset == self.metrics_period_offset:
            return
        self.metrics_period_offset = next_offset
        self._metrics_selected_index = None
        self._draw_metrics()

    def _refresh_metrics_navigation(self) -> None:
        self.metrics_previous_button.configure(state="normal")
        self.metrics_next_button.configure(
            state="normal" if self.metrics_period_offset < 0 else "disabled"
        )

    def _refresh_metrics_range_buttons(self) -> None:
        self._refresh_segments(self.metrics_range_buttons, self.metrics_range_days.get())

    def _refresh_segments(self, buttons: dict[object, tk.Radiobutton], selected: object) -> None:
        for value, button in buttons.items():
            is_selected = value == selected
            button.configure(
                background=self.ACCENT if is_selected else self.CARD,
                selectcolor=self.ACCENT if is_selected else self.CARD,
                foreground=self.ACCENT_DARK if is_selected else self.INK,
                font=self._segment_bold if is_selected else self.fonts["small"],
                highlightbackground=self.ACCENT if is_selected else self.CARD,
            )

    def _change_metrics_view(self) -> None:
        self._metrics_selected_index = None
        self._refresh_metrics_view_buttons()
        self._draw_metrics()

    def _refresh_metrics_view_buttons(self) -> None:
        self._refresh_segments(self.metrics_view_buttons, self.metrics_view.get())

    @staticmethod
    def _metric_axis(maximum: int) -> tuple[int, list[int]]:
        maximum = max(0, int(maximum))
        if maximum == 0:
            return 1, [0, 1]

        target_maximum = max(1.0, maximum * 1.1)
        rough_step = target_maximum / 3
        magnitude = 10 ** math.floor(math.log10(rough_step))
        fraction = rough_step / magnitude
        if fraction <= 1:
            nice_fraction = 1
        elif fraction <= 2:
            nice_fraction = 2
        elif fraction <= 5:
            nice_fraction = 5
        else:
            nice_fraction = 10
        step = max(1, int(nice_fraction * magnitude))
        axis_maximum = int(math.ceil(target_maximum / step) * step)
        return axis_maximum, list(range(0, axis_maximum + 1, step))

    @staticmethod
    def _format_metric_tick(value: int, *, compact: bool = False) -> str:
        if compact and value:
            digits = str(value)
            significant = digits.rstrip("0")
            fraction = f".{significant[1:]}" if len(significant) > 1 else ""
            return f"{significant[0]}{fraction}e{len(digits) - 1}"
        if value < 1_000:
            return f"{value:,}"
        if value < 10_000 and value % 1_000:
            return f"{value / 1_000:.1f}k"
        return f"{value // 1_000:,}k"

    @staticmethod
    def _metric_interval_label(
        start: date,
        end: date,
        *,
        today: date | None = None,
        short: bool = False,
    ) -> str:
        """The period's dates; ``short`` drops a year that is the current one."""
        today = today or datetime.now().astimezone().date()
        return metrics_chart.interval_label(start, end, today=today, short=short)

    @staticmethod
    def _metric_hour_label(day: date, hour: int) -> str:
        return metrics_chart.hour_label(day, hour)

    @staticmethod
    def _metric_label_indices(
        labels: list[str | None],
        usable_width: int,
        *,
        minimum_spacing: int = 52,
    ) -> set[int]:
        candidates = [
            index for index, label in enumerate(labels) if label is not None
        ]
        maximum_labels = max(1, usable_width // max(1, minimum_spacing))
        if len(candidates) <= maximum_labels:
            return set(candidates)
        if maximum_labels == 1:
            return {candidates[-1]}
        return {
            candidates[
                round(position * (len(candidates) - 1) / (maximum_labels - 1))
            ]
            for position in range(maximum_labels)
        }

    @staticmethod
    def _metric_label_centers(
        labels: list[tuple[int, float, int]],
        canvas_width: int,
        *,
        gap: int = 8,
    ) -> dict[int, float]:
        """Clamp labels to the canvas and keep their measured bounds apart."""
        centers: dict[int, float] = {}
        next_left = float(canvas_width + gap)
        # Keep the most recent label when uneven bucket spacing causes a
        # collision, then work back through earlier candidates.
        for index, bucket_x, text_width in reversed(labels):
            half_width = text_width / 2
            x = max(half_width + 3, min(bucket_x, canvas_width - half_width - 3))
            left, right = x - half_width, x + half_width
            if left >= 0 and right <= canvas_width and right + gap <= next_left:
                centers[index] = x
                next_left = left
        return centers

    @staticmethod
    def _metric_line_positions(
        values: list[int],
        width: int,
        height: int,
        *,
        left: int,
        right: int,
        top: int,
        bottom: int,
        maximum: int | None = None,
    ) -> list[tuple[float, float]]:
        if not values:
            return []
        usable_width = max(1, width - left - right)
        usable_height = max(1, height - top - bottom)
        maximum = max(1, maximum if maximum is not None else max(values))
        step = usable_width / max(1, len(values) - 1)
        baseline = height - bottom
        return [
            (
                left + step * index,
                baseline - usable_height * value / maximum,
            )
            for index, value in enumerate(values)
        ]

    @staticmethod
    def _metric_column_positions(
        values: list[int],
        width: int,
        height: int,
        *,
        left: int,
        right: int,
        top: int,
        bottom: int,
        maximum: int | None = None,
    ) -> list[tuple[float, float, float]]:
        if not values:
            return []
        usable_width = max(1, width - left - right)
        usable_height = max(1, height - top - bottom)
        maximum = max(1, maximum if maximum is not None else max(values))
        step = usable_width / len(values)
        baseline = height - bottom
        return [
            (
                left + step * (index + 0.5),
                baseline,
                baseline - usable_height * value / maximum,
            )
            for index, value in enumerate(values)
        ]

    def _draw_metrics(self) -> None:
        canvas = self.metrics_chart
        canvas.delete("all")
        now = datetime.now().astimezone()
        today = now.date()
        period = metrics_chart.chart_period(
            self.usage_metrics,
            self.metrics_range_days.get(),
            self.metrics_period_offset,
            now,
        )
        values = list(period.values)
        labels = list(period.labels)
        exact_labels = list(period.exact_labels)
        visible_count = period.visible_count
        interval_end = period.end
        empty_message = period.empty_message
        self._metrics_interval_choices = (
            period.interval_label,
            period.short_interval_label,
        )
        self.metrics_interval_text.set(self._metrics_interval_for_width())
        self._refresh_metrics_navigation()
        width = max(1, canvas.winfo_width())
        height = max(180, canvas.winfo_height())
        visible_values = values[:visible_count]
        maximum = max(visible_values, default=0)
        axis_maximum, ticks = self._metric_axis(maximum)
        axis_font = self.fonts["tiny"]
        right = min(14, width // 8)
        axis_labels = {tick: self._format_metric_tick(tick) for tick in ticks}
        maximum_axis_width = max(1, (width - right) // 2 - 12)
        for tick, text in axis_labels.items():
            if axis_font.measure(text) > maximum_axis_width:
                axis_labels[tick] = self._format_metric_tick(tick, compact=True)
        left = min(
            max(46, max(axis_font.measure(text) for text in axis_labels.values()) + 12),
            max(0, (width - right) // 2),
        )
        # The top tick's label is centred on the plot's top edge; leave room
        # for it, including a narrow axis that wraps it onto two lines.
        label_lines = max(
            -(-axis_font.measure(text) // max(1, left - 12)) for text in axis_labels.values()
        )
        top = max(24, (axis_font.metrics("linespace") * label_lines) // 2 + 4)
        bottom = max(34, axis_font.metrics("linespace") + 14)
        baseline = height - bottom
        usable_width = max(1, width - left - right)

        if self.metrics_view.get() == "columns":
            column_positions = self._metric_column_positions(
                values,
                width,
                height,
                left=left,
                right=right,
                top=top,
                bottom=bottom,
                maximum=axis_maximum,
            )
            plot_positions = [
                (x, y) for x, _column_baseline, y in column_positions
            ]
            label_positions = plot_positions
            bucket_span = usable_width / max(1, len(values))
        else:
            line_positions = self._metric_line_positions(
                values,
                width,
                height,
                left=left,
                right=right,
                top=top,
                bottom=bottom,
                maximum=axis_maximum,
            )
            plot_positions = line_positions
            label_positions = line_positions
            bucket_span = usable_width / max(1, len(values) - 1)

        partial_index = (
            max(0, visible_count - 1) if interval_end == today else None
        )
        if maximum and partial_index is not None:
            partial_x = plot_positions[partial_index][0]
            partial_left = max(left, partial_x - bucket_span / 2)
            partial_right = min(width - right, partial_x + bucket_span / 2)
            canvas.create_rectangle(
                partial_left,
                top,
                partial_right,
                baseline,
                fill=self.BLUSH,
                outline="",
                tags=("metric-partial",),
            )
            partial_label_x = min(width - right - 4, partial_right - 4)
            canvas.create_text(
                partial_label_x,
                top + 8,
                text="so far",
                anchor="ne",
                fill=self.MUTED,
                font=self.fonts["tiny"],
                tags=("metric-partial-label",),
            )

        for tick in ticks if maximum else (0,):
            fraction = tick / axis_maximum
            y = baseline - (height - top - bottom) * fraction
            canvas.create_line(
                left,
                y,
                width - right,
                y,
                fill=self.BORDER,
                tags=("metric-grid",),
            )
            canvas.create_text(
                left - 8,
                y,
                text=axis_labels[tick],
                anchor="e",
                fill=self.MUTED,
                font=self.fonts["tiny"],
                width=max(1, left - 12),
                justify="right",
                tags=("metric-y-label",),
            )
        if self.metrics_view.get() == "columns":
            step = (width - left - right) / max(1, len(values))
            bar_width = max(3, min(22, step * 0.56))
            if maximum:
                for value, (x, column_baseline, y) in zip(
                    visible_values,
                    column_positions[:visible_count],
                ):
                    if value:
                        half_width = bar_width / 2
                        corner_radius = min(
                            4.0,
                            half_width,
                            (column_baseline - y) / 2,
                        )
                        column_left = x - half_width
                        column_right = x + half_width
                        canvas.create_polygon(
                            column_left + corner_radius,
                            y,
                            column_right - corner_radius,
                            y,
                            column_right,
                            y,
                            column_right,
                            y + corner_radius,
                            column_right,
                            column_baseline - corner_radius,
                            column_right,
                            column_baseline,
                            column_right - corner_radius,
                            column_baseline,
                            column_left + corner_radius,
                            column_baseline,
                            column_left,
                            column_baseline,
                            column_left,
                            column_baseline - corner_radius,
                            column_left,
                            y + corner_radius,
                            column_left,
                            y,
                            fill=self.ACCENT_DARK,
                            outline="",
                            smooth=True,
                            splinesteps=12,
                            tags=("metric-column",),
                        )
        else:
            visible_line_positions = line_positions[:visible_count]
            if maximum and len(visible_line_positions) > 1:
                canvas.create_line(
                    *[
                        coordinate
                        for point in visible_line_positions
                        for coordinate in point
                    ],
                    fill=self.ACCENT_DARK,
                    width=2,
                    smooth=False,
                    capstyle="round",
                    joinstyle="round",
                    tags=("metric-line",),
                )
            elif maximum and visible_line_positions:
                x, y = visible_line_positions[0]
                canvas.create_oval(
                    x - 3,
                    y - 3,
                    x + 3,
                    y + 3,
                    fill=self.ACCENT_DARK,
                    outline=self.CARD,
                    width=1,
                    tags=("metric-single-point",),
                )
        label_spacing = max(
            (axis_font.measure(label) for label in labels if label is not None),
            default=0,
        ) + 12
        visible_label_indices = self._metric_label_indices(
            labels, usable_width, minimum_spacing=label_spacing,
        )
        def centers_at(xs: list[float]) -> dict[int, float]:
            return self._metric_label_centers(
                [
                    (index, xs[index], axis_font.measure(label) + 4)
                    for index, label in enumerate(labels)
                    if label is not None and index in visible_label_indices
                ],
                width,
            )

        # Line points run edge to edge while columns sit mid-bucket, so a
        # label can collide in one view only. Keep the labels that fit in
        # both, so switching views never changes which dates are shown.
        geometry = dict(left=left, right=right, top=top, bottom=bottom, maximum=axis_maximum)
        other_xs = (
            [x for x, _y in self._metric_line_positions(values, width, height, **geometry)]
            if self.metrics_view.get() == "columns"
            else [x for x, _base, _y in self._metric_column_positions(values, width, height, **geometry)]
        )
        in_other = centers_at(other_xs)
        label_centers = {
            index: x for index, x in centers_at([x for x, _y in label_positions]).items()
            if index in in_other
        }
        for index, ((x, _y), label) in enumerate(zip(label_positions, labels)):
            if label is not None and index in label_centers:
                canvas.create_text(
                    label_centers[index],
                    height - bottom / 2,
                    text=label,
                    fill=self.MUTED,
                    font=self.fonts["tiny"],
                    tags=("metric-x-label",),
                )
        if not maximum:
            empty_x = width / 2
            empty_y = height / 2 - 26
            canvas.create_oval(
                empty_x - 22,
                empty_y - 22,
                empty_x + 22,
                empty_y + 22,
                fill=self.PEACH,
                outline=self.ACCENT_DARK,
                width=1,
                tags=("metric-empty-shelf",),
            )
            canvas.create_text(
                empty_x,
                empty_y,
                text="✦",
                fill=self.ACCENT_DARK,
                font=self.fonts["section"],
                tags=("metric-empty-shelf",),
            )
            canvas.create_text(
                width / 2,
                height / 2 + 16,
                text=empty_message,
                fill=self.MUTED,
                font=self.fonts["body"],
                width=max(1, width - 24),
                justify="center",
                tags=("metric-empty-shelf",),
            )

        self._metrics_positions = plot_positions[:visible_count] if maximum else []
        self._metrics_values = visible_values if maximum else []
        self._metrics_exact_labels = exact_labels[:visible_count] if maximum else []
        self._metrics_partial_index = partial_index if maximum else None
        self._metrics_plot_bounds = (left, top, width - right, baseline)
        if (
            self._metrics_selected_index is not None
            and self._metrics_positions
        ):
            self._show_metrics_inspection(self._metrics_selected_index)

    def _inspect_metrics_from_pointer(self, event: tk.Event[tk.Misc]) -> None:
        if not self._metrics_positions:
            return
        index = min(
            range(len(self._metrics_positions)),
            key=lambda item: abs(self._metrics_positions[item][0] - event.x),
        )
        self._show_metrics_inspection(index)

    def _focus_metrics_from_pointer(self, event: tk.Event[tk.Misc]) -> None:
        self.metrics_chart.focus_set()
        self._inspect_metrics_from_pointer(event)

    def _focus_metrics_chart(self, _event: tk.Event[tk.Misc]) -> None:
        if not self._metrics_positions:
            return
        index = (
            self._metrics_selected_index
            if self._metrics_selected_index is not None
            else len(self._metrics_positions) - 1
        )
        self._show_metrics_inspection(index)

    def _leave_metrics_chart(self, _event: tk.Event[tk.Misc]) -> None:
        if self.metrics_chart.focus_get() is not self.metrics_chart:
            self._hide_metrics_inspection()

    def _hide_metrics_inspection(
        self,
        _event: tk.Event[tk.Misc] | None = None,
    ) -> None:
        self.metrics_chart.delete("metric-inspection")
        self._metrics_selected_index = None

    def _move_metrics_inspection(
        self,
        _event: tk.Event[tk.Misc],
        amount: int,
    ) -> str:
        if not self._metrics_positions:
            return "break"
        current = (
            self._metrics_selected_index
            if self._metrics_selected_index is not None
            else len(self._metrics_positions) - 1
        )
        self._show_metrics_inspection(current + amount)
        return "break"

    def _jump_metrics_inspection(
        self,
        _event: tk.Event[tk.Misc],
        *,
        to_end: bool,
    ) -> str:
        if self._metrics_positions:
            self._show_metrics_inspection(
                len(self._metrics_positions) - 1 if to_end else 0
            )
        return "break"

    def _show_metrics_inspection(self, index: int) -> None:
        if not self._metrics_positions:
            return
        index = min(max(0, index), len(self._metrics_positions) - 1)
        self._metrics_selected_index = index
        canvas = self.metrics_chart
        canvas.delete("metric-inspection")
        x, y = self._metrics_positions[index]
        left, top, right, baseline = self._metrics_plot_bounds
        canvas.create_line(
            x,
            top,
            x,
            baseline,
            fill=self.ACCENT,
            dash=(2, 3),
            tags=("metric-inspection", "metric-crosshair"),
        )
        canvas.create_oval(
            x - 4,
            y - 4,
            x + 4,
            y + 4,
            fill=self.ACCENT_DARK,
            outline=self.CARD,
            width=2,
            tags=("metric-inspection", "metric-active-point"),
        )

        value = self._metrics_values[index]
        partial_suffix = (
            " · so far" if index == self._metrics_partial_index else ""
        )
        unit = "keystroke" if value == 1 else "keystrokes"
        tooltip_text = (
            f"{self._metrics_exact_labels[index]}\n"
            f"{value:,} {unit}{partial_suffix}"
        )
        text_id = canvas.create_text(
            0,
            0,
            text=tooltip_text,
            anchor="nw",
            fill="#FFFFFF",
            font=self.fonts["small"],
            justify="left",
            width=max(1, canvas.winfo_width() - 26),
            tags=("metric-inspection", "metric-tooltip-text"),
        )
        text_bounds = canvas.bbox(text_id)
        if text_bounds is None:
            return
        tooltip_width = text_bounds[2] - text_bounds[0] + 18
        tooltip_height = text_bounds[3] - text_bounds[1] + 14
        tooltip_x = x + 12
        if tooltip_x + tooltip_width > right:
            tooltip_x = x - tooltip_width - 12
        tooltip_x = max(4, min(tooltip_x, canvas.winfo_width() - tooltip_width - 4))
        tooltip_y = y - tooltip_height - 12
        if tooltip_y < top + 4:
            tooltip_y = min(baseline - tooltip_height, y + 12)
        tooltip_y = max(4, min(tooltip_y, canvas.winfo_height() - tooltip_height - 4))
        canvas.coords(text_id, tooltip_x + 9, tooltip_y + 7)
        rectangle_id = canvas.create_rectangle(
            tooltip_x,
            tooltip_y,
            tooltip_x + tooltip_width,
            tooltip_y + tooltip_height,
            fill=self.INK,
            outline="",
            tags=("metric-inspection", "metric-tooltip"),
        )
        canvas.tag_lower(rectangle_id, text_id)

    def _refresh_usage_metrics(self) -> None:
        self._invalidate_scrollbar_reflow()
        today = datetime.now().astimezone().date()
        week = self.usage_metrics.daily_series(7, ending_on=today)
        today_count = self.usage_metrics.count_for_day(today)
        self.keystroke_count_text.set(
            f"{self.usage_metrics.total_keystrokes:,}"
        )
        self.metrics_today_text.set(f"{today_count:,}")
        self.metrics_week_text.set(f"{sum(count for _day, count in week):,}")
        self.metrics_total_text.set(
            f"{self.usage_metrics.total_keystrokes:,}"
        )
        if (
            hasattr(self, "metrics_chart")
            and self.active_page.get() == "Metrics"
        ):
            self._draw_metrics()

    ROW_HEIGHT = 44
    ROW_PADX = 14
    PANEL_RADIUS = 12
    # RoundedPanel draws its face 2px in from the canvas sides, 1px from the
    # top and 4px from the bottom (room for its shadow). face_insets keeps
    # the rows' square corners off the 12px rounded border and its arcs;
    # the first and last rows give back the white gap this leaves inside
    # the border, so every row still reads as a 44px cell and the panels
    # are no taller.
    PANEL_INSETS = RoundedPanel.face_insets(PANEL_RADIUS)
    PANEL_TOP_GAP = PANEL_INSETS[1] - 2
    PANEL_BOTTOM_GAP = PANEL_INSETS[3] - 4
    PANEL_SIDE_GAP = PANEL_INSETS[0] - 3
    SELECT_SIZE = (190, 30)
    SELECT_MIN_WIDTH = 110
    SLIDER_WIDTH = 150
    SLIDER_MIN_WIDTH = 80
    PRIVACY_TEXT = PRIVACY_TEXT

    def _ui_scale(self) -> float:
        """Tk's pixels-per-point relative to 96 DPI, never below 1."""
        try:
            points = float(self.window.tk.call("tk", "scaling"))
        except (tk.TclError, ValueError):
            return 1.0
        return max(1.0, points * 72 / 96)

    def _scaled(self, pixels: int) -> int:
        return round(pixels * self._ui_scale())

    def _section(self, parent: tk.Misc, title: str) -> tk.Frame:
        """Pack a quiet uppercase heading and a white rounded panel under it.

        Returns the panel's content frame, which rows are packed into.
        """
        heading = title.upper()
        first = not any(child.winfo_manager() for child in parent.winfo_children())
        # Tk has no letter-spacing; hair spaces open the caps up slightly.
        tk.Label(
            parent, text="\u200a".join(heading), background=self.BACKGROUND,
            foreground=self.MUTED, font=self.fonts["tiny"], anchor="w",
            borderwidth=0, padx=0, pady=0,
        ).pack(fill="x", padx=4, pady=(0 if first else 10, 4))
        panel = RoundedPanel(
            parent, background=self.BACKGROUND, fill=self.CARD, border=self.BORDER,
            radius=self.PANEL_RADIUS, insets=self.PANEL_INSETS,
        )
        panel.pack(fill="x")
        return panel.content

    def _row_frame(self, panel: tk.Frame) -> tk.Frame:
        if panel.winfo_children():
            self._divider(panel).pack(fill="x")
        row = tk.Frame(panel, background=self.CARD)
        row.pack(fill="x")
        return row

    def _row_label(self, parent: tk.Misc, label: str, tip: str | None) -> tk.Frame:
        copy = tk.Frame(parent, background=self.CARD)
        tk.Label(copy, text=label, background=self.CARD, foreground=self.INK,
                 font=self.fonts["body"], borderwidth=0, padx=0, pady=0).pack(side="left")
        if tip:
            InfoTip(copy, tip, palette=self._reward_palette(),
                    font=self.fonts["small"]).pack(side="left", padx=(6, 0))
        return copy

    def _row(self, panel: tk.Frame, label: str, tip: str | None = None) -> tk.Frame:
        """Pack a fixed-height labelled row; return its right-aligned control frame."""
        row = self._row_frame(panel)
        row.configure(height=self._scaled(self.ROW_HEIGHT))
        row.pack_propagate(False)
        controls = tk.Frame(row, background=self.CARD)
        copy = self._row_label(row, label, tip)
        row._cat_parts = (copy, controls)  # type: ignore[attr-defined]
        row._cat_layout = None  # type: ignore[attr-defined]
        self.settings_rows.append(row)
        row.bind("<Configure>", lambda _event: self._layout_row(row), add="+")
        self._layout_row(row)
        return controls

    def _row_cell_gaps(self, row: tk.Frame) -> tuple[int, int]:
        """The panel's inner gap above and below ``row`` that its cell absorbs."""
        siblings = row.master.winfo_children()
        return (self.PANEL_TOP_GAP if siblings[0] is row else 0,
                self.PANEL_BOTTOM_GAP if siblings[-1] is row else 0)

    @staticmethod
    def _packed_width(widgets: list[tk.Misc]) -> int:
        total = 0
        for widget in widgets:
            padx = widget.pack_info().get("padx", 0) if widget.winfo_manager() == "pack" else 0
            pads = padx if isinstance(padx, tuple) else (padx, padx)
            total += widget.winfo_reqwidth() + sum(int(pad) for pad in pads)
        return total

    def _layout_row(self, row: tk.Frame) -> None:
        """Keep a row's label and controls side by side while they fit.

        A slider or dropdown gives up width first; when even its minimum
        does not fit (large text in a narrow window), the controls drop
        below the label so neither is clipped.
        """
        copy, controls = row._cat_parts  # type: ignore[attr-defined]
        padx = self._scaled(self.ROW_PADX) - self.PANEL_SIDE_GAP
        top, bottom = self._row_cell_gaps(row)
        width = row.winfo_width()
        flex = getattr(controls, "_cat_flex", None)
        children = controls.winfo_children()
        fixed = self._packed_width([child for child in children if flex is None or child is not flex[0]])
        if flex is not None:
            # The flexible control's own padding is fixed too: only its width
            # gives way, so leaving the padding out overflows the row.
            fixed += self._packed_width([flex[0]]) - flex[0].winfo_reqwidth()
        text = copy.winfo_children()[0]
        tip_width = sum(child.winfo_reqwidth() + 6 for child in copy.winfo_children()[1:])
        # Measured unwrapped, so wrapping a stacked label cannot flip the layout back.
        label_width = int(text.tk.call("font", "measure", text.cget("font"), text.cget("text"))) + tip_width
        stacked = False
        if width > 1:
            room = width - padx * 2 - 8 - label_width - fixed
            stacked = room < (flex[2] if flex else 0)
            if flex is not None:
                widget, base, minimum = flex
                available = width - padx * 2 - fixed if stacked else room
                target = max(1, min(base, max(minimum, available)))
                if int(widget.cget("width")) != target:
                    widget.set_width(target)
        wrap = max(1, width - padx * 2 - tip_width) if stacked else 0
        if int(float(str(text.cget("wraplength")))) != wrap:
            text.configure(wraplength=wrap, justify="left")
        layout = (stacked, top, bottom)
        if layout != row._cat_layout:  # type: ignore[attr-defined]
            row._cat_layout = layout  # type: ignore[attr-defined]
            copy.pack_forget()
            controls.pack_forget()
            if stacked:
                row.pack_propagate(True)
                copy.pack(side="top", anchor="w", padx=padx, pady=(max(0, 8 - top), 4))
                controls.pack(side="top", anchor="e", padx=padx, pady=(0, max(0, 8 - bottom)))
            else:
                row.pack_propagate(False)
                # Centre on the whole 44px cell, gaps inside the border included.
                controls.pack(side="right", padx=(8, padx), pady=(bottom, top))
                copy.pack(side="left", padx=(padx, 0), pady=(bottom, top))
        if not stacked:
            needed = max(copy.winfo_reqheight(), controls.winfo_reqheight())
            # A 2px breathing margin, unless the panel's own inner gap above
            # or below the row already gives the controls that room.
            margin = 0 if top or bottom else 2
            height = max(self._scaled(self.ROW_HEIGHT) - top - bottom,
                         needed + top + bottom + margin)
            if int(row.cget("height")) != height:
                row.configure(height=height)

    def _fit_rows(self) -> None:
        """Lay rows out again now that each panel's first and last rows are known."""
        for row in self.settings_rows:
            self._layout_row(row)

    def _toggle_control(self, controls: tk.Frame, variable: tk.BooleanVar) -> Toggle:
        toggle = Toggle(controls, variable=variable, background=self.CARD, accent=self.ACCENT,
                        ink=self.INK, title_font=self.fonts["control"])
        toggle.pack(side="right")
        return toggle

    def _select_control(self, controls: tk.Frame, variable: tk.StringVar,
                        values: tuple[str, ...]) -> SelectBox:
        palette = {**self._reward_palette(), "blush": self.BLUSH}
        font = self.fonts["body"]
        # 190px, or wider when large text needs it for the longest choice.
        needed = max(font.measure(value) for value in values) + font.measure("▾") + 34
        width = max(self._scaled(self.SELECT_SIZE[0]), needed)
        height = max(self._scaled(self.SELECT_SIZE[1]), font.metrics("linespace") + 10)
        select = SelectBox(controls, variable=variable, values=values, palette=palette,
                           font=font, width=width, height=height)
        select.pack(side="right")
        controls._cat_flex = (select, width, min(width, self.SELECT_MIN_WIDTH))  # type: ignore[attr-defined]
        return select

    def _slider(
        self,
        controls: tk.Frame,
        variable: tk.Variable,
        minimum: float,
        maximum: float,
        formatter: Callable[[str], str],
    ) -> CatScale:
        value_label = tk.Label(
            controls, text="", width=5, anchor="e", background=self.CARD,
            foreground=self.MUTED, font=self.fonts["body"], borderwidth=0, padx=0, pady=0,
        )
        value_label.pack(side="right")
        scale = CatScale(
            controls, variable=variable, minimum=minimum, maximum=maximum,
            command=lambda value: value_label.configure(text=formatter(value)),
            background=self.CARD, trough=self.TRACK, accent=self.ACCENT,
            accent_dark=self.ACCENT_DARK,
        )
        slider_width = self._scaled(self.SLIDER_WIDTH)
        scale.configure(width=slider_width)
        scale.pack(side="right", padx=(0, 8))
        value_label.configure(text=formatter(str(variable.get())))
        controls._cat_flex = (scale, slider_width, self.SLIDER_MIN_WIDTH)  # type: ignore[attr-defined]
        return scale

    def _build_settings_sections(self, parent: tk.Frame) -> None:
        def section(title: str) -> tk.Frame:
            self.settings_section_titles.append(title)
            return self._section(parent, title)

        companion = section("COMPANION")
        self.enabled_toggle = self._toggle_control(
            self._row(companion, *ROWS["enabled"]), self.enabled)
        self.animations_toggle = self._toggle_control(
            self._row(companion, *ROWS["animations"]), self.animations)
        self.launch_at_startup_toggle = self._toggle_control(
            self._row(companion, *ROWS["launch_at_startup"]), self.launch_at_startup)
        if self._requires_input_monitoring:
            self._build_input_monitoring_row(companion)

        appearance = section("APPEARANCE")
        self.cat_style_menu = self._select_control(
            self._row(appearance, *ROWS["cat_style"]),
            self.cat_style, tuple(CAT_STYLE_LABELS))
        self.placement_control = self._select_control(
            self._row(appearance, *ROWS["placement"]),
            self.placement, tuple(PLACEMENT_LABELS))
        self.size_scale = self._slider(
            self._row(appearance, *ROWS["size_percent"]),
            self.size_percent, 60, 175, lambda value: f"{round(float(value))}%")

        timing = section("TIMING & SOUND")
        self.hold_scale = self._slider(
            self._row(timing, *ROWS["hold_seconds"]),
            self.hold_seconds, 0.5, 5.0, lambda value: f"{float(value):.1f}s")
        # One row for sound: volume beside the on/off switch, so the page
        # still fits 720×600 with the macOS Input Monitoring row.
        sound_controls = self._row(timing, *ROWS["sounds"])
        self.sounds_toggle = self._toggle_control(sound_controls, self.sounds)
        self.sound_volume_scale = self._slider(
            sound_controls, self.sound_volume, 0, 100,
            lambda value: f"{round(float(value))}%")
        self._fit_rows()

    def _build_input_monitoring_row(self, panel: tk.Frame) -> None:
        """A taller row: label and hint on the left, Set Up… or On on the right."""
        row = self._row_frame(panel)
        padx = self._scaled(self.ROW_PADX) - self.PANEL_SIDE_GAP
        controls = tk.Frame(row, background=self.CARD)
        controls.pack(side="right", padx=(8, padx))
        copy = tk.Frame(row, background=self.CARD)
        # 8px above and below the copy, counting the panel's own inner gap
        # when this row closes the panel.
        copy.pack(side="left", fill="x", expand=True, padx=(padx, 0),
                  pady=(8, 8 - self.PANEL_BOTTOM_GAP))
        self._row_label(copy, ROWS["input_monitoring"][0], self.PRIVACY_TEXT).pack(anchor="w")
        self.input_monitoring_hint = tk.Label(
            copy, text="", background=self.CARD, foreground=self.MUTED,
            font=self.fonts["small"], justify="left", anchor="w",
            borderwidth=0, padx=0, pady=0,
        )
        self.input_monitoring_button = RoundedAction(
            controls, text=INPUT_MONITORING_ACTIONS["start"], command=self._handle_input_monitoring_action,
            style=self.primary_button_style,
        )
        self.input_monitoring_badge = RoundedBadge(
            controls, text="On", font=self.fonts["control"],
            fill="#E4F3E4", foreground="#2F6B33",
        )

        # A floor so the row stays a 44px cell once only the On badge remains.
        floor = tk.Frame(row, background=self.CARD, width=0,
                         height=self._scaled(self.ROW_HEIGHT) - self.PANEL_BOTTOM_GAP)
        floor.pack(side="left", before=copy)
        self.input_monitoring_row = row
        self.set_input_monitoring_status(
            self._input_monitoring_granted,
            request_attempted=self._input_monitoring_request_attempted,
        )

    def _build_footer(self, body: tk.Frame) -> tk.Frame:
        footer = tk.Frame(body, background=self.BACKGROUND)
        footer.pack(
            side="bottom",
            fill="x",
            padx=20,
            pady=self.FOOTER_VERTICAL_PADDING,
        )
        # A hairline across the window that the rail's divider runs into.
        self.footer_rule = tk.Frame(body, background=self.BORDER,
                                    height=self.FOOTER_RULE_HEIGHT)
        self.footer_rule.pack(side="bottom", fill="x")
        # Packed right to left: the release link (when offered) sits at the
        # far right, then the version, then the update check.
        self.footer_release_link = RoundedAction(
            footer,
            text="Open release page",
            command=self._on_open_release_page,
            link=True,
            link_color=self.ACCENT_DARK,
            font=self.fonts["small"],
            cursor=BUTTON_CURSOR,
            takefocus=True,
        )
        self.footer_version_label = tk.Label(
            footer,
            text=f"· v{APP_VERSION}" + (" · Beta" if IS_BETA_BUILD else ""),
            background=self.BACKGROUND,
            foreground=self.MUTED,
            font=self.fonts["small"],
            borderwidth=0,
            padx=0,
        )
        self.footer_version_label.pack(side="right")
        self.footer_update_link = RoundedAction(
            footer,
            text="Check for updates",
            command=self._on_check_for_updates,
            link=True,
            link_color=self.ACCENT_DARK,
            font=self.fonts["small"],
            cursor=BUTTON_CURSOR,
            takefocus=True,
        )
        # One space between the link and "· v…": the link already pads its
        # text by FOOTER_LINK_TEXT_INSET on each side.
        self._footer_link_gap = max(
            0, self.fonts["small"].measure(" ") - self.FOOTER_LINK_TEXT_INSET)
        self.footer_update_link.pack(side="right", padx=(0, self._footer_link_gap))
        footer.bind("<Configure>", self._fit_footer_links, add="+")
        self._refresh_update_footer()
        return footer

    def _fit_footer_links(self, _event: tk.Event[tk.Misc] | None = None) -> None:
        footer = self.footer_update_link.master
        width = footer.winfo_width()
        if width <= 1:
            return
        used = self.footer_version_label.winfo_reqwidth() + self._footer_link_gap
        if self.footer_release_link.winfo_manager():
            self.footer_release_link.fit_width(width // 2)
            used += self.footer_release_link.winfo_reqwidth() + 4
        self.footer_update_link.fit_width(max(1, width - used))

    # A status that names a newer version (or where to download it) offers
    # a release; the footer then links to the release page.
    _RELEASE_STATUS_MARKERS = ("is available", "Download it from")
    # A link's face is its text plus 2px either side (RoundedAction).
    FOOTER_LINK_TEXT_INSET = 2
    FOOTER_STATUS_MAX_CHARS = 48
    FOOTER_STATUS_REVERT_MS = 5000

    @classmethod
    def _footer_update_text(cls, status: str) -> str:
        status = " ".join(status.split())
        if not status or status.startswith("Ready to check"):
            return "Check for updates"
        sentence = status.split(". ", 1)[0]
        if sentence != status:
            sentence += "."
        if len(sentence) > cls.FOOTER_STATUS_MAX_CHARS:
            sentence = sentence[: cls.FOOTER_STATUS_MAX_CHARS - 1].rstrip() + "…"
        return sentence

    def _expire_update_status(self) -> None:
        self._update_revert_after_id = None
        self._update_status_expired = True
        self._refresh_update_footer()

    def _refresh_update_footer(self) -> None:
        if not hasattr(self, "footer_update_link"):
            return
        status = self.update_status_text.get()
        checking = self._update_checking
        phase = self._update_state.phase if self._update_state is not None else None
        if phase == "available":
            offers_release = self._on_open_release_page is not None
        else:
            offers_release = (
                phase in {None, "idle"}
                and not checking
                and self._on_open_release_page is not None
                and any(marker in status for marker in self._RELEASE_STATUS_MARKERS)
            )
        if self._update_revert_after_id is not None:
            self.window.after_cancel(self._update_revert_after_id)
            self._update_revert_after_id = None
        if phase == "available" and status.startswith("Update failed"):
            text = "Update failed. Try again"
        elif phase == "available":
            text = f"Update to {self._update_state.version}"
        elif phase == "ready":
            text = "Restart to update"
        elif self._update_status_expired:
            text = "Check for updates"
        else:
            text = self._footer_update_text(status)
        # Only a status with nothing to act on, or wait for, fades back.
        fades = phase in {None, "idle"} and not checking and not offers_release
        if fades and text != "Check for updates":
            self._update_revert_after_id = self.window.after(
                self.FOOTER_STATUS_REVERT_MS, self._expire_update_status)
        disabled = checking or self._on_check_for_updates is None
        self.footer_update_link.configure(
            text=text,
            state="disabled" if disabled else "normal",
            cursor="arrow" if disabled else BUTTON_CURSOR,
        )
        if offers_release and not self.footer_release_link.winfo_manager():
            self.footer_release_link.pack(side="right", padx=(4, 0),
                                          before=self.footer_version_label)
        elif not offers_release and self.footer_release_link.winfo_manager():
            self.footer_release_link.pack_forget()
        self._fit_footer_links()

    def _divider(self, parent: tk.Misc, *, color: str | None = None) -> tk.Frame:
        return tk.Frame(parent, background=color or self.BORDER, height=1)

    def _on_content_configure(
        self,
        _event: tk.Event[tk.Misc],
    ) -> None:
        bounds = self.scroll_canvas.bbox("all")
        if bounds is not None:
            self.scroll_canvas.configure(scrollregion=bounds)
        self._sync_scrollbar_visibility()
        if (self._startup_fit_remaining and not self._startup_fit_disarmed
                and getattr(self, "_settings_built", False)):
            self._startup_fit_remaining -= 1
            self._fit_hydrated_content()

    def _on_canvas_configure(
        self,
        event: tk.Event[tk.Misc],
    ) -> None:
        if self.window.winfo_height() < getattr(self, "_last_fitted_window_height", 0):
            # An explicit shrink takes ownership away from startup auto-sizing.
            self._startup_fit_remaining = 0
            self._startup_fit_disarmed = True
        self.scroll_canvas.itemconfigure(
            self._scroll_content_id,
            width=event.width,
        )
        self._apply_responsive_layout(event.width)
        self._sync_scrollbar_visibility()

    @classmethod
    def _is_narrow_layout(cls, width: int) -> bool:
        return width < cls.TWO_COLUMN_BREAKPOINT

    def _apply_responsive_layout(self, width: int) -> None:
        mode = "narrow" if self._is_narrow_layout(width) else "wide"
        self._layout_mode = mode
        # Companion Studio keeps one readable shelf column at every width.
        # The rail and page host provide the responsive split; the page itself
        # should not turn into a second dashboard at wide sizes.
        self.columns.grid_columnconfigure(0, weight=1)

    def _invalidate_scrollbar_reflow(self) -> None:
        """Allow another visibility trial after a semantic content change."""
        self._scrollbar_content_revision = getattr(self, "_scrollbar_content_revision", 0) + 1
        if hasattr(self, "scroll_canvas") and hasattr(self, "window"):
            pending = getattr(self, "_scroll_sync_after_id", None)
            if pending is not None:
                self.window.after_cancel(pending)
            self._scroll_sync_after_id = self.window.after_idle(self._sync_scrollbar_visibility)

    def _sync_scrollbar_visibility(
        self,
        viewport_height: int | None = None,
    ) -> None:
        bounds = self.scroll_canvas.bbox("all")
        available_height = (
            self.scroll_canvas.winfo_height()
            if viewport_height is None
            else viewport_height
        )
        content_height = bounds[3] - bounds[1] if bounds else 0
        if hasattr(self, "scroll_content"):
            origin_y = self.scroll_content.winfo_rooty()
            content_height = max(content_height, self.scroll_content.winfo_reqheight())
            pending = list(self.scroll_content.winfo_children())
            while pending:
                child = pending.pop()
                if not child.winfo_ismapped():
                    continue
                # A nested shelf can have requested more height before that
                # request reaches the outer canvas window. Using only bbox
                # here can hide the scrollbar prematurely, widen the cards,
                # and restart the narrow/wide geometry cycle indefinitely.
                content_height = max(
                    content_height,
                    child.winfo_rooty() - origin_y + child.winfo_reqheight(),
                )
                pending.extend(child.winfo_children())
        # Geometry and widget identity can both change during responsive
        # pagination. Only semantic actions advance the content revision.
        context = (self.scroll_canvas.master.winfo_width(), available_height,
                   getattr(self, "_scrollbar_content_revision", 0))
        if context != getattr(self, "_scrollbar_reflow_context", None):
            self._scrollbar_reflow_context = context
            self._scrollbar_hide_trial = False
            self._scrollbar_latched = False
        overflows = content_height > available_height
        is_visible = bool(self.scrollbar.winfo_manager())
        if overflows and not is_visible:
            # If removing the gutter recreated overflow without a real resize
            # or content change, keep it until such a change. In this ambiguous
            # range the bar may have no scroll travel, but remains reachable and
            # the UI settles after at most one hide/show instead of oscillating.
            self._scrollbar_latched = self._scrollbar_hide_trial
            self.scrollbar.pack(
                side="right",
                fill="y",
                before=self.scroll_canvas,
            )
        elif not overflows and is_visible and not self._scrollbar_latched:
            self._scrollbar_hide_trial = True
            self.scrollbar.pack_forget()
            self.scroll_canvas.yview_moveto(0)

    @staticmethod
    def _wheel_scroll_units(event: tk.Event[tk.Misc]) -> int:
        delta = int(getattr(event, "delta", 0) or 0)
        if delta:
            magnitude = max(1, abs(delta) // 120)
            return -magnitude if delta > 0 else magnitude
        return {
            4: -1,
            5: 1,
        }.get(getattr(event, "num", None), 0)

    # Classic Aqua reports scrolling in lines; macOS treats a line as 10 pt.
    AQUA_LINE_PIXELS = 10

    @classmethod
    def _wheel_scroll_pixels(
        cls,
        event: tk.Event[tk.Misc],
        windowing_system: str,
        tk_version: float,
    ) -> int | None:
        """Return pixel travel where Tk reports raw macOS line deltas.

        Tk 8.6 on macOS sends a trackpad swipe as many small wheel events.
        Unit scrolling would move a tenth of the page for each one. Other
        platforms and Tk 9 Aqua send notches of 120 and keep unit scrolling.
        """
        if windowing_system != "aqua" or tk_version >= 8.7:
            return None
        delta = int(getattr(event, "delta", 0) or 0)
        return -delta * cls.AQUA_LINE_PIXELS if delta else None

    @staticmethod
    def _touchpad_scroll_pixels(packed_delta: int) -> int:
        """Decode Tk's ``<TouchpadScroll>`` delta into downward pixel travel."""
        delta_y = packed_delta & 0xFFFF
        if delta_y >= 0x8000:
            delta_y -= 0x10000
        return -delta_y

    def _content_overflows(self) -> bool:
        bounds = self.scroll_canvas.bbox("all")
        return (
            bounds is not None
            and bounds[3] - bounds[1] > self.scroll_canvas.winfo_height()
        )

    def _scroll_content_by_pixels(self, pixels: int) -> None:
        bounds = self.scroll_canvas.bbox("all")
        top = self.scroll_canvas.yview()[0]
        self.scroll_canvas.yview_moveto(top + pixels / (bounds[3] - bounds[1]))

    def _on_touchpad_scroll(self, event: tk.Event[tk.Misc]) -> str | None:
        if not self._event_is_over_scroll_content(getattr(event, "widget", None)):
            return None
        if not self._content_overflows():
            return None
        pixels = self._touchpad_scroll_pixels(int(getattr(event, "delta", 0) or 0))
        if pixels:
            self._scroll_content_by_pixels(pixels)
        return "break"

    def _event_is_over_scroll_content(
        self,
        widget: tk.Misc | None,
    ) -> bool:
        rail = getattr(self, "page_switcher", None)
        while widget is not None:
            if widget is self.scroll_canvas or (rail is not None and widget is rail):
                return True
            widget = getattr(widget, "master", None)
        return False

    def _on_mouse_wheel(
        self,
        event: tk.Event[tk.Misc],
    ) -> str | None:
        if not self._event_is_over_scroll_content(
            getattr(event, "widget", None)
        ):
            return None
        if not self._content_overflows():
            return None
        pixels = self._wheel_scroll_pixels(
            event, getattr(self, "_windowing_system", ""), tk.TkVersion,
        )
        if pixels is not None:
            self._scroll_content_by_pixels(pixels)
            return "break"
        units = self._wheel_scroll_units(event)
        if not units:
            return None
        self.scroll_canvas.yview_scroll(units, "units")
        return "break"

    def _allowed_accessory(self, value: object, slot: str) -> str:
        item_id = normalize_accessory(value, slot)
        return item_id if item_id in self.unlocked_accessories else "none"

    def _selected_outfit(self) -> dict[str, str]:
        return {slot: self._allowed_accessory(variable.get(), slot)
                for slot, variable in self.outfit_vars.items()}

    def _try_on_outfit(self, outfit: dict[str, str] | None, _label: str = "") -> None:
        """Show ``outfit`` on the cat stage until the pointer leaves the tile.

        The wardrobe passes the accessory's name too; the stage itself is the
        only try-on feedback, so the name is not shown.
        """
        self._try_on_frame = None
        if outfit is not None and self._preview_icon_path:
            try:
                image = load_frame(
                    Path(self._preview_icon_path).parent, self._preview_variant,
                    "idle", self._rail_art_size(), **outfit,
                )
                self._try_on_frame = ImageTk.PhotoImage(image, master=self.window)
            except (tk.TclError, OSError, ValueError):
                # The saved outfit's loop keeps running if the preview fails.
                self._try_on_frame = None
        if self._try_on_frame is not None:
            self.rail_preview.itemconfigure(self._rail_preview_image, image=self._try_on_frame)
            self.rail_preview.itemconfigure(self._rail_preview_placeholder, state="hidden")
        elif outfit is None:
            self._display_preview()

    def _refresh_outfit_preview(self) -> None:
        self._try_on_outfit(None)
        self._invalidate_scrollbar_reflow()
        self._preview_errors.clear()
        self._preview_attempts.clear()
        self._refresh_preview_error()
        self._preview_frames.clear()
        self._rail_preview_frames.clear()
        selected = CAT_STYLE_LABELS.get(self.cat_style.get(), "alternate")
        if selected in CAT_VARIANTS:
            self._preview_variant = selected
        poses = ("idle", "tap-left", "tap-right", "excited")
        self._load_preview_frames(self._preview_icon_path, (self._preview_variant,), poses)
        self._preview_queue = [
            (variant, pose) for variant in CAT_VARIANTS
            if variant != self._preview_variant for pose in poses
        ]
        if self._preview_hydration_after_id is None:
            self._preview_hydration_after_id = self.window.after_idle(self._hydrate_preview_step)
        self._display_preview()

    def _display_preview(self) -> None:
        sequence = ("idle", "tap-left", "idle", "tap-right", "excited", "idle")
        if not self._preview_frames:
            return
        selected = CAT_STYLE_LABELS.get(self.cat_style.get(), "alternate")
        if selected in CAT_VARIANTS:
            self._preview_variant = selected
        elif self._preview_step % len(sequence) == 0:
            variant_index = CAT_VARIANTS.index(self._preview_variant)
            self._preview_variant = CAT_VARIANTS[
                (variant_index + 1) % len(CAT_VARIANTS)
            ]
        pose = sequence[self._preview_step % len(sequence)]
        frames = self._preview_frames.get(self._preview_variant, {})
        if not frames and selected not in CAT_VARIANTS:
            self._preview_variant = next(iter(self._preview_frames))
        rail_frames = self._rail_preview_frames.get(self._preview_variant, {})
        rail_frame = rail_frames.get(pose, rail_frames.get("idle"))
        if self._try_on_frame is not None:
            # Hold the try-on pose instead of animating the saved outfit.
            rail_frame = None
        if rail_frame is not None:
            self.rail_preview.itemconfigure(self._rail_preview_image, image=rail_frame)
            self.rail_preview.itemconfigure(self._rail_preview_placeholder, state="hidden")

    def _animate_preview(self) -> None:
        self._display_preview()
        self._preview_step += 1
        self._after_id = self.window.after(520, self._animate_preview)

    def _settings_from_controls(self) -> AppSettings:
        return AppSettings(
            enabled=self.enabled.get(),
            cat_style=CAT_STYLE_LABELS[self.cat_style.get()],
            size_percent=round(self.size_percent.get()),
            hold_seconds=round(self.hold_seconds.get(), 1),
            placement=PLACEMENT_LABELS[self.placement.get()],
            launch_at_startup=self.launch_at_startup.get(),
            animations=self.animations.get(),
            sounds=self.sounds.get(),
            sound_volume=round(self.sound_volume.get()),
            metrics_view=self.metrics_view.get(),
            **self._selected_outfit(),
        ).normalized()

    def set_enabled(self, enabled: bool) -> None:
        """Reflect application state without treating it as a new user edit."""
        was_saving = self._saving
        self._saving = True
        try:
            self.enabled.set(enabled)
            self._last_saved_settings.enabled = enabled
        finally:
            self._saving = was_saving

    def _schedule_save(self, *_args: object) -> None:
        if self._saving:
            return
        if self._save_after_id is not None:
            self.window.after_cancel(self._save_after_id)
            self._save_after_id = None
        if (
            self._settings_from_controls() == self._last_saved_settings
            and not self._save_failed
        ):
            return
        self._save_after_id = self.window.after(200, self._save)

    def _save(self, *_args: object) -> bool:
        if self._saving:
            return True
        if self._save_after_id is not None:
            self.window.after_cancel(self._save_after_id)
            self._save_after_id = None
        settings = self._settings_from_controls()
        if settings == self._last_saved_settings and not self._save_failed:
            return True
        self._saving = True
        try:
            self._on_save(settings)
        except OSError as error:
            # Saving is silent; a failure is only logged, and the next change
            # or closing the window tries again.
            print(f"Cat Type: couldn't save settings: {error}", file=sys.stderr)
            self._save_failed = True
            return False
        else:
            # Applying settings can update controls, e.g. when macOS denies
            # Input Monitoring. Remember that result without saving it again.
            self._last_saved_settings = self._settings_from_controls()
            self._save_failed = False
            return True
        finally:
            self._saving = False

    def _save_from_shortcut(self, _event: tk.Event[tk.Misc]) -> str:
        self._save()
        return "break"

    def _close_from_shortcut(self, _event: tk.Event[tk.Misc]) -> str:
        self.close()
        return "break"

    @staticmethod
    def _content_fitted_height(
        opening_height: int,
        measured_height: int,
        content_height: int,
        viewport_height: int,
        available_height: int,
    ) -> int:
        required_height = measured_height + content_height - viewport_height
        return min(max(opening_height, required_height), available_height)

    @classmethod
    def _content_viewport_height(
        cls,
        window_height: int,
        footer_height: int,
    ) -> int:
        return max(
            1,
            window_height
            - footer_height
            - sum(cls.FOOTER_VERTICAL_PADDING)
            - cls.FOOTER_RULE_HEIGHT,
        )

    @classmethod
    def _fit_to_screen(
        cls,
        width: int,
        height: int,
        screen_width: int,
        screen_height: int,
    ) -> tuple[int, int]:
        available_width = max(
            1,
            screen_width - cls.SCREEN_HORIZONTAL_MARGIN,
        )
        available_height = max(
            1,
            screen_height - cls.SCREEN_VERTICAL_MARGIN,
        )
        return min(width, available_width), min(height, available_height)

    def _settle_content_layout(
        self,
        window_width: int,
        viewport_height: int,
    ) -> None:
        """Synchronize width-driven layout before measuring its height."""
        for _ in range(self.CONTENT_LAYOUT_SETTLE_PASSES):
            scrollbar_width = (
                self.scrollbar.winfo_reqwidth()
                if self.scrollbar.winfo_manager()
                else 0
            )
            rail = getattr(self, "page_switcher", None)
            rail_width = 0
            if rail is not None and rail.winfo_manager():
                padx = rail.pack_info()["padx"]
                rail_width = rail.winfo_reqwidth() + (
                    sum(map(int, padx)) if isinstance(padx, tuple) else int(padx) * 2
                )
            canvas_width = max(1, window_width - scrollbar_width - rail_width)
            self.scroll_canvas.itemconfigure(
                self._scroll_content_id,
                width=canvas_width,
            )
            self._apply_responsive_layout(canvas_width)
            self.window.update_idletasks()
            self._sync_scrollbar_visibility(viewport_height)
            self.window.update_idletasks()

    def _center_shell(self) -> None:
        width, height = self._fit_to_screen(self.PREFERRED_WIDTH, self.PREFERRED_HEIGHT,
            self.window.winfo_screenwidth(), self.window.winfo_screenheight())
        self.window.minsize(min(self.MIN_WIDTH, width), min(self.MIN_HEIGHT, height))
        x = max(4, (self.window.winfo_screenwidth() - width) // 2)
        y = max(4, (self.window.winfo_screenheight() - height - 32) // 2)
        self.window.geometry(f"{width}x{height}+{x}+{y}")

    def _center(self) -> None:
        self.window.update_idletasks()
        screen_width = self.window.winfo_screenwidth()
        screen_height = self.window.winfo_screenheight()
        available_width, available_height = self._fit_to_screen(
            screen_width,
            screen_height,
            screen_width,
            screen_height,
        )
        maximum_width, maximum_height = self.window.maxsize()
        if maximum_width > 0:
            available_width = min(available_width, maximum_width)
        if maximum_height > 0:
            available_height = min(available_height, maximum_height)
        self.window.minsize(
            min(self.MIN_WIDTH, available_width),
            min(self.MIN_HEIGHT, available_height),
        )
        width = min(self.window.winfo_width(), available_width)
        opening_height = min(self.window.winfo_height(), available_height)
        height = opening_height

        # Scrollbar visibility can change the responsive layout width. Settle
        # and remeasure until the content-fit height stabilizes.
        for _ in range(self.CONTENT_FIT_SETTLE_PASSES):
            self.window.geometry(f"{width}x{height}")
            self.window.update_idletasks()
            measured_height = self.window.winfo_height()
            viewport_height = self._content_viewport_height(
                measured_height - (self.title_bar.winfo_height() if hasattr(self, "title_bar") and self.title_bar.winfo_manager() else 0),
                self.footer.winfo_reqheight(),
            )
            self._settle_content_layout(width, viewport_height)
            bounds = self.scroll_canvas.bbox("all")
            content_height = bounds[3] - bounds[1] if bounds is not None else 0
            fitted_height = self._content_fitted_height(
                opening_height,
                measured_height,
                content_height,
                viewport_height,
                available_height,
            )
            if fitted_height == measured_height:
                height = fitted_height
                break
            height = fitted_height

        x = max(4, (screen_width - width) // 2)
        y = max(4, (screen_height - height - 32) // 2)
        self.window.geometry(f"{width}x{height}+{x}+{y}")

    def exists(self) -> bool:
        try:
            return bool(self.window.winfo_exists())
        except tk.TclError:
            return False

    def show(self) -> None:
        self.window.deiconify()
        self.window.lift()
        self.window.focus_force()

    def update_keystroke_count(self, count: int) -> None:
        self.usage_metrics.total_keystrokes = max(0, count)
        self._refresh_usage_metrics()

    def update_usage_metrics(self, metrics: UsageMetrics) -> None:
        self.usage_metrics = metrics
        self._refresh_usage_metrics()
        if self.active_page.get() == "Wardrobe" and hasattr(self, "wardrobe"):
            self.wardrobe.refresh_progress()

    def update_unlocks(
        self, unlocked: set[str], newly_unlocked: tuple[Accessory, ...] = (),
    ) -> None:
        """Pass newly earned items on to the Wardrobe, now or when it is built."""
        self._invalidate_scrollbar_reflow()
        self.unlocked_accessories = set(unlocked)
        if hasattr(self, "wardrobe"):
            self.wardrobe.update_unlocks(unlocked, newly_unlocked)
        else:
            self._pending_wardrobe_new_ids.update(item.id for item in newly_unlocked)

    def set_new_unlocks(self, newly_unlocked: tuple[Accessory, ...]) -> None:
        self._invalidate_scrollbar_reflow()
        if not newly_unlocked:
            return
        self.update_unlocks(self.unlocked_accessories, newly_unlocked)

    def set_update_state(self, state: UpdateUiState) -> None:
        """Show the update phase on the footer link: Update, Restart, ..."""
        previous = self._update_state
        self._update_state = state
        self.update_status_text.set(state.status)
        if (
            previous is not None
            and (previous.phase, previous.version) == (state.phase, state.version)
            and state.phase != "downloading"
        ):
            # Same phase, new wording: nothing on the link changes.
            return
        self._update_checking = state.phase in {"checking", "downloading"}
        self._update_status_expired = False
        self._refresh_update_footer()

    def set_update_status(self, text: str, checking: bool = False) -> None:
        """Show a plain status with no update phase behind it."""
        self._invalidate_scrollbar_reflow()
        self._update_state = None
        self.update_status_text.set(text)
        self._update_checking = checking
        self._update_status_expired = False
        self._refresh_update_footer()

    def close(self) -> None:
        try:
            if self._save_after_id is not None or self._save_failed:
                # One last attempt. A failure is only logged and never keeps
                # the window open, since nothing on screen could explain why.
                try:
                    self._save()
                except Exception as error:  # closing must never fail
                    print(f"Cat Type: couldn't save settings: {error!r}", file=sys.stderr)
            for name in ("_preview_hydration_after_id", "_shelves_after_id",
                         "_scroll_sync_after_id", "_update_revert_after_id",
                         "_loader_after_id", "_loader_reveal_after_id",
                         "_window_fade_after_id", "_loader_delay_after_id", "_settle_after_id"):
                callback = getattr(self, name, None)
                if callback is not None:
                    self.window.after_cancel(callback)
                    setattr(self, name, None)
            if self._after_id is not None:
                self.window.after_cancel(self._after_id)
                self._after_id = None
            # Tk deletes widget commands on destroy, but queued idle scripts
            # survive. Cancel timers owned by this window and its descendants.
            widgets = [self.window]
            commands = set()
            while widgets:
                widget = widgets.pop()
                commands.update(getattr(widget, "_tclCommands", ()) or ())
                widgets.extend(widget.winfo_children())
            for callback in self.window.tk.call("after", "info"):
                script = self.window.tk.call("after", "info", callback)[0]
                if str(script).split()[0] in commands:
                    self.window.tk.call("after", "cancel", callback)
            self.window.destroy()
        except tk.TclError:
            pass
        finally:
            on_close = self._on_close
            self._on_close = None
            if on_close is not None:
                on_close()
