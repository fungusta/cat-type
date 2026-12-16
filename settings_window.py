from __future__ import annotations

import math
import sys
import time
import tkinter as tk
from datetime import date, datetime, timedelta
from pathlib import Path
from tkinter import font as tkfont
from tkinter import ttk
from typing import Callable

from PIL import Image, ImageDraw, ImageTk

from app_version import APP_VERSION, IS_BETA_BUILD
from achievements_view import AchievementsView
from cat_artwork import load_frame
from cat_settings import CAT_VARIANTS, AppSettings
from usage_metrics import UsageMetrics
from cat_accessories import ACCESSORY_BY_ID, Accessory, normalize_accessory
from wardrobe_view import WardrobeView
from ui_surfaces import (
    BUTTON_CURSOR,
    MOTION_NORMAL_MS,
    RoundedPanel,
    RoundedChoice,
    RoundedAction,
    RoundedBadge,
    Tween,
    badge_image,
    blend,
    pill_border,
)
from window_chrome import ThemedTitleBar, NativeWindowChrome


CAT_STYLE_LABELS = {
    "Mix it up": "alternate",
    "Mushroom": "gray",
    "Donut": "ginger",
    "Peanut": "charcoal",
    "Leo": "brown-tabby",
    "Maru": "white",
    "Allie": "black-white",
}
PLACEMENT_LABELS = {
    "Above · right": "above-right",
    "Above · left": "above-left",
    "Below · right": "below-right",
    "Below · left": "below-left",
}


