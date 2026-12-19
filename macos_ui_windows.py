"""SwiftUI windows on macOS, driven from Python.

Each class here takes the same calls the app makes on the matching Tk
window, turns them into JSON for the SwiftUI library (see
``macos_ui_bridge``), and turns the library's events back into the same
callbacks. Wording and logic stay in Python.
"""

from __future__ import annotations

import random
import sys
from collections import deque
from collections.abc import Callable
from dataclasses import asdict, fields, replace
from datetime import datetime

from app_version import APP_VERSION, IS_BETA_BUILD
from achievements import progress
from auto_update import UpdateUiState
from cat_accessories import (
    ACCESSORY_BY_ID,
    ACCESSORY_SLOTS,
    SLOT_LABELS,
    Accessory,
    mixed_outfit,
    visible_accessories,
)
from cat_settings import CAT_VARIANTS, AppSettings
from macos_ui_bridge import BRIDGE_VERSION, Bridge
from metrics_chart import chart_period, to_payload, totals
from permission_guide import PRIMARY_LABELS, STATUS_COPY, STEPS, guide_stage, step_states
from settings_copy import (
    ABOUT_HEADING,
    ABOUT_LINKS,
    ABOUT_SECTION,
    ABOUT_TEXT,
    CODE_ACTION,
    CODE_PLACEHOLDER,
    CODE_PROMPT,
    CODE_SECTION,
    CAT_STYLE_LABELS,
    INPUT_MONITORING_ACTIONS,
    INPUT_MONITORING_HINTS,
    PLACEMENT_LABELS,
    PRIVACY_TEXT,
    ROWS,
    SECTIONS,
    code_message,
)
from ui_image_cache import STAGE_POSES, STAGE_SEQUENCE
from usage_metrics import UsageMetrics
from wardrobe_view import tile_tooltip

GUIDE_TITLE = "Set Up Cat Type"
GUIDE_HEADING = "Let your cat see you type"
GUIDE_INTRO = (
    "macOS asks you to allow Input Monitoring before any app can "
    "notice key presses. It takes three quick steps."
)
GUIDE_HELP_LABEL = "Having trouble?"
GUIDE_NOT_NOW_LABEL = "Not Now"


def guide_payload(*, granted: bool, opened: bool) -> dict:
    stage = guide_stage(granted=granted, opened=opened)
    return {
        "version": BRIDGE_VERSION,
        "title": GUIDE_TITLE,
        "heading": GUIDE_HEADING,
        "intro": GUIDE_INTRO,
        "steps": [
            {"title": title, "body": body, "state": state}
            for (title, body), state in zip(STEPS, step_states(stage))
        ],
        "stage": stage,
        "status": STATUS_COPY[stage],
        "primary_label": PRIMARY_LABELS[stage],
        "secondary_label": None if stage == "granted" else GUIDE_NOT_NOW_LABEL,
        "help_label": GUIDE_HELP_LABEL,
    }


class MacPermissionGuideWindow:
    """The Input Monitoring setup guide as a SwiftUI window."""

    def __init__(
        self,
        bridge: Bridge,
        *,
        granted: bool,
        opened: bool,
        on_open_settings: Callable[[], object],
        on_help: Callable[[], object],
        on_close: Callable[[], object],
        icon_path: str | None = None,
    ) -> None:
        del icon_path  # SwiftUI uses the app's own icon.
        self._bridge = bridge
        self._on_open_settings = on_open_settings
        self._on_help = on_help
        self._on_close = on_close
        self._open = True
        self.stage = guide_stage(granted=granted, opened=opened)
        self._handle = bridge.open(
            "guide", guide_payload(granted=granted, opened=opened), self._handle_event
        )

    def _handle_event(self, event: dict) -> None:
        name = event.get("event")
        if name == "closed":
            self._open = False
            self._on_close()
        elif not self._open:
            return
        elif name == "open-system-settings":
            self._on_open_settings()
        elif name == "help":
            self._on_help()
        elif name in {"done", "not-now"}:
            self.close()

    def set_status(self, *, granted: bool, opened: bool) -> None:
        if not self._open:
            return
        stage = guide_stage(granted=granted, opened=opened)
        if stage == self.stage:
            return
        self.stage = stage
        self._bridge.update(self._handle, guide_payload(granted=granted, opened=opened))
        if stage == "granted":
            # The person is probably still in System Settings: bring the good
            # news to the front.
            self.show(activate=True)

    def exists(self) -> bool:
        return self._open

    def show(self, *, activate: bool = False) -> None:
        if self._open:
            self._bridge.show(self._handle, activate=activate)

    def close(self) -> None:
        if not self._open:
            return
        self._open = False
        # ``closed`` comes back from the library and calls on_close.
        self._bridge.close(self._handle)


# Mac-only labels: buttons follow the Mac's title case.
UPDATE_LABELS = {
    "idle": "Check for updates",
    "checking": "Checking for updates…",
    "available": "Update to {version}",
    "failed": "Update failed. Try again",
    "downloading": "Downloading update…",
    "ready": "Restart to update",
}
RELEASE_NOTES_LABEL = "Open release page"
ABOUT_SECTION_TITLE = "About & Updates"
SETTINGS_TITLE = "Cat Type Settings"
PAGES = ("Settings", "Metrics", "Wardrobe", "About")
METRIC_RANGES = (1, 7, 30)
_SETTING_FIELDS = {field.name for field in fields(AppSettings)}


def update_action(state: UpdateUiState | None, status: str) -> dict:
    """The footer's update link: its words, whether it can be pressed, and
    how it looks (a plain link, a Butter Sun pill, a failure, or busy)."""
    phase = state.phase if state is not None else "idle"

    def action(label: str, tone: str, *, busy: bool = False, release_link: bool = False) -> dict:
        return {"label": label, "enabled": not busy, "busy": busy,
                "tone": tone, "release_link": release_link}

    if phase == "available" and status.startswith("Update failed"):
        return action(UPDATE_LABELS["failed"], "failed", release_link=True)
    if phase == "available":
        label = UPDATE_LABELS["available"].format(version=state.version)
        return action(label, "prominent", release_link=True)
    if phase in {"checking", "downloading"}:
        return action(UPDATE_LABELS[phase], "busy", busy=True)
    if phase == "ready":
        return action(UPDATE_LABELS["ready"], "prominent")
    return action(UPDATE_LABELS["idle"], "link")


def about_payload(*, codes_enabled: bool) -> dict:
    """The About page: a few words, its links, and the unlock-code box."""
    return {
        "section": ABOUT_SECTION,
        "heading": ABOUT_HEADING,
        "version": f"Version {APP_VERSION}" + (" \u00b7 Beta" if IS_BETA_BUILD else ""),
        "text": ABOUT_TEXT,
        "links": [{"label": label, "url": url} for label, url in ABOUT_LINKS],
        "code_section": CODE_SECTION,
        "code_prompt": CODE_PROMPT,
        "code_placeholder": CODE_PLACEHOLDER,
        "code_action": CODE_ACTION,
        "codes_enabled": codes_enabled,
    }


def input_monitoring_payload(
    *, granted: bool, request_attempted: bool, can_request: bool
) -> dict:
    stage = "requested" if request_attempted else "start"
    return {
        "granted": granted,
        "hint": INPUT_MONITORING_HINTS[stage],
        "action_label": INPUT_MONITORING_ACTIONS[stage],
        "action_enabled": can_request,
    }


def settings_payload(
    *,
    settings: AppSettings,
    page: str,
    input_monitoring: dict | None,
    update: dict,
    update_status: str,
    stage: dict,
    metrics: dict,
    wardrobe: dict,
    codes_enabled: bool = False,
) -> dict:
    return {
        "version": BRIDGE_VERSION,
        "title": SETTINGS_TITLE,
        "app_version": APP_VERSION,
        "beta": IS_BETA_BUILD,
        "page": page,
        "pages": list(PAGES),
        "sections": [
            {
                "title": title,
                "rows": [
                    {"key": key, "title": ROWS[key][0], "subtitle": ROWS[key][1]}
                    for key in keys
                ],
            }
            for title, keys in SECTIONS
        ],
        "about_title": ABOUT_SECTION_TITLE,
        "release_notes_label": RELEASE_NOTES_LABEL,
        "settings": asdict(settings),
        "options": {
            "cat_style": [[label, value] for label, value in CAT_STYLE_LABELS.items()],
            "placement": [[label, value] for label, value in PLACEMENT_LABELS.items()],
        },
        "privacy": PRIVACY_TEXT,
        "input_monitoring": input_monitoring,
        "update": update,
        "update_status": update_status,
        "stage": stage,
        "metrics": metrics,
        "wardrobe": wardrobe,
        "about_page": about_payload(codes_enabled=codes_enabled),
    }