class Toggle(tk.Frame):
    """A small, friendly switch with a full-row click target."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        variable: tk.BooleanVar,
        title: str,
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
        self.switch.pack(side="right", padx=(12, 0))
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
    PREFERRED_WIDTH = 920
    PREFERRED_HEIGHT = 800
    MIN_WIDTH = 700
    MIN_HEIGHT = 480
    SCREEN_HORIZONTAL_MARGIN = 40
    SCREEN_VERTICAL_MARGIN = 80
    # Measured on the page area only; the pinned rail sits outside it.
    TWO_COLUMN_BREAKPOINT = 600
    RAIL_STAGE_MIN = 64
    RAIL_STAGE_INSET = 12
    CONTENT_LAYOUT_SETTLE_PASSES = 2
    CONTENT_FIT_SETTLE_PASSES = 8
    FOOTER_VERTICAL_PADDING: tuple[int, int] = (12, 14)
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
        on_close: Callable[[], None] | None = None,
        requires_input_monitoring: bool = False,
        input_monitoring_granted: bool | None = None,
        input_monitoring_request_attempted: bool = False,
        on_request_input_monitoring: Callable[[], object] | None = None,
        unlocked_accessories: set[str] | None = None,
        newly_unlocked: tuple[Accessory, ...] = (),
    ) -> None:
        self._on_save = on_save
        self.unlocked_accessories = set(unlocked_accessories or ())
        self._achievements_unread = bool(newly_unlocked)
        self._new_achievement_ids = {item.id for item in newly_unlocked}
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
        self._privacy_details_visible = False
        self._saving = False
        self._save_failed = False
        self._save_after_id: str | None = None
        self._save_feedback_after_id: str | None = None
        self._after_id: str | None = None
        self._preview_hydration_after_id: str | None = None
        self._preview_attempts: dict[tuple[str, str], int] = {}
        self._preview_errors: set[tuple[str, str]] = set()
        self._shelves_after_id: str | None = None
        self._startup_fit_remaining = 6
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
        # Startup sizing owns the window until the person resizes it.
        self._startup_fit_owned = True
        self._window_fade_step = 0
        self._window_fade_after_id: str | None = None
        self._loader_delay_after_id: str | None = None
        self._scroll_sync_after_id: str | None = None
        self._pending_wardrobe_new_ids = {item.id for item in newly_unlocked}
        self._pending_achievement_new_ids = {item.id for item in newly_unlocked}
        self._preview_step = 0
        self._preview_variant = "gray"
        self._preview_frames: dict[str, dict[str, ImageTk.PhotoImage]] = {}
        self._rail_preview_frames: dict[str, dict[str, ImageTk.PhotoImage]] = {}
        self._rail_preview_sources: dict[str, dict[str, Image.Image]] = {}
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
        self.fade_seconds = tk.DoubleVar(value=settings.fade_seconds)
        self.placement = tk.StringVar(
            value=self._label_for(PLACEMENT_LABELS, settings.placement)
        )
        self.launch_at_startup = tk.BooleanVar(value=settings.launch_at_startup)
        self.animations = tk.BooleanVar(value=settings.animations)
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
        self._update_checking = False
        self.update_status_text = tk.StringVar(value=update_status)
        self.input_monitoring_status_text = tk.StringVar(value="")
        self.save_status = tk.StringVar(value="")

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
            self.fade_seconds,
            self.placement,
            self.launch_at_startup,
            self.animations,
            self.metrics_view,
            *self.outfit_vars.values(),
        ):
            variable.trace_add("write", self._save)
        self.size_percent.trace_add("write", self._schedule_save)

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
            "display_compact": tkfont.Font(
                self.window,
                family=display,
                size=26,
                weight=display_weight,
            ),
            # Headline numbers on the Metrics stat cards.
            "stat": tkfont.Font(
                self.window,
                family=display,
                size=22,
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
        # rail stage, which can be larger at high DPI and shrinks on short windows.
        render_size = max(148, self._rail_stage_max - self.RAIL_STAGE_INSET * 2)
        for variant in (variants or CAT_VARIANTS):
            vector_frames = self._preview_frames.setdefault(variant, {})
            rail_frames = self._rail_preview_frames.setdefault(variant, {})
            sources = self._rail_preview_sources.setdefault(variant, {})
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
                # Only rendered poses are kept for stage resizes; failed ones
                # stay with the bounded hydration retry.
                sources[name] = image
            self._preview_frames[variant] = vector_frames
            self._rail_preview_frames[variant] = rail_frames

    @staticmethod
    def _resized_art(image: Image.Image, size: int) -> Image.Image:
        if image.size == (size, size):
            return image
        return image.resize((size, size), getattr(Image, "Resampling", Image).LANCZOS)

    def _rail_art_size(self) -> int:
        return max(1, self._rail_stage_size - self.RAIL_STAGE_INSET * 2)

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
        self.scroll_host.bind("<Configure>", self._fit_rail_mode, add="+")
        self.scroll_host.bind("<Configure>", self._fit_rail_stage, add="+")
        self.page_switcher.content.bind("<Configure>", self._fit_rail_stage, add="+")

        self.columns = tk.Frame(self.page_host, background=self.BACKGROUND)
        self.page_heading = tk.Frame(self.page_host, background=self.BACKGROUND)
        self.page_heading.pack(fill="x", pady=(0, 12))
        self.page_heading_text = tk.StringVar(value=self.active_page.get())
        self.page_heading_label = tk.Label(
            self.page_heading,
            textvariable=self.page_heading_text,
            background=self.BACKGROUND,
            foreground=self.INK,
            font=self.fonts["display_compact"],
            anchor="w",
            justify="left",
        )
        self.page_heading_label.grid(row=0, column=0, sticky="w")
        self.page_heading.grid_columnconfigure(0, weight=1)
        self.page_heading_actions = tk.Frame(self.page_heading, background=self.BACKGROUND)
        self.page_heading_actions.grid_columnconfigure(0, weight=1)
        self.page_heading.bind("<Configure>", self._reflow_page_heading)
        self.save_status_surface = RoundedPanel(
            self.page_heading_actions,
            background=self.BACKGROUND,
            fill=self.ACCENT,
            border=pill_border(self.ACCENT),
            # The label is a plain rectangle on the face: a softer corner and
            # an 8px inset keep its corners inside the curve, so the pill
            # edge stays smooth instead of showing the label's square corners.
            radius=10,
            padding=8,
        )
        self.save_status_label = tk.Label(
            self.save_status_surface.content,
            textvariable=self.save_status,
            background=self.ACCENT,
            foreground=self.INK,
            font=self.fonts["control"],
            anchor="center",
            justify="center",
        )
        self.save_status_label.pack(fill="both", expand=True)
        self.save_status.trace_add("write", self._refresh_save_status_surface)
        self._refresh_save_status_surface()
        self.columns.pack(fill="x")
        self.columns.grid_columnconfigure(0, weight=1)
        self.settings_shelves: list[tk.Misc] = []
        self.settings_shelf_titles: list[str] = []

        self._page_views: dict[str, tk.Misc] = {"Settings": self.columns}
        self._page_factories: dict[str, Callable[[], tk.Misc]] = {
            "Metrics": self._create_metrics_page,
            "Wardrobe": self._create_wardrobe_page,
            "Achievements": self._create_achievements_page,
        }
        self.mix_it_up_button = RoundedAction(
            self.page_heading_actions,
            text="Mix it up",
            command=self._mix_wardrobe,
            style=self.primary_button_style,
            cursor=BUTTON_CURSOR,
            takefocus=True,
        )
        self._refresh_page_heading_actions()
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
        if self._startup_fit_owned:
            self._fit_hydrated_content()
        signature = (self.window.geometry(), self.scroll_canvas.bbox("all"))
        settled = signature == self._settle_signature
        if not settled and time.monotonic() < self._settle_deadline:
            self._settle_signature = signature
            self._settle_after_id = self.window.after(
                self.SETTLE_FRAME_MS, self._check_layout_settled,
            )
            return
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
        if not hasattr(self, "_shelf_builders"):
            self._shelf_builders = [self._build_appearance_card, self._build_behavior_card, self._build_updates_card]
        # All three cards take tens of milliseconds together. Building them
        # in one pass, ahead of the queued cat previews, lets the window
        # appear complete instead of filling in card by card.
        while self._shelf_builders:
            self._shelf_builders.pop(0)(self.columns)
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
        desired = min(available, max(self.window.winfo_height(), bounds[3] - bounds[1] + self.footer.winfo_reqheight() + chrome_height + 26))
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
            on_change=self._refresh_outfit_preview, on_achievement=self._show_achievement,
            palette=self._reward_palette(), fonts=self.fonts,
            responsive_width=self._stable_scroll_layout_width,
            on_content_change=self._invalidate_scrollbar_reflow,
            on_try_on=self._try_on_outfit, metrics=lambda: self.usage_metrics)
        self.wardrobe.update_unlocks(self.unlocked_accessories, tuple(
            ACCESSORY_BY_ID[item] for item in self._pending_wardrobe_new_ids))
        self._pending_wardrobe_new_ids.clear()
        self._display_preview()
        return self.wardrobe

    def _create_achievements_page(self) -> tk.Misc:
        self.achievements = AchievementsView(
            self.page_host, assets_root=self._assets_root,
            metrics=self.usage_metrics, unlocked=self.unlocked_accessories,
            palette=self._reward_palette(), fonts=self.fonts,
            responsive_width=self._stable_scroll_layout_width,
            on_content_change=self._invalidate_scrollbar_reflow)
        self.achievements.mark_new(tuple(
            ACCESSORY_BY_ID[item] for item in self._pending_achievement_new_ids))
        self._pending_achievement_new_ids.clear()
        return self.achievements

    def _stable_scroll_layout_width(self, width: int) -> int:
        # Reserve the scrollbar's width for responsive breakpoints even when
        # it is hidden. Otherwise changing visibility can switch card modes
        # or page size, reverse overflow, and toggle the bar indefinitely.
        gutter = 0 if self.scrollbar.winfo_manager() else self.scrollbar.winfo_reqwidth()
        return max(1, width - gutter)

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
        page_labels = ("Settings", "Metrics", "Wardrobe", "Achievements")
        # Each item draws an icon before its label; budget it like the label's
        # leading spaces in RoundedChoice (icon plus gap, rounded up a space).
        control = self.fonts["control"]
        icon = round(control.metrics("linespace") * .8)
        gap = max(5, round(icon * .35))
        icon_room = icon + gap + control.measure(" ")
        # Achievements also makes room for its unread badge, so the rail does
        # not change width when one appears.
        badge_room = gap + badge_image(self.ACHIEVEMENTS_BADGE, icon).width + control.measure(" ")
        choice_widths = {
            label: control.measure(label) + icon_room + (14 * 2) + 8
            + (badge_room if label == "Achievements" else 0)
            for label in page_labels
        }
        rail_content_width = max(134, max(choice_widths.values()) + 10)
        # The stage is a square as wide as the nav pills, so the cat is the
        # largest thing in the rail without taking width from the page.
        dpi_scale = float(self.window.tk.call("tk", "scaling")) / (96 / 72)
        self._rail_stage_max = rail_content_width - 8
        self._rail_stage_min = min(self._rail_stage_max, round(self.RAIL_STAGE_MIN * dpi_scale))
        self._rail_stage_size = self._rail_stage_max
        self.page_switcher = RoundedPanel(
            rail_parent,
            background=self.BACKGROUND,
            fill=self.CARD,
            border=self.BORDER,
            radius=20,
            padding=10,
        )
        # Pinned outside the scrolling page so the cat is always in view.
        self.page_switcher.pack(
            side="left", anchor="n", padx=(26, 18), pady=(24, 18),
            before=self.scroll_canvas,
        )
        tabs = self.page_switcher.content
        tabs.configure(padx=4, pady=8)
        tabs.grid_columnconfigure(0, weight=1)
        stage = self._rail_stage_size
        self.rail_preview = tk.Canvas(
            tabs,
            width=stage,
            height=stage,
            background=self.CARD,
            highlightthickness=0,
        )
        self.rail_preview.grid(row=0, column=0, pady=(0, 10))
        self._rail_stage_corners = self._render_rail_stage_corners()
        self._rail_preview_image = self.rail_preview.create_image(stage // 2, stage // 2)
        # A text placeholder identifies the current cat before vector rendering.
        placeholder = self.cat_style.get()
        if CAT_STYLE_LABELS.get(placeholder) == "alternate":
            placeholder = self._label_for(CAT_STYLE_LABELS, self._preview_variant)
        self._rail_preview_placeholder = self.rail_preview.create_text(
            stage // 2, stage // 2, text=placeholder, width=stage - 16,
            fill=self.MUTED, font=self.fonts["small"], justify="center",
        )
        self._draw_rail_stage()
        self.rail_preview.bind("<Map>", self._start_hydration, add="+")
        nav = tk.Frame(tabs, background=self.CARD)
        nav.grid(row=1, column=0, sticky="ew")
        self.page_switcher.configure(width=rail_content_width + 20)
        self.page_switcher.content.configure(width=rail_content_width)
        self.page_host = tk.Frame(page_parent, background=self.BACKGROUND)
        self.page_host.grid(row=0, column=0, sticky="nsew", padx=(0, 26), pady=(24, 18))
        self.page_buttons: dict[str, tk.Radiobutton] = {}
        for index, label in enumerate(page_labels):
            text = tk.StringVar(master=self.window, value=label)
            if label == "Achievements":
                self._achievements_tab_text = text
            button = RoundedChoice(
                nav,
                textvariable=text,
                variable=self.active_page,
                value=label,
                command=self._switch_page,
                indicatoron=False,
                relief="flat",
                borderwidth=0,
                highlightthickness=2,
                highlightbackground=self.BORDER,
                highlightcolor=self.FOCUS,
                background=self.CARD,
                selectcolor=self.ACCENT,
                activebackground=self.PEACH,
                activeforeground=self.INK,
                foreground=self.INK,
                font=self.fonts["control"],
                padx=14,
                pady=12,
                cursor=BUTTON_CURSOR,
                takefocus=True,
                min_width=max(60, rail_content_width - 8),
                variant="ghost",
                icon=label.lower(),
            )
            button.grid(row=index, column=0, sticky="ew", pady=(0 if index == 0 else 4, 0))
            self.page_buttons[label] = button
        self.preview_error_surface = tk.Frame(tabs, background=self.CARD)
        self.preview_error_text = tk.StringVar(master=self.window, value="")
        tk.Label(
            self.preview_error_surface, textvariable=self.preview_error_text,
            background=self.CARD, foreground=self.INK,
            font=self.fonts["small"], wraplength=rail_content_width,
            justify="left", anchor="w",
        ).pack(fill="x", pady=(0, 6))
        self.preview_retry_button = RoundedAction(
            self.preview_error_surface, text="Retry previews",
            command=self._retry_preview_hydration,
            style=self.secondary_button_style, takefocus=True,
        )
        self.preview_retry_button.pack(anchor="w")
        self._rail_expanded_width = rail_content_width
        self._rail_expanded_stage = (self._rail_stage_min, self._rail_stage_max)
        self.rail_compact = False
        self._refresh_page_buttons()
        self._refresh_achievement_indicator()

    RAIL_STAGE_RADIUS = 18
    ACHIEVEMENTS_BADGE = "NEW"
    RAIL_OUTER = 26 + 18 + 20  # rail padx plus its shelf padding

    def _fit_rail_mode(self, _event: tk.Event[tk.Misc] | None = None) -> None:
        """Collapse the rail to icons when a full rail would crowd the page.

        At high display scaling in a narrow window the labelled rail could
        leave the page a sliver, stretching it into a very tall column.
        """
        window_width = self.window.winfo_width()
        if window_width <= 1 or not hasattr(self, "_rail_expanded_width"):
            return
        expanded = self._rail_expanded_width
        page_beside_full_rail = window_width - expanded - self.RAIL_OUTER - 26
        # A small margin keeps the rail from flipping back and forth at the edge.
        compact = page_beside_full_rail < expanded + (24 if self.rail_compact else 0)
        if compact != self.rail_compact:
            self._set_rail_compact(compact)

    def _set_rail_compact(self, compact: bool) -> None:
        self.rail_compact = compact
        self._invalidate_scrollbar_reflow()
        for button in self.page_buttons.values():
            button.set_compact(compact)
        if compact:
            width = max(button._size[0] for button in self.page_buttons.values()) + 8
            self._rail_stage_max = width - 8
            self._rail_stage_min = min(self._rail_stage_min, self._rail_stage_max)
        else:
            width = self._rail_expanded_width
            self._rail_stage_min, self._rail_stage_max = self._rail_expanded_stage
        self.page_switcher.configure(width=width + 20)
        self.page_switcher.content.configure(width=width)
        self._fit_rail_stage()

    def _render_rail_stage_corners(self) -> tuple[ImageTk.PhotoImage, ...]:
        """Anti-aliased stage corners, rendered once for every stage size."""
        radius, scale = self.RAIL_STAGE_RADIUS, 4
        tile_size = radius * 2 + 1
        tile = Image.new("RGB", (tile_size * scale, tile_size * scale), self.CARD)
        ImageDraw.Draw(tile).rounded_rectangle(
            (0, 0, tile_size * scale - 1, tile_size * scale - 1), radius=radius * scale,
            fill=self.CHIP, outline=self.BORDER, width=scale,
        )
        tile = tile.resize((tile_size, tile_size), getattr(Image, "Resampling", Image).LANCZOS)
        far = tile_size - radius
        boxes = ((0, 0), (far, 0), (0, far), (far, far))
        return tuple(
            ImageTk.PhotoImage(tile.crop((x, y, x + radius, y + radius)), master=self.window)
            for x, y in boxes
        )

    def _draw_rail_stage(self) -> None:
        # Resizing only moves canvas items: no new images, so a short window
        # cannot fail or stall on rendering the stage itself.
        canvas, size, radius = self.rail_preview, self._rail_stage_size, self.RAIL_STAGE_RADIUS
        canvas.delete("stage")
        far = size - radius
        for x0, y0, x1, y1 in ((radius, 0, far, size), (0, radius, size, far)):
            canvas.create_rectangle(x0, y0, x1, y1, fill=self.CHIP, width=0, tags="stage")
        for line in ((radius, 0, far, 0), (radius, size - 1, far, size - 1),
                     (0, radius, 0, far), (size - 1, radius, size - 1, far)):
            canvas.create_line(*line, fill=self.BORDER, tags="stage")
        for image, (x, y) in zip(self._rail_stage_corners,
                                 ((0, 0), (far, 0), (0, far), (far, far))):
            canvas.create_image(x, y, image=image, anchor="nw", tags="stage")
        canvas.tag_lower("stage")

    def _fit_rail_stage(self, _event: tk.Event[tk.Misc] | None = None) -> None:
        # Short windows trade stage size for keeping every nav item reachable.
        content = self.page_switcher.content
        host_height = self.scroll_host.winfo_height()
        if content.winfo_reqheight() <= 1 or host_height <= 1:
            return
        other_height = content.winfo_reqheight() - self._rail_stage_size
        chrome = 24 + 18 + self.page_switcher._padding * 2
        available = host_height - chrome - other_height
        target = max(self._rail_stage_min, min(self._rail_stage_max, available))
        if target < self._rail_stage_max:
            target -= target % 8
        target = max(self._rail_stage_min, target)
        if target == self._rail_stage_size:
            return
        self._rail_stage_size = target
        self.rail_preview.configure(width=target, height=target)
        for item in (self._rail_preview_image, self._rail_preview_placeholder):
            self.rail_preview.coords(item, target // 2, target // 2)
        self.rail_preview.itemconfigure(self._rail_preview_placeholder, width=target - 16)
        self._draw_rail_stage()
        art_size = self._rail_art_size()
        for variant, sources in self._rail_preview_sources.items():
            frames = self._rail_preview_frames.setdefault(variant, {})
            for name, image in list(sources.items()):
                try:
                    frames[name] = ImageTk.PhotoImage(
                        self._resized_art(image, art_size), master=self.window,
                    )
                except tk.TclError:
                    # Same recovery as a failed first render: drop the pose
                    # and let the visible Retry previews action rebuild it.
                    del sources[name]
                    frames.pop(name, None)
                    self._preview_frames.get(variant, {}).pop(name, None)
                    self._preview_errors.add((variant, name))
        self._refresh_preview_error()
        self._display_preview()

    def _refresh_achievement_indicator(self) -> None:
        if not hasattr(self, "_achievements_tab_text"):
            return
        button = self.page_buttons.get("Achievements")
        if button is not None:
            button.set_badge(self.ACHIEVEMENTS_BADGE if self._achievements_unread else "")

    def _refresh_page_buttons(self) -> None:
        selected = self.active_page.get()
        for label, button in self.page_buttons.items():
            is_selected = label == selected
            button.configure(
                background=self.ACCENT if is_selected else self.CARD,
                selectcolor=self.ACCENT if is_selected else self.CARD,
                foreground=self.INK,
                highlightbackground=self.FOCUS if is_selected else self.BORDER,
            )

    def _switch_page(self) -> None:
        self._invalidate_scrollbar_reflow()
        selected = self.active_page.get()
        if selected != "Settings":
            self._startup_fit_remaining = 0
            self._startup_fit_owned = False
            # Other pages build at once; only the settings cards need covering.
            self._hide_settings_loader()
            self._reveal_window()
        else:
            self._show_settings_loader()
            if (self._startup_hydration_started and self._shelves_after_id is None
                    and not hasattr(self, "check_for_updates_button")):
                self._shelves_after_id = self.window.after_idle(self._build_settings_shelves)
        if hasattr(self, "page_heading_text"):
            self.page_heading_text.set(selected)
        self._refresh_page_heading_actions()
        if selected == "Achievements":
            self._achievements_unread = False
            self._new_achievement_ids.clear()
            self._refresh_achievement_indicator()
        self._refresh_page_buttons()
        for page in self._page_views.values():
            page.pack_forget()
        self._try_on_outfit(None)
        self._ensure_page(selected).pack(fill="x")
        if selected == "Metrics":
            self._refresh_usage_metrics()
        elif selected == "Achievements":
            self.achievements.update_progress(self.usage_metrics, self.unlocked_accessories)
        elif selected == "Wardrobe":
            self.wardrobe.refresh_progress()
        self.scroll_canvas.yview_moveto(0)
        if self._scroll_sync_after_id is not None:
            self.window.after_cancel(self._scroll_sync_after_id)
        self._scroll_sync_after_id = self.window.after_idle(self._sync_scrollbar_visibility)

    def _mix_wardrobe(self) -> None:
        self.wardrobe.mix_it_up()

    def _open_placement_menu(self) -> None:
        menu = tk.Menu(
            self.window,
            tearoff=False,
            background=self.CARD,
            foreground=self.INK,
            activebackground=self.PEACH,
            activeforeground=self.INK,
            font=self.fonts["body"],
        )
        for label in PLACEMENT_LABELS:
            menu.add_radiobutton(
                label=label,
                variable=self.placement,
                value=label,
            )
        try:
            menu.tk_popup(
                self.placement_control.winfo_rootx(),
                self.placement_control.winfo_rooty()
                + self.placement_control.winfo_height(),
            )
        finally:
            menu.grab_release()

    def _refresh_page_heading_actions(self) -> None:
        if not hasattr(self, "mix_it_up_button"):
            return
        if self.active_page.get() == "Wardrobe":
            if not self.mix_it_up_button.winfo_manager():
                self.mix_it_up_button.grid(row=0, column=0, sticky="w")
        else:
            self.mix_it_up_button.grid_remove()
        self._reflow_page_heading()

    def _reflow_page_heading(self, _event: tk.Event[tk.Misc] | None = None) -> None:
        width = self.page_heading.winfo_width()
        title = self.page_heading_text.get()
        status = self.save_status.get()
        has_mix = self.active_page.get() == "Wardrobe" and hasattr(self, "mix_it_up_button")
        layout = (width, title, status, has_mix)
        if width <= 1 or layout == getattr(self, "_page_heading_layout", None):
            return
        self._page_heading_layout = layout
        title_width = self.fonts["display_compact"].measure(title) + 4
        mix_width = 0
        if has_mix:
            button = self.mix_it_up_button
            mix_width = max(68, tkfont.Font(button, font=button._font).measure(button.cget("text")) + 24)
            button.fit_width(width)
        status_width = 0
        if status:
            padding = self.save_status_surface._padding * 2 + 14
            natural_width = self.fonts["control"].measure(status) + 4 + padding
            status_width = min(width, natural_width)
            # Wrap only when the heading is narrower than the message; a wrap
            # length below the text's own width splits even "Saved!".
            wrap = 0 if natural_width <= width else max(1, status_width - padding - 4)
            self.save_status_label.configure(wraplength=wrap)
            self.save_status_surface.configure(width=status_width)
            self.save_status_surface.grid(row=0, column=1, sticky="e")
        action_width = mix_width + status_width + (12 if has_mix and status else 0)
        stacked = title_width + action_width + 16 > width
        self.page_heading_label.configure(wraplength=max(1, width - 8 if stacked else width - action_width - 20))
        self.page_heading_label.grid_configure(columnspan=2 if stacked else 1)
        if not action_width:
            self.page_heading_actions.grid_remove()
        else:
            self.page_heading_actions.grid(
                row=1 if stacked else 0, column=0 if stacked else 1,
                columnspan=2 if stacked else 1, sticky="ew" if stacked else "e",
                padx=0 if stacked else (16, 0), pady=(8, 0) if stacked else 0,
            )
            separate_status = bool(has_mix and status and action_width > width)
            if status:
                self.save_status_surface.grid_configure(
                    row=1 if separate_status else 0, column=0 if separate_status else 1,
                    columnspan=2 if separate_status else 1,
                    sticky="w" if separate_status else "e",
                    padx=0 if separate_status or not has_mix else (12, 0),
                    pady=(8, 0) if separate_status else 0,
                )

    def _show_achievement(self, accessory_id: str) -> None:
        self.active_page.set("Achievements")
        self._switch_page()
        self.window.update_idletasks()
        self.achievements.refresh_layout()
        self.window.update_idletasks()
        card = self.achievements.focus_reward(accessory_id)
        self.achievements.refresh_layout()
        self.window.update_idletasks()
        # Scroll in canvas coordinates so nested shelves remain visible after
        # the album wrapper changes the page's requested height.
        viewport_top = self.scroll_canvas.canvasy(0)
        viewport_height = self.scroll_canvas.winfo_height()
        card_top = (
            card.winfo_rooty()
            - self.scroll_canvas.winfo_rooty()
            + viewport_top
        )
        card_bottom = card_top + card.winfo_height()
        target = viewport_top
        if card_top < viewport_top:
            target = card_top - 12
        elif card_bottom > viewport_top + viewport_height:
            target = card_bottom - viewport_height + 12
        bounds = self.scroll_canvas.bbox("all")
        max_scroll = max(
            0,
            (bounds[3] - bounds[1] - viewport_height)
            if bounds is not None
            else 0,
        )
        scroll_extent = max(1, (bounds[3] - bounds[1]) if bounds is not None else 1)
        self.scroll_canvas.yview_moveto(
            max(0, min(target, max_scroll)) / scroll_extent
        )

    def _build_companion_card(self, parent: tk.Frame) -> None:
        card, content = self._card(parent, "Companion")
        self.enabled_toggle = Toggle(
            content,
            variable=self.enabled,
            title="Show my cat while I type",
            background=self.CARD,
            accent=self.ACCENT,
            ink=self.INK,
            title_font=self.fonts["control"],
        )
        self.enabled_toggle.pack(fill="x")
        counter = tk.Frame(content, background=self.BLUSH)
        counter.pack(fill="x", pady=(14, 0))
        self.keystroke_count_title = tk.Label(
            counter,
            text="All-time keystrokes",
            background=self.BLUSH,
            foreground=self.MUTED,
            font=self.fonts["small"],
        )
        self.keystroke_count_title.pack(
            side="left",
            padx=(12, 6),
            pady=10,
        )
        tk.Label(
            counter,
            textvariable=self.keystroke_count_text,
            background=self.BLUSH,
            foreground=self.ACCENT_DARK,
            font=self.fonts["section"],
        ).pack(side="right", padx=(6, 12), pady=8)
        self._divider(content).pack(fill="x", pady=13)
        self.launch_at_startup_toggle = Toggle(
            content,
            variable=self.launch_at_startup,
            title="Start Cat Type when I sign in",
            background=self.CARD,
            accent=self.ACCENT,
            ink=self.INK,
            title_font=self.fonts["control"],
        )
        self.launch_at_startup_toggle.pack(fill="x")
        if self._requires_input_monitoring:
            privacy = tk.Frame(content, background=self.CARD)
            privacy.pack(fill="x")
            self.privacy_details_button = RoundedAction(
                privacy,
                text="Privacy details",
                command=self._toggle_privacy_details,
                style=self.secondary_button_style,
            )
            self.privacy_details_button.pack(anchor="w")
            self.privacy_explanation = tk.Label(
                privacy,
                text=(
                    "Privacy: Cat Type observes key-press events and primary "
                    "mouse clicks only to animate and position the cat and count "
                    "aggregate activity. It keeps only the latest click position "
                    "for up to eight seconds. It never stores key names, typed "
                    "text, app names, or window titles, and it never sends usage "
                    "data."
                ),
                background=self.CARD,
                foreground=self.MUTED,
                font=self.fonts["small"],
                justify="left",
                wraplength=330,
            )
            permission = tk.Frame(content, background=self.BLUSH)
            permission.pack(fill="x", pady=(12, 0))
            tk.Label(
                permission,
                textvariable=self.input_monitoring_status_text,
                background=self.BLUSH,
                foreground=self.INK,
                font=self.fonts["small"],
                justify="left",
                wraplength=330,
            ).pack(fill="x", padx=12, pady=(10, 4))
            self.input_monitoring_button = RoundedAction(
                permission,
                command=self._handle_input_monitoring_action,
                style=self.primary_button_style,
            )
            self.input_monitoring_button.pack(
                anchor="e",
                padx=12,
                pady=(4, 10),
            )
            self.set_input_monitoring_status(
                self._input_monitoring_granted,
                request_attempted=self._input_monitoring_request_attempted,
            )
        card.pack(fill="x", pady=(0, 14))

    def _toggle_privacy_details(self) -> None:
        self._invalidate_scrollbar_reflow()
        self._privacy_details_visible = not self._privacy_details_visible
        if self._privacy_details_visible:
            self.privacy_explanation.pack(fill="x", pady=(8, 0))
            self.privacy_details_button.configure(text="Hide privacy details")
        else:
            self.privacy_explanation.pack_forget()
            self.privacy_details_button.configure(text="Privacy details")
        if self._scroll_sync_after_id is not None:
            self.window.after_cancel(self._scroll_sync_after_id)
        self._scroll_sync_after_id = self.window.after_idle(self._sync_scrollbar_visibility)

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
            self.input_monitoring_status_text.set(
                "Input Monitoring is on. Your cat can see you type."
            )
            self.input_monitoring_button.configure(
                text="Input Monitoring On",
                state="disabled",
                style=self.secondary_button_style,
            )
            return
        self.input_monitoring_status_text.set(
            "Waiting for Cat Type to be switched on in System Settings."
            if request_attempted
            else "Your cat needs Input Monitoring to notice your typing."
        )
        self.input_monitoring_button.configure(
            text="Show Setup Steps" if request_attempted else "Set Up Input Monitoring…",
            state=(
                "normal"
                if self._on_request_input_monitoring is not None
                else "disabled"
            ),
            style=self.primary_button_style,
        )

    def _build_metrics_page(self, parent: tk.Frame) -> None:
        self.metrics_page = tk.Frame(parent, background=self.BACKGROUND)
        # Keep the aggregate label available to integrations that update the
        # legacy counter live; the visible summary uses the All time row.
        self.keystroke_count_title = tk.Label(
            self.metrics_page,
            text="All-time keystrokes",
            background=self.BACKGROUND,
            foreground=self.MUTED,
            font=self.fonts["small"],
        )

        activity_card, activity_content = self._card(self.metrics_page, "Activity")
        self.metrics_activity_shelf = activity_card
        self.metrics_activity_content = activity_content
        self.metrics_summary = tk.Frame(activity_content, background=self.CARD)
        self.metrics_summary.pack(fill="x", pady=(4, 0))
        self.metric_stat_rows: list[RoundedPanel] = []
        self.metric_stat_values: list[tk.Label] = []
        self._metric_stat(
            self.metrics_summary,
            label="Today",
            value=self.metrics_today_text,
        )
        self._metric_stat(
            self.metrics_summary,
            label="Last 7 days",
            value=self.metrics_week_text,
        )
        self._metric_stat(
            self.metrics_summary,
            label="All time",
            value=self.metrics_total_text,
        )
        self._divider(activity_content, color="#F1ECE7").pack(fill="x", pady=14)
        self._build_metrics_controls(activity_content)
        self.metrics_chart = tk.Canvas(
            activity_content,
            # Tall enough for a two-line tooltip at any text scaling.
            height=max(300, self.fonts["small"].metrics("linespace") * 12),
            background=self.CARD,
            highlightthickness=2,
            highlightbackground=self.CARD,
            highlightcolor=self.FOCUS,
            takefocus=True,
        )
        self.metrics_navigation = metrics_navigation = tk.Frame(
            activity_content,
            background=self.CARD,
        )
        metrics_navigation.pack(fill="x", pady=(16, 8))
        metrics_navigation.grid_columnconfigure(1, weight=1)
        self.metrics_previous_button = RoundedAction(
            metrics_navigation,
            text="← Previous",
            command=lambda: self._navigate_metrics_period(-1),
            style=self.secondary_button_style,
            takefocus=True,
        )
        self.metrics_previous_button.grid(row=0, column=0, sticky="w")
        self.metrics_interval_label = tk.Label(
            metrics_navigation,
            textvariable=self.metrics_interval_text,
            background=self.CARD,
            foreground=self.MUTED,
            font=self.fonts["small"],
            justify="center",
        )
        self.metrics_interval_label.grid(row=0, column=1, padx=12)
        self.metrics_next_button = RoundedAction(
            metrics_navigation,
            text="Next →",
            command=lambda: self._navigate_metrics_period(1),
            style=self.secondary_button_style,
            takefocus=True,
        )
        self.metrics_next_button.grid(row=0, column=2, sticky="e")
        metrics_navigation.bind("<Configure>", self._reflow_metrics_navigation)
        self.metrics_interval_text.trace_add(
            "write", lambda *_args: self._reflow_metrics_navigation()
        )
        self.metrics_chart.pack(fill="x")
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
        activity_card.pack(fill="x", pady=(0, 14))

    def _build_metrics_controls(self, parent: tk.Frame) -> None:
        self.metrics_controls = controls = tk.Frame(parent, background=self.CARD)
        controls.pack(fill="x")
        controls.grid_columnconfigure(0, weight=1)
        controls.grid_columnconfigure(1, weight=1)

        range_control = tk.Frame(controls, background=self.CARD)
        range_control.grid(row=0, column=0, sticky="ew", padx=(0, 20))
        range_control.grid_columnconfigure(1, weight=1)
        self.metrics_range_label = tk.Label(
            range_control,
            text="Range",
            background=self.CARD,
            foreground=self.MUTED,
            font=self.fonts["tiny"],
        )
        self.metrics_range_label.grid(row=0, column=0, sticky="w", padx=(0, 12))
        ranges = tk.Frame(range_control, background=self.CARD)
        ranges.grid(row=0, column=1, sticky="e")
        self.metrics_range_buttons: dict[int, tk.Radiobutton] = {}
        for index, (label, days) in enumerate(
            (("1d", 1), ("7d", 7), ("30d", 30))
        ):
            button = RoundedChoice(
                ranges,
                text=label,
                variable=self.metrics_range_days,
                value=days,
                command=self._change_metrics_range,
                indicatoron=False,
                relief="flat",
                borderwidth=0,
                highlightthickness=1,
                highlightbackground=self.BORDER,
                background=self.CARD,
                selectcolor=self.ACCENT,
                activebackground=self.PEACH,
                foreground=self.INK,
                font=self.fonts["small"],
                padx=12,
                pady=5,
                cursor=BUTTON_CURSOR,
                takefocus=True,
            )
            button.grid(row=0, column=index)
            self.metrics_range_buttons[days] = button

        view_control = tk.Frame(controls, background=self.CARD)
        view_control.grid(row=0, column=1, sticky="ew")
        view_control.grid_columnconfigure(1, weight=1)
        self.metrics_view_label = tk.Label(
            view_control,
            text="View",
            background=self.CARD,
            foreground=self.MUTED,
            font=self.fonts["tiny"],
        )
        self.metrics_view_label.grid(row=0, column=0, sticky="w", padx=(0, 12))
        views = tk.Frame(view_control, background=self.CARD)
        views.grid(row=0, column=1, sticky="e")
        self.metrics_view_buttons: dict[str, tk.Radiobutton] = {}
        for index, (label, view) in enumerate(
            (("Line", "line"), ("Columns", "columns"))
        ):
            button = RoundedChoice(
                views,
                text=label,
                variable=self.metrics_view,
                value=view,
                command=self._change_metrics_view,
                indicatoron=False,
                relief="flat",
                borderwidth=0,
                highlightthickness=1,
                highlightbackground=self.BORDER,
                background=self.CARD,
                selectcolor=self.ACCENT,
                activebackground=self.PEACH,
                foreground=self.INK,
                font=self.fonts["small"],
                padx=12,
                pady=5,
                cursor=BUTTON_CURSOR,
                takefocus=True,
            )
            button.grid(row=0, column=index)
            self.metrics_view_buttons[view] = button

        last_controls_width: int | None = None

        def reflow(event: tk.Event[tk.Misc]) -> None:
            nonlocal last_controls_width
            if event.width <= 1 or event.width == last_controls_width:
                return
            last_controls_width = event.width
            groups = (
                (range_control, self.metrics_range_label, ranges,
                 list(self.metrics_range_buttons.values())),
                (view_control, self.metrics_view_label, views,
                 list(self.metrics_view_buttons.values())),
            )
            natural_widths = [
                label.winfo_reqwidth() + 12
                + sum(button._natural_size[0] + max(0, button.winfo_reqwidth() - button._size[0])
                      for button in buttons)
                for _row, label, _choices, buttons in groups
            ]
            stacked = sum(natural_widths) + 20 > event.width
            controls.grid_columnconfigure(1, weight=0 if stacked else 1)
            range_control.grid_configure(padx=0 if stacked else (0, 20))
            view_control.grid_configure(
                row=1 if stacked else 0, column=0 if stacked else 1,
                pady=(10, 0) if stacked else 0,
            )
            for index, (row, label, choices, buttons) in enumerate(groups):
                available = event.width if stacked else natural_widths[index]
                choices_width = sum(
                    button._natural_size[0] + max(0, button.winfo_reqwidth() - button._size[0])
                    for button in buttons
                )
                wrap_label = label.winfo_reqwidth() + 12 + choices_width > available
                choices.grid_configure(
                    row=1 if wrap_label else 0, column=0 if wrap_label else 1,
                    columnspan=2 if wrap_label else 1,
                    sticky="w" if wrap_label else "e",
                    pady=(5, 0) if wrap_label else 0,
                )
                button_width = max(1, available // len(buttons))
                for button in buttons:
                    inset = max(0, button.winfo_reqwidth() - button._size[0])
                    button.fit_width(
                        max(1, button_width - inset)
                        if choices_width > available else button._natural_size[0]
                    )

        controls.bind("<Configure>", reflow)
        self._refresh_metrics_range_buttons()
        self._refresh_metrics_view_buttons()

    STAT_FILL = "#FBF7F2"

    def _metric_stat(
        self,
        parent: tk.Frame,
        *,
        label: str,
        value: tk.StringVar,
    ) -> None:
        """One headline total: a small label over a big number on a soft card."""
        card = RoundedPanel(
            parent, background=self.CARD, fill=self.STAT_FILL, border="#EFE7DF",
            radius=14, padding=14,
        )
        content = card.content
        title = tk.Label(
            content, text=label, background=self.STAT_FILL, foreground=self.MUTED,
            font=self.fonts["small"], anchor="w", justify="left",
        )
        title.pack(fill="x")
        number = tk.Label(
            content, textvariable=value, background=self.STAT_FILL, foreground=self.INK,
            font=self.fonts["stat"], anchor="w", justify="left",
        )
        number.pack(fill="x", pady=(2, 0))
        tk.Label(
            content, text="keystrokes", background=self.STAT_FILL, foreground=self.MUTED,
            font=self.fonts["tiny"], anchor="w", justify="left",
        ).pack(fill="x")
        value.trace_add("write", lambda *_args: self._reflow_metric_stats())
        self.metric_stat_rows.append(card)
        self.metric_stat_values.append(number)
        if len(self.metric_stat_rows) == 1:
            parent.bind("<Configure>", lambda _event: self._reflow_metric_stats(), add="+")

    def _reflow_metric_stats(self) -> None:
        """Lay the stat cards side by side when every number fits, else stack them."""
        parent = self.metrics_summary
        width = parent.winfo_width()
        values = tuple(label.cget("text") for label in self.metric_stat_values)
        layout = (width, values)
        if width <= 1 or layout == getattr(self, "_metric_stats_layout", None):
            return
        self._metric_stats_layout = layout
        gap = 10
        count = len(self.metric_stat_rows)
        padding = 14 * 2 + 8
        widest = max(self.fonts["stat"].measure(text) for text in values) + padding
        columns = count if widest * count + gap * (count - 1) <= width else 1
        for column in range(count):
            parent.grid_columnconfigure(
                column, weight=1 if column < columns else 0,
                uniform="metric-stats" if column < columns else "",
            )
        card_width = (width - gap * (columns - 1)) // columns
        for index, (card, number) in enumerate(zip(self.metric_stat_rows, self.metric_stat_values)):
            row, column = divmod(index, columns)
            card.grid(row=row, column=column, sticky="nsew",
                      padx=(0 if column == 0 else gap, 0), pady=(0 if row == 0 else gap, 0))
            wrap = max(1, card_width - padding)
            for label in card.content.winfo_children():
                if int(str(label.cget("wraplength"))) != wrap:
                    label.configure(wraplength=wrap)

    def _reflow_metrics_navigation(self, _event: tk.Event[tk.Misc] | None = None) -> None:
        navigation = self.metrics_navigation
        width = navigation.winfo_width()
        layout = (width, self.metrics_interval_text.get())
        if width <= 1 or layout == getattr(self, "_metrics_navigation_layout", None):
            return
        self._metrics_navigation_layout = layout
        previous_width, next_width = (
            max(68, tkfont.Font(button, font=button._font).measure(button.cget("text")) + 24)
            for button in (self.metrics_previous_button, self.metrics_next_button)
        )
        interval_width = self.fonts["small"].measure(self.metrics_interval_text.get()) + 4
        stacked = previous_width + next_width + interval_width + 24 > width
        for button in (self.metrics_previous_button, self.metrics_next_button):
            button.fit_width(max(1, width // 2 - 6))
            button.grid_configure(row=1 if stacked else 0)
        self.metrics_interval_label.configure(wraplength=max(1, width - 4))
        self.metrics_interval_label.grid_configure(
            row=0, column=0 if stacked else 1, columnspan=3 if stacked else 1,
            padx=0 if stacked else 12, pady=(0, 8) if stacked else 0,
        )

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
        selected = self.metrics_range_days.get()
        for days, button in self.metrics_range_buttons.items():
            is_selected = days == selected
            button.configure(
                background=self.ACCENT if is_selected else self.CARD,
                selectcolor=self.ACCENT if is_selected else self.CARD,
                foreground=self.INK,
                highlightbackground=(
                    self.FOCUS if is_selected else self.BORDER
                ),
            )

    def _change_metrics_view(self) -> None:
        self._metrics_selected_index = None
        self._refresh_metrics_view_buttons()
        self._draw_metrics()

    def _refresh_metrics_view_buttons(self) -> None:
        selected = self.metrics_view.get()
        for view, button in self.metrics_view_buttons.items():
            is_selected = view == selected
            button.configure(
                background=self.ACCENT if is_selected else self.CARD,
                selectcolor=self.ACCENT if is_selected else self.CARD,
                foreground=self.INK,
                highlightbackground=(
                    self.FOCUS if is_selected else self.BORDER
                ),
            )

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
    ) -> str:
        today = today or datetime.now().astimezone().date()
        if start == end:
            day_name = "Today" if end == today else end.strftime("%a")
            return f"{day_name} · {end.day} {end.strftime('%b %Y')}"
        if start.year == end.year and start.month == end.month:
            return f"{start.day}–{end.day} {end.strftime('%b %Y')}"
        if start.year == end.year:
            return (
                f"{start.day} {start.strftime('%b')}–"
                f"{end.day} {end.strftime('%b %Y')}"
            )
        return (
            f"{start.day} {start.strftime('%b %Y')}–"
            f"{end.day} {end.strftime('%b %Y')}"
        )

    @staticmethod
    def _metric_hour_label(day: date, hour: int) -> str:
        def short_hour(value: int) -> str:
            suffix = "am" if value < 12 else "pm"
            return f"{value % 12 or 12}{suffix}"

        return (
            f"{day.strftime('%a')}, {day.day} {day.strftime('%b %Y')} · "
            f"{short_hour(hour)}–{short_hour((hour + 1) % 24)}"
        )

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
        days = self.metrics_range_days.get()
        period_end = today + timedelta(days=self.metrics_period_offset * days)
        if days == 1:
            values = self.usage_metrics.hourly_series(period_end)
            labels = [
                {0: "12a", 6: "6a", 12: "12p", 18: "6p", 23: "11p"}.get(hour)
                for hour in range(24)
            ]
            exact_labels = [
                self._metric_hour_label(period_end, hour)
                for hour in range(24)
            ]
            visible_count = now.hour + 1 if period_end == today else 24
            interval_start = period_end
            interval_end = period_end
            empty_message = (
                "No activity recorded today yet"
                if period_end == today
                else "No activity recorded on this day"
            )
        else:
            series = self.usage_metrics.daily_series(days, ending_on=period_end)
            values = [count for _day, count in series]
            labels = [
                (
                    day.strftime("%a")
                    if days == 7
                    else day.strftime("%d %b")
                    if index % 5 == 0 or index == days - 1
                    else None
                )
                for index, (day, _count) in enumerate(series)
            ]
            exact_labels = [
                f"{day.strftime('%a')}, {day.day} {day.strftime('%b %Y')}"
                for day, _count in series
            ]
            visible_count = len(values)
            interval_start = series[0][0]
            interval_end = series[-1][0]
            empty_message = "Start typing to see your daily rhythm"
        self.metrics_interval_text.set(
            self._metric_interval_label(
                interval_start,
                interval_end,
                today=today,
            )
        )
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

    def _build_appearance_card(self, parent: tk.Frame) -> None:
        self.cat_style_card, self.cat_style_content = self._card(
            parent,
            "Companion",
        )
        self.settings_shelves.append(self.cat_style_card)
        self.settings_shelf_titles.append("Companion")
        content = self.cat_style_content
        # Keep the preview canvas as the rendering target for the animated cat,
        # but let the persistent rail own the visible preview in the studio
        # layout.
        self.preview_canvas = tk.Canvas(
            content,
            width=250,
            height=166,
            background=self.PEACH,
            highlightthickness=0,
        )
        self.preview_canvas.create_oval(
            24,
            132,
            228,
            160,
            fill="#E7D78B",
            outline="",
        )
        self.preview_canvas.create_text(
            218,
            24,
            text="✦",
            fill=self.ACCENT_DARK,
            font=self.fonts["symbol"],
        )
        self.preview_canvas.create_text(
            31,
            45,
            text="✦",
            fill="#D9BE4E",
            font=self.fonts["symbol"],
        )
        self._preview_image = self.preview_canvas.create_image(126, 84)
        _, choices = self._setting_row(
            content,
            "Cat style",
            "Choose the look that follows your outfit.",
            first=True,
        )
        self.cat_style_control = choices
        self.cat_style_buttons: dict[str, tk.Radiobutton] = {}
        columns = 2
        # Equal faces keep the style grid an even block instead of a ragged list.
        choice_width = max(
            self.fonts["control"].measure(label) for label in CAT_STYLE_LABELS
        ) + (8 * 2) + 8
        for index, label in enumerate(CAT_STYLE_LABELS):
            button = RoundedChoice(
                choices,
                text=label,
                variable=self.cat_style,
                value=label,
                indicatoron=False,
                relief="flat",
                borderwidth=0,
                highlightthickness=2,
                highlightbackground=self.BORDER,
                highlightcolor=self.ACCENT,
                background=self.BLUSH,
                selectcolor=self.PEACH,
                activebackground=self.PEACH,
                activeforeground=self.INK,
                foreground=self.INK,
                font=self.fonts["control"],
                padx=8,
                pady=8,
                cursor=BUTTON_CURSOR,
                min_width=choice_width,
            )
            button.grid(
                row=index // columns,
                column=index % columns,
                sticky="ew",
                padx=(0 if index % columns == 0 else 4, 0),
                pady=(0 if index < columns else 4, 0),
            )
            choices.grid_columnconfigure(index % columns, weight=1)
            self.cat_style_buttons[label] = button

        choice_columns = 2

        def reflow_choices(_event: tk.Event[tk.Misc]) -> None:
            nonlocal choice_columns
            buttons = list(self.cat_style_buttons.values())
            two_column_width = (
                max(button._natural_size[0] for button in buttons[::2])
                + max(button._natural_size[0] for button in buttons[1::2]) + 8
            )
            available = max(1, content.winfo_width())
            count = 2 if available >= two_column_width else 1
            for index, button in enumerate(buttons):
                button.fit_width(
                    max(1, available - 4) if count == 1 else button._natural_size[0]
                )
                if count != choice_columns:
                    button.grid_configure(
                        row=index // count, column=index % count,
                        padx=(4 if count == 2 and index % 2 else 0, 0),
                        pady=(0 if index < count else 4, 0),
                    )
            if count != choice_columns:
                choices.grid_columnconfigure(1, weight=1 if count == 2 else 0)
                choice_columns = count

        content.bind("<Configure>", reflow_choices, add="+")
        self.cat_style.trace_add(
            "write",
            lambda *_args: self._refresh_cat_style_buttons(),
        )
        self._refresh_cat_style_buttons()

        _, placement_controls = self._setting_row(
            content,
            "Favorite spot",
            "Where your typing companion settles in.",
        )
        placement_control = RoundedAction(
            placement_controls,
            text=self.placement.get(),
            command=self._open_placement_menu,
            style=self.secondary_button_style,
            cursor=BUTTON_CURSOR,
            takefocus=True,
        )
        placement_control.pack(side="right")
        self.placement_control = placement_control
        content.bind(
            "<Configure>",
            lambda event: placement_control.fit_width(event.width),
            add="+",
        )
        self.placement.trace_add(
            "write",
            lambda *_args: self.placement_control.configure(
                text=self.placement.get()
            ),
        )
        self._slider(
            content,
            "Preview scale",
            self.size_percent,
            60,
            175,
            lambda value: f"{round(float(value))}%",
            helper="Set how large your cat looks.",
            shelf_row=True,
        )
        self._slider(
            content,
            "Hang around",
            self.hold_seconds,
            0.5,
            5.0,
            lambda value: f"{float(value):.1f}s",
            helper="How long the cat stays after typing.",
            shelf_row=True,
        )
        self._slider(
            content,
            "Soft fade",
            self.fade_seconds,
            0.0,
            1.5,
            lambda value: f"{float(value):.1f}s",
            helper="Let the cat fade away gently.",
            shelf_row=True,
        )
        self.cat_style_card.pack(fill="x", pady=(0, 14))

    def _build_behavior_card(self, parent: tk.Frame) -> None:
        card, content = self._card(parent, "Behavior")
        self.enabled_toggle = Toggle(
            content,
            variable=self.enabled,
            title="Show my cat while I type",
            description="Keep the companion visible as you work.",
            background=self.CARD,
            accent=self.ACCENT,
            ink=self.INK,
            title_font=self.fonts["control"],
            description_font=self.fonts["small"],
        )
        self.enabled_toggle.pack(fill="x")
        self._divider(content, color="#F1ECE7").pack(fill="x", pady=10)
        self.animations_toggle = Toggle(
            content,
            variable=self.animations,
            title="Animate my cat",
            description="Blinks, stomps, and item effects like dragon fire.",
            background=self.CARD,
            accent=self.ACCENT,
            ink=self.INK,
            title_font=self.fonts["control"],
            description_font=self.fonts["small"],
        )
        self.animations_toggle.pack(fill="x")
        self._divider(content, color="#F1ECE7").pack(fill="x", pady=10)
        self.launch_at_startup_toggle = Toggle(
            content,
            variable=self.launch_at_startup,
            title="Start Cat Type when I sign in",
            description="Have the companion ready when your day starts.",
            background=self.CARD,
            accent=self.ACCENT,
            ink=self.INK,
            title_font=self.fonts["control"],
            description_font=self.fonts["small"],
        )
        self.launch_at_startup_toggle.pack(fill="x")
        if self._requires_input_monitoring:
            privacy = tk.Frame(content, background=self.CARD)
            privacy.pack(fill="x", pady=(10, 0))
            self.privacy_details_button = RoundedAction(
                privacy,
                text="Privacy details",
                command=self._toggle_privacy_details,
                style=self.secondary_button_style,
            )
            self.privacy_details_button.pack(anchor="w")
            self.privacy_explanation = tk.Label(
                privacy,
                text=(
                    "Privacy: Cat Type observes key-press events and primary "
                    "mouse clicks only to animate and position the cat and count "
                    "aggregate activity. It keeps only the latest click position "
                    "for up to eight seconds. It never stores key names, typed "
                    "text, app names, or window titles, and it never sends usage "
                    "data."
                ),
                background=self.CARD,
                foreground=self.MUTED,
                font=self.fonts["small"],
                justify="left",
                wraplength=330,
            )
            permission = tk.Frame(content, background=self.BLUSH)
            permission.pack(fill="x", pady=(12, 0))
            permission_status = tk.Label(
                permission,
                textvariable=self.input_monitoring_status_text,
                background=self.BLUSH,
                foreground=self.INK,
                font=self.fonts["small"],
                justify="left",
                wraplength=330,
            )
            permission_status.pack(fill="x", padx=12, pady=(10, 4))
            self.input_monitoring_button = RoundedAction(
                permission,
                command=self._handle_input_monitoring_action,
                style=self.primary_button_style,
            )
            self.input_monitoring_button.pack(anchor="e", padx=12, pady=(4, 10))

            def fit_privacy(event: tk.Event[tk.Misc]) -> None:
                self.privacy_details_button.fit_width(event.width)
                wrap = max(1, event.width - 4)
                if abs(int(float(str(self.privacy_explanation.cget("wraplength")))) - wrap) > 1:
                    self.privacy_explanation.configure(wraplength=wrap)

            def fit_permission(event: tk.Event[tk.Misc]) -> None:
                width = max(1, event.width - 24)
                self.input_monitoring_button.fit_width(width)
                wrap = max(1, width - 4)
                if abs(int(float(str(permission_status.cget("wraplength")))) - wrap) > 1:
                    permission_status.configure(wraplength=wrap)

            privacy.bind("<Configure>", fit_privacy)
            permission.bind("<Configure>", fit_permission)
            self.set_input_monitoring_status(
                self._input_monitoring_granted,
                request_attempted=self._input_monitoring_request_attempted,
            )
        card.pack(fill="x", pady=(0, 14))
        self.settings_shelves.append(card)
        self.settings_shelf_titles.append("Behavior")

    def _refresh_cat_style_buttons(self) -> None:
        selected = self.cat_style.get()
        for label, button in self.cat_style_buttons.items():
            is_selected = label == selected
            button.configure(
                background=self.ACCENT if is_selected else self.CARD,
                selectcolor=self.ACCENT if is_selected else self.CARD,
                foreground=self.INK,
                highlightbackground=self.FOCUS if is_selected else self.BORDER,
            )

    def _build_size_card(self, parent: tk.Frame) -> None:
        card, content = self._card(parent, "Cat size")
        self._slider(
            content,
            "Preview scale",
            self.size_percent,
            60,
            175,
            lambda value: f"{round(float(value))}%",
        )
        card.pack(fill="x", pady=(0, 14))

    def _build_timing_card(self, parent: tk.Frame) -> None:
        card, content = self._card(parent, "Timing")
        self._slider(
            content,
            "Hang around",
            self.hold_seconds,
            0.5,
            5.0,
            lambda value: f"{float(value):.1f}s",
        )
        self._slider(
            content,
            "Soft fade",
            self.fade_seconds,
            0.0,
            1.5,
            lambda value: f"{float(value):.1f}s",
            top_padding=18,
        )
        card.pack(fill="x", pady=(0, 14))

    def _build_updates_card(self, parent: tk.Frame) -> None:
        card, content = self._card(parent, "Updates")
        self.update_version_label = tk.Label(
            content,
            text=f"Version {APP_VERSION}" + (" · Beta" if IS_BETA_BUILD else ""),
            background=self.CARD,
            foreground=self.INK,
            font=self.fonts["control"],
        )
        self.update_version_label.pack(anchor="w")
        self.update_status_label = tk.Label(
            content,
            textvariable=self.update_status_text,
            background=self.CARD,
            foreground=self.MUTED,
            font=self.fonts["small"],
            justify="left",
            anchor="w",
            wraplength=1,
        )
        self.update_status_label.pack(anchor="w", fill="x", pady=(5, 10))
        content.bind("<Configure>", self._on_update_card_configure, add="+")
        update_actions = tk.Frame(content, background=self.CARD)
        update_actions.pack(fill="x")
        self.check_for_updates_button = RoundedAction(
            update_actions,
            text="Check for updates",
            command=self._on_check_for_updates,
            state="normal" if self._on_check_for_updates else "disabled",
            style=self.secondary_button_style,
            cursor="arrow",
            takefocus=True,
        )
        self.check_for_updates_button.grid(row=0, column=0, sticky="w")
        self.set_update_status(self.update_status_text.get(), self._update_checking)
        self.open_release_page_button = RoundedAction(
            update_actions,
            text="Open release page",
            command=self._on_open_release_page,
            state="normal" if self._on_open_release_page else "disabled",
            style=self.secondary_button_style,
            cursor="arrow",
            takefocus=True,
        )
        self.open_release_page_button.grid(row=0, column=1, sticky="w", padx=(8, 0))

        def reflow_update_actions(event: tk.Event[tk.Misc]) -> None:
            buttons = (self.check_for_updates_button, self.open_release_page_button)
            natural_widths = [
                max(68, tkfont.Font(button, font=button._font).measure(button.cget("text")) + 24)
                for button in buttons
            ]
            stacked = sum(natural_widths) + 8 > event.width
            for button in buttons:
                button.fit_width(event.width)
            position = (1, 0) if stacked else (0, 1)
            current = self.open_release_page_button.grid_info()
            if (int(current["row"]), int(current["column"])) != position:
                self.open_release_page_button.grid_configure(
                    row=position[0], column=position[1],
                    padx=0 if stacked else (8, 0),
                    pady=(8, 0) if stacked else 0,
                )

        content.bind("<Configure>", reflow_update_actions, add="+")
        card.pack(fill="x", pady=(0, 14))
        self.settings_shelves.append(card)
        self.settings_shelf_titles.append("Updates")

    def _build_footer(self, body: tk.Frame) -> tk.Frame:
        footer = tk.Frame(body, background=self.BACKGROUND)
        footer.pack(
            side="bottom",
            fill="x",
            padx=28,
            pady=self.FOOTER_VERTICAL_PADDING,
        )
        self.footer_buttons = tk.Frame(
            footer,
            background=self.BACKGROUND,
        )
        self.footer_buttons.pack(side="right")
        self.retry_button = RoundedAction(
            self.footer_buttons,
            text="Retry",
            command=self._retry_save,
            state="disabled",
            style=self.secondary_button_style,
            cursor="arrow",
            takefocus=True,
        )
        self.close_button = RoundedAction(
            self.footer_buttons,
            text="Close",
            command=self.close,
            style=self.primary_button_style,
            cursor="arrow",
            takefocus=True,
        )
        self.close_button.pack(side="left")
        return footer

    def _retry_save(self) -> None:
        self._save()

    def _set_retry_visible(self, visible: bool) -> None:
        if visible:
            if not self.retry_button.winfo_manager():
                self.retry_button.pack(side="left", padx=(0, 8))
            self.retry_button.configure(state="normal")
        else:
            self.retry_button.pack_forget()
            self.retry_button.configure(state="disabled")

    def _card(
        self,
        parent: tk.Misc,
        title: str,
        heading_actions: Callable[[tk.Frame], None] | None = None,
    ) -> tuple[tk.Frame, tk.Frame]:
        outer = RoundedPanel(
            parent,
            background=self.BACKGROUND,
            fill=self.CARD,
            border=self.BORDER,
            radius=18,
            padding=10,
        )
        heading = tk.Frame(outer.content, background=self.CARD)
        heading.pack(fill="x", padx=20, pady=(17, 12))
        if heading_actions is not None:
            heading_actions(heading)
        tk.Label(
            heading,
            text=title,
            background=self.CARD,
            foreground=self.INK,
            font=self.fonts["section"],
        ).pack(anchor="w")
        content = tk.Frame(outer.content, background=self.CARD)
        content.pack(fill="x", padx=20, pady=(0, 19))
        return outer, content

    def _divider(self, parent: tk.Misc, *, color: str | None = None) -> tk.Frame:
        return tk.Frame(parent, background=color or self.BORDER, height=1)

    def _field_label(self, parent: tk.Misc, text: str) -> tk.Label:
        return tk.Label(
            parent,
            text=text,
            background=self.CARD,
            foreground=self.INK,
            font=self.fonts["control"],
        )

    def _setting_copy(
        self,
        parent: tk.Misc,
        label: str,
        helper: str,
    ) -> tk.Frame:
        copy = tk.Frame(parent, background=self.CARD)
        self._field_label(copy, label).pack(anchor="w")
        tk.Label(
            copy,
            text=helper,
            background=self.CARD,
            foreground=self.MUTED,
            font=self.fonts["small"],
            justify="left",
            anchor="w",
            wraplength=220,
        ).pack(anchor="w", pady=(2, 0))
        return copy

    def _setting_row(
        self,
        parent: tk.Misc,
        label: str,
        helper: str,
        *,
        first: bool = False,
    ) -> tuple[tk.Frame, tk.Frame]:
        if not first:
            self._divider(parent, color="#F1ECE7").pack(fill="x", pady=10)
        row = tk.Frame(parent, background=self.CARD)
        row.pack(fill="x")
        copy = self._setting_copy(row, label, helper)
        controls = tk.Frame(row, background=self.CARD)
        row.grid_columnconfigure(0, weight=1)
        copy.grid(row=0, column=0, sticky="w")
        controls.grid(row=0, column=1, sticky="e", padx=(16, 0))

        def reflow(_event: tk.Event[tk.Misc]) -> None:
            wrap = max(1, min(220, row.winfo_width() - 4))
            for label_widget in copy.winfo_children():
                current_wrap = int(float(str(label_widget.cget("wraplength"))))
                if abs(current_wrap - wrap) > 1:
                    label_widget.configure(wraplength=wrap)
            stacked = row.winfo_width() < (
                copy.winfo_reqwidth() + controls.winfo_reqwidth() + 16
            )
            position = (1, 0) if stacked else (0, 1)
            current = controls.grid_info()
            if (int(current["row"]), int(current["column"])) != position:
                controls.grid_configure(
                    row=position[0], column=position[1],
                    sticky="w" if stacked else "e",
                    padx=0 if stacked else (16, 0),
                    pady=(8, 0) if stacked else 0,
                )

        row.bind("<Configure>", reflow)
        controls.bind("<Configure>", reflow)
        return row, controls

    def _slider(
        self,
        parent: tk.Misc,
        label: str,
        variable: tk.Variable,
        minimum: float,
        maximum: float,
        formatter: Callable[[str], str],
        top_padding: int = 0,
        helper: str | None = None,
        shelf_row: bool = False,
    ) -> None:
        if shelf_row:
            row, controls = self._setting_row(parent, label, helper or "")
        else:
            row = tk.Frame(parent, background=self.CARD)
            row.pack(fill="x", pady=(top_padding, 0))
            controls = row
        if helper and not shelf_row:
            self._setting_copy(row, label, helper).pack(
                side="left",
                fill="x",
                expand=True,
            )
        elif not shelf_row:
            self._field_label(row, label).pack(side="left")
        value_label = RoundedBadge(
            controls,
            text="",
            font=self.fonts["control"],
            fill=self.CHIP,
        )
        value_label.pack(side="right")
        if not hasattr(self, "_slider_value_badges"):
            self._slider_value_badges: list[RoundedBadge] = []
        self._slider_value_badges.append(value_label)

        def update(value: str) -> None:
            value_label.configure(text=formatter(value))

        scale = CatScale(
            controls if shelf_row else parent,
            variable=variable,
            minimum=minimum,
            maximum=maximum,
            command=update,
            background=self.CARD,
            trough=self.TRACK,
            accent=self.ACCENT,
            accent_dark=self.ACCENT_DARK,
        )
        if shelf_row:
            scale.configure(width=130)
            scale.pack(side="right", padx=(0, 10))
        else:
            scale.pack(fill="x", pady=(9, 0))
        update(str(variable.get()))

    def _on_content_configure(
        self,
        _event: tk.Event[tk.Misc],
    ) -> None:
        bounds = self.scroll_canvas.bbox("all")
        if bounds is not None:
            self.scroll_canvas.configure(scrollregion=bounds)
        self._sync_scrollbar_visibility()
        if self._startup_fit_remaining and hasattr(self, "_shelf_builders") and not self._shelf_builders:
            self._startup_fit_remaining -= 1
            self._fit_hydrated_content()

    def _on_canvas_configure(
        self,
        event: tk.Event[tk.Misc],
    ) -> None:
        if self.window.winfo_height() < getattr(self, "_last_fitted_window_height", 0):
            # An explicit shrink takes ownership away from startup auto-sizing.
            self._startup_fit_remaining = 0
            self._startup_fit_owned = False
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

    def _on_update_card_configure(
        self,
        event: tk.Event[tk.Misc],
    ) -> None:
        # A label's requested width adds its own padding to the wrapped text.
        label = self.update_status_label
        inset = 2 * sum(int(float(str(label.cget(option))))
                        for option in ("padx", "borderwidth", "highlightthickness"))
        wraplength = max(1, event.width - inset)
        current_wraplength = int(
            float(self.update_status_label.cget("wraplength"))
        )
        if abs(current_wraplength - wraplength) > 1:
            self.update_status_label.configure(wraplength=wraplength)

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
        self._rail_preview_sources.clear()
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
            frames = self._preview_frames[self._preview_variant]
        frame = frames.get(pose, frames.get("idle"))
        if frame is not None:
            if hasattr(self, "preview_canvas"):
                self.preview_canvas.itemconfigure(self._preview_image, image=frame)
            if hasattr(self, "wardrobe"):
                self.wardrobe.set_preview(frame)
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
            fade_seconds=round(self.fade_seconds.get(), 1),
            placement=PLACEMENT_LABELS[self.placement.get()],
            launch_at_startup=self.launch_at_startup.get(),
            animations=self.animations.get(),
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
            self._clear_save_feedback()
            if hasattr(self, "retry_button"):
                self._set_retry_visible(False)
            return
        self.save_status.set("Saving changes…")
        self._save_after_id = self.window.after(200, self._save)

    def _save(self, *_args: object) -> bool:
        if self._saving:
            return True
        if self._save_after_id is not None:
            self.window.after_cancel(self._save_after_id)
            self._save_after_id = None
        settings = self._settings_from_controls()
        if settings == self._last_saved_settings and not self._save_failed:
            if hasattr(self, "retry_button"):
                self._set_retry_visible(False)
            return True
        self._saving = True
        try:
            self._on_save(settings)
        except OSError:
            if self._save_feedback_after_id is not None:
                self.window.after_cancel(self._save_feedback_after_id)
                self._save_feedback_after_id = None
            self._save_failed = True
            self.save_status.set("Couldn't save this change. Try again.")
            if hasattr(self, "retry_button"):
                self._set_retry_visible(True)
            return False
        else:
            # Applying settings can update controls, e.g. when macOS denies
            # Input Monitoring. Remember that result without saving it again.
            self._last_saved_settings = self._settings_from_controls()
            self._save_failed = False
            if self._save_feedback_after_id is not None:
                self.window.after_cancel(self._save_feedback_after_id)
            self.save_status.set("Saved!")
            self._save_feedback_after_id = self.window.after(
                1600, self._clear_save_feedback
            )
            if hasattr(self, "retry_button"):
                self._set_retry_visible(False)
            return True
        finally:
            self._saving = False

    def _clear_save_feedback(self) -> None:
        if self._save_feedback_after_id is not None:
            self.window.after_cancel(self._save_feedback_after_id)
            self._save_feedback_after_id = None
        self.save_status.set("")

    def _refresh_save_status_surface(self, *_args: object) -> None:
        self._invalidate_scrollbar_reflow()
        text = self.save_status.get()
        if not text:
            self.save_status_surface.grid_remove()
            self._reflow_page_heading()
            return
        is_success = text == "Saved!"
        fill = self.ACCENT if is_success else self.BLUSH
        border = pill_border(fill) if is_success else self.BORDER
        self.save_status_surface._fill = fill
        self.save_status_surface._border = border
        self.save_status_surface.content.configure(background=fill)
        self.save_status_label.configure(
            background=fill,
            foreground=self.INK,
        )
        self.save_status_label.update_idletasks()
        self._reflow_page_heading()
        self.save_status_surface._draw()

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
            - sum(cls.FOOTER_VERTICAL_PADDING),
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
        if self.active_page.get() == "Achievements" and hasattr(self, "achievements"):
            self.achievements.update_progress(metrics, self.unlocked_accessories)
        elif self.active_page.get() == "Wardrobe" and hasattr(self, "wardrobe"):
            self.wardrobe.refresh_progress()

    def update_achievements(
        self, unlocked: set[str], newly_unlocked: tuple[Accessory, ...] = (),
    ) -> None:
        self._invalidate_scrollbar_reflow()
        self.unlocked_accessories = set(unlocked)
        if newly_unlocked:
            self._new_achievement_ids.update(item.id for item in newly_unlocked)
            if self.active_page.get() != "Achievements":
                self._achievements_unread = True
                self._refresh_achievement_indicator()
        if hasattr(self, "wardrobe"):
            self.wardrobe.update_unlocks(unlocked, newly_unlocked)
        else:
            self._pending_wardrobe_new_ids.update(item.id for item in newly_unlocked)
        if hasattr(self, "achievements"):
            self.achievements.update_progress(self.usage_metrics, unlocked)
            self.achievements.mark_new(newly_unlocked)
        else:
            self._pending_achievement_new_ids.update(item.id for item in newly_unlocked)

    def set_new_achievements(self, newly_unlocked: tuple[Accessory, ...]) -> None:
        self._invalidate_scrollbar_reflow()
        if not newly_unlocked:
            return
        self.update_achievements(self.unlocked_accessories, newly_unlocked)

    def set_update_status(self, text: str, checking: bool = False) -> None:
        self._invalidate_scrollbar_reflow()
        self.update_status_text.set(text)
        self._update_checking = checking
        if not hasattr(self, "check_for_updates_button"):
            return
        state = (
            "disabled"
            if checking or self._on_check_for_updates is None
            else "normal"
        )
        self.check_for_updates_button.configure(state=state)
        self.check_for_updates_button.configure(cursor="arrow")

    def close(self) -> None:
        if (self._save_after_id is not None or self._save_failed) and not self._save():
            return
        try:
            for name in ("_preview_hydration_after_id", "_shelves_after_id", "_save_feedback_after_id", "_scroll_sync_after_id",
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