def _settings_from_event(values: object) -> AppSettings | None:
    if not isinstance(values, dict):
        return None
    known = {key: value for key, value in values.items() if key in _SETTING_FIELDS}
    try:
        return AppSettings(**known).normalized()
    except (TypeError, ValueError) as error:
        print(f"Cat Type: ignored settings from the window: {error}", file=sys.stderr)
        return None


class MacSettingsWindow:
    """The Settings window (Settings, Metrics, Wardrobe, About) as a SwiftUI window.

    Takes the same arguments and calls as ``settings_window.SettingsWindow``,
    with the SwiftUI bridge in place of the Tk parent.
    """

    def __init__(
        self,
        bridge: Bridge,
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
        *,
        image_cache: object | None = None,
        now: Callable[[], datetime] = lambda: datetime.now().astimezone(),
        defer: Callable[[Callable[[], None]], object] | None = None,
        choice: Callable[[list[str]], str] = random.choice,
    ) -> None:
        self._bridge = bridge
        self._on_save = on_save
        self._icon_path = icon_path
        self._on_check_for_updates = on_check_for_updates
        self._on_open_release_page = on_open_release_page
        self._on_close = on_close
        self._on_request_input_monitoring = on_request_input_monitoring
        # Takes a typed code and returns an ``achievements.Redemption``.
        self._on_redeem_code = on_redeem_code
        self._image_cache = image_cache
        self.settings = settings.normalized()
        self.usage_metrics = usage_metrics or UsageMetrics(total_keystrokes=keystroke_count)
        self.unlocked_accessories = set(unlocked_accessories or ())
        self._new_ids = {item.id for item in newly_unlocked}
        self._update_state = update_state
        self._update_status = update_state.status if update_state is not None else update_status
        self._requires_input_monitoring = requires_input_monitoring
        self._input_monitoring_granted = bool(input_monitoring_granted)
        self._input_monitoring_request_attempted = input_monitoring_request_attempted
        self._now = now
        self._save_failed = False
        # Rendering art takes ~10-30 ms a picture, so all but the first cat
        # is drawn one picture per idle moment (``defer``); None runs it now.
        self._defer = defer
        self._choice = choice
        self._jobs: deque[Callable[[], None]] = deque()
        self._pumping = False
        self._stage_frames: dict[str, dict[str, str]] = {}
        self._stage_generation = 0
        self._try_on: str | None = None
        self._try_on_token = 0
        self._prerendered: tuple | None = None
        self._focus_item: str | None = None
        self._metrics_range_days = 7
        self._metrics_offset = 0
        self.page = "Settings"
        self._open = True
        # No window yet: art drawn before it opens goes in the first payload.
        self._handle: int | None = None
        self._reset_stage(send=False)
        self._handle = bridge.open("settings", self._payload(), self._handle_event)
        self._queue_thumbnails()

    # Payload pieces -------------------------------------------------------

    def _payload(self) -> dict:
        return settings_payload(
            settings=self.settings,
            page=self.page,
            input_monitoring=self._input_monitoring(),
            update=update_action(self._update_state, self._update_status),
            update_status=self._update_status,
            stage=self._stage(),
            metrics=self._metrics(),
            wardrobe=self._wardrobe(),
            codes_enabled=self._on_redeem_code is not None,
        )

    def _input_monitoring(self) -> dict | None:
        if not self._requires_input_monitoring:
            return None
        return input_monitoring_payload(
            granted=self._input_monitoring_granted,
            request_attempted=self._input_monitoring_request_attempted,
            can_request=self._on_request_input_monitoring is not None,
        )

    def _stage(self) -> dict:
        return {
            "variants": self._stage_variants(),
            "frames": dict(self._stage_frames),
            "sequence": list(STAGE_SEQUENCE),
            "animate": self.settings.animations,
            "try_on": self._try_on,
        }

    def _stage_variants(self) -> list[str]:
        if self.settings.cat_style == "alternate":
            return list(CAT_VARIANTS)
        return [self.settings.cat_style]

    def _allowed_outfit(self) -> dict[str, str]:
        """The saved outfit, minus anything not unlocked (as the Tk window)."""
        return {
            slot: value if value in self.unlocked_accessories else "none"
            for slot, value in self.settings.outfit().items()
        }

    def _render_variant(self, variant: str, outfit: dict[str, str]) -> dict[str, str]:
        assert self._image_cache is not None
        return {
            pose: str(self._image_cache.frame(variant, outfit, pose))
            for pose in STAGE_POSES
        }

    def _reset_stage(self, *, send: bool = True) -> None:
        """Redraw the stage for the current style and outfit."""
        self._stage_generation += 1
        self._stage_frames = {}
        self._prerendered = None
        if self._image_cache is not None:
            variants = self._stage_variants()
            outfit = self._allowed_outfit()
            try:
                self._stage_frames[variants[0]] = self._render_variant(variants[0], outfit)
            except (OSError, ValueError) as error:
                print(f"Cat Type: couldn't draw the cat: {error}", file=sys.stderr)
            generation = self._stage_generation
            for variant in variants[1:]:
                self._queue(lambda variant=variant: self._fill_variant(variant, outfit, generation))
        if send:
            self._send({"stage": self._stage()})

    def _fill_variant(self, variant: str, outfit: dict[str, str], generation: int) -> None:
        if generation != self._stage_generation:
            return
        self._stage_frames[variant] = self._render_variant(variant, outfit)
        self._send({"stage": self._stage()})

    def _metrics(self) -> dict:
        now = self._now()
        period = chart_period(
            self.usage_metrics, self._metrics_range_days, self._metrics_offset, now
        )
        return {
            "totals": totals(self.usage_metrics, now.date()),
            "range_days": self._metrics_range_days,
            "offset": self._metrics_offset,
            "view": self.settings.metrics_view,
            "chart": to_payload(period),
        }

    def _progress_for(self, item: Accessory) -> tuple[int, int] | None:
        if item.metric == "beta":
            return None
        return progress(item, self.usage_metrics), item.target

    def _visible_items(self) -> tuple[Accessory, ...]:
        return visible_accessories(self.unlocked_accessories)

    def _wardrobe(self) -> dict:
        outfit = self._allowed_outfit()
        visible = self._visible_items()
        slots = []
        for slot in ACCESSORY_SLOTS:
            items = []
            for item in (item for item in visible if item.slot == slot):
                if item.id not in self.unlocked_accessories:
                    state, tooltip = "locked", tile_tooltip(item, "locked", self._progress_for(item))
                elif outfit[slot] == item.id:
                    state, tooltip = "worn", tile_tooltip(item, "equipped", None)
                else:
                    state, tooltip = "unlocked", tile_tooltip(item, "unlocked", None)
                thumbnail = (
                    self._image_cache.cached_thumbnail(item.id)
                    if self._image_cache is not None
                    else None
                )
                items.append({
                    "id": item.id,
                    "name": item.name,
                    "thumbnail": str(thumbnail) if thumbnail is not None else None,
                    "state": state,
                    "tooltip": tooltip,
                    "is_new": item.id in self._new_ids,
                })
            slots.append({"slot": slot, "label": SLOT_LABELS[slot], "items": items})
        return {"slots": slots, "focus_item": self._focus_item}

    # Idle work -------------------------------------------------------------

    def _queue(self, job: Callable[[], None]) -> None:
        if self._defer is None:
            self._run_job(job)
            return
        self._jobs.append(job)
        if not self._pumping:
            self._pumping = True
            self._defer(self._pump)

    def _pump(self) -> None:
        self._pumping = False
        if not self._open:
            self._jobs.clear()
            return
        if self._jobs:
            self._run_job(self._jobs.popleft())
        if self._jobs and self._open:
            self._pumping = True
            self._defer(self._pump)

    def _run_job(self, job: Callable[[], None]) -> None:
        if not self._open:
            return
        try:
            job()
        except (OSError, ValueError) as error:
            print(f"Cat Type: couldn't draw wardrobe art: {error}", file=sys.stderr)

    def _later(self, job: Callable[[], None]) -> None:
        """Run ``job`` at the next idle moment, ahead of the queued art."""
        if self._defer is None:
            self._run_job(job)
        else:
            self._defer(lambda: self._run_job(job))

    def _queue_thumbnails(self) -> None:
        if self._image_cache is None:
            return
        cache = self._image_cache
        for slot in ACCESSORY_SLOTS:
            items = [item for item in self._visible_items() if item.slot == slot]
            for index, item in enumerate(items):
                last = index == len(items) - 1

                def job(item_id: str = item.id, last: bool = last) -> None:
                    cache.thumbnail(item_id)
                    if last:
                        self._send({"wardrobe": self._wardrobe()})

                self._queue(job)

    def _prerender_try_ons(self) -> None:
        """Draw every visible item on the cat ahead of time, so hovering a
        tile shows it at once."""
        if self._image_cache is None:
            return
        outfit = self._allowed_outfit()
        variants = self._stage_variants()
        visible = self._visible_items()
        key = (tuple(variants), tuple(sorted(outfit.items())), tuple(item.id for item in visible))
        if key == self._prerendered:
            return
        self._prerendered = key
        cache = self._image_cache
        for variant in variants:
            for item in visible:
                tried = {**outfit, item.slot: item.id}
                self._queue(lambda variant=variant, tried=tried: cache.frame(variant, tried, "idle"))

    # Try-on ----------------------------------------------------------------

    def _try_on_item(self, event: dict) -> None:
        item = ACCESSORY_BY_ID.get(event.get("item"))  # type: ignore[arg-type]
        variants = self._stage_variants()
        variant = event.get("variant", variants[0])
        if (
            item is None
            or item.slot != event.get("slot")
            or item not in self._visible_items()
            or variant not in variants
            or self._image_cache is None
        ):
            return
        self._try_on_token += 1
        token = self._try_on_token
        outfit = {**self._allowed_outfit(), item.slot: item.id}
        cached = self._image_cache.cached_frame(variant, outfit, "idle")
        if cached is not None:
            self._show_try_on(str(cached))
            return
        cache = self._image_cache

        def render() -> None:
            if token != self._try_on_token:
                return
            path = cache.frame(variant, outfit, "idle")
            if token == self._try_on_token:
                self._show_try_on(str(path))

        self._later(render)

    def _end_try_on(self) -> None:
        self._try_on_token += 1
        self._show_try_on(None)

    def _show_try_on(self, path: str | None) -> None:
        self._try_on = path
        self._send({"stage": {"try_on": path}})

    def _send(self, patch: dict) -> None:
        if self._open and self._handle is not None:
            self._bridge.update(self._handle, patch)

    # Events from the window ----------------------------------------------

    def _handle_event(self, event: dict) -> None:
        name = event.get("event")
        if name == "closed":
            self._open = False
            try:
                if self._save_failed:
                    # One last attempt, as the Tk window makes.
                    self._try_save()
            except Exception as error:  # noqa: BLE001 - closing never fails
                print(f"Cat Type: couldn't save settings: {error!r}", file=sys.stderr)
            finally:
                if self._on_close is not None:
                    self._on_close()
            return
        if not self._open:
            return
        if name == "settings-changed":
            self._save(event.get("settings"))
        elif name == "page-changed":
            page = event.get("page")
            if page in PAGES:
                self.page = page
                self._page_changed()
        elif name == "check-updates" and self._on_check_for_updates is not None:
            self._on_check_for_updates()
        elif name == "open-release-page" and self._on_open_release_page is not None:
            self._on_open_release_page()
        elif name == "request-input-monitoring" and self._on_request_input_monitoring is not None:
            self._on_request_input_monitoring()
        else:
            self._handle_page_event(name, event)

    def _page_changed(self) -> None:
        if self.page == "Wardrobe":
            self._prerender_try_ons()

    def _handle_page_event(self, name: object, event: dict) -> None:
        if name == "try-on":
            self._try_on_item(event)
        elif name == "try-on-ended":
            self._end_try_on()
        elif name == "mix-it-up":
            mixed = mixed_outfit(
                self.unlocked_accessories, self.settings.outfit(), choice=self._choice
            )
            self._commit(replace(self.settings, **mixed).normalized(), echo=True)
        elif name == "redeem-code":
            self._redeem_code(event.get("code"))
        elif name == "metrics-period":
            range_days, offset = event.get("range_days"), event.get("offset")
            if type(range_days) is not int or range_days not in METRIC_RANGES or type(offset) is not int:
                return
            self._metrics_range_days = range_days
            self._metrics_offset = min(0, offset)
            self._send({"metrics": self._metrics()})

    def _redeem_code(self, code: object) -> None:
        if self._on_redeem_code is None or not isinstance(code, str):
            return
        # The app passes any new items back through update_unlocks.
        result = self._on_redeem_code(code)
        status = getattr(result, "status", "unknown")
        names = tuple(item.name for item in getattr(result, "items", ()))
        self._send({"code_result": {"status": status, "message": code_message(status, names)}})

    def _save(self, values: object) -> None:
        settings = _settings_from_event(values)
        if settings is not None:
            self._commit(settings, echo=False)

    def _commit(self, settings: AppSettings, *, echo: bool) -> None:
        """Save ``settings``; ``echo`` also shows them in the window, for
        changes the window didn't make itself."""
        previous = self.settings
        self.settings = settings
        self._try_save()
        if echo:
            self._send({"settings": asdict(self.settings)})
        self._settings_saved(previous)

    def _try_save(self) -> None:
        try:
            self._on_save(self.settings)
        except OSError as error:
            # Saving is silent; a failure is only logged, and the next change
            # (or closing the window) tries again.
            print(f"Cat Type: couldn't save settings: {error}", file=sys.stderr)
            self._save_failed = True
        else:
            self._save_failed = False

    def _settings_saved(self, previous: AppSettings) -> None:
        if self.settings.metrics_view != previous.metrics_view:
            self._send({"metrics": self._metrics()})
        look_changed = (
            self.settings.outfit() != previous.outfit()
            or self.settings.cat_style != previous.cat_style
        )
        if look_changed:
            self._reset_stage()
            self._send({"wardrobe": self._wardrobe()})
            if self.page == "Wardrobe":
                self._prerender_try_ons()
        elif self.settings.animations != previous.animations:
            self._send({"stage": self._stage()})

    # Calls from the app ----------------------------------------------------

    def exists(self) -> bool:
        return self._open

    def show(self) -> None:
        if self._open:
            self._bridge.show(self._handle, activate=True)

    def show_page(self, label: str) -> None:
        if label not in PAGES:
            return
        self.page = label
        patch: dict = {"page": label}
        if label == "Wardrobe" and self._new_ids:
            # Opened for a new unlock: scroll to the first new item.
            self._focus_item = next(
                (item.id for item in self._visible_items() if item.id in self._new_ids), None
            )
            patch["wardrobe"] = self._wardrobe()
        self._send(patch)
        self._page_changed()

    def set_enabled(self, enabled: bool) -> None:
        """Reflect application state without treating it as a new user edit."""
        self.settings.enabled = bool(enabled)
        # Only the changed key: the window merges it, and a whole-settings
        # patch would reset a slider the person is still dragging.
        self._send({"settings": {"enabled": self.settings.enabled}})

    def update_keystroke_count(self, count: int) -> None:
        self.usage_metrics.total_keystrokes = max(0, count)
        self._send({"metrics": self._metrics()})

    def update_usage_metrics(self, metrics: UsageMetrics) -> None:
        self.usage_metrics = metrics
        self._send({"metrics": self._metrics(), "wardrobe": self._wardrobe()})

    def update_unlocks(
        self, unlocked: set[str], newly_unlocked: tuple[Accessory, ...] = (),
    ) -> None:
        outfit_before = self._allowed_outfit()
        self.unlocked_accessories = set(unlocked)
        self._new_ids.update(item.id for item in newly_unlocked)
        if self._allowed_outfit() != outfit_before:
            self._reset_stage()
        self._send({"wardrobe": self._wardrobe()})
        self._queue_thumbnails()

    def set_new_unlocks(self, newly_unlocked: tuple[Accessory, ...]) -> None:
        if newly_unlocked:
            self.update_unlocks(self.unlocked_accessories, newly_unlocked)

    def set_update_state(self, state: UpdateUiState) -> None:
        self._update_state = state
        self._update_status = state.status
        self._send_update()

    def set_update_status(self, text: str, checking: bool = False) -> None:
        self._update_state = UpdateUiState("checking" if checking else "idle", text)
        self._update_status = text
        self._send_update()

    def _send_update(self) -> None:
        self._send({
            "update": update_action(self._update_state, self._update_status),
            "update_status": self._update_status,
        })

    def set_input_monitoring_status(
        self, granted: bool, *, request_attempted: bool = False,
    ) -> None:
        self._input_monitoring_granted = bool(granted)
        self._input_monitoring_request_attempted = bool(request_attempted)
        self._send({"input_monitoring": self._input_monitoring()})

    def close(self) -> None:
        if not self._open:
            return
        self._open = False
        self._bridge.close(self._handle)
