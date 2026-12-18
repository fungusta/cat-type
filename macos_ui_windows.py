"""SwiftUI windows on macOS, driven from Python.

Each class here takes the same calls the app makes on the matching Tk
window, turns them into JSON for the SwiftUI library (see
``macos_ui_bridge``), and turns the library's events back into the same
callbacks. Wording and logic stay in Python.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from dataclasses import asdict, fields
from datetime import datetime

from app_version import APP_VERSION, IS_BETA_BUILD
from auto_update import UpdateUiState
from cat_accessories import Accessory
from cat_settings import AppSettings
from macos_ui_bridge import BRIDGE_VERSION, Bridge
from metrics_chart import chart_period, to_payload, totals
from permission_guide import PRIMARY_LABELS, STATUS_COPY, STEPS, guide_stage, step_states
from settings_copy import (
    CAT_STYLE_LABELS,
    INPUT_MONITORING_ACTIONS,
    INPUT_MONITORING_HINTS,
    PLACEMENT_LABELS,
    PRIVACY_TEXT,
    ROWS,
    SECTIONS,
)
from usage_metrics import UsageMetrics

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
    "idle": "Check for Updates",
    "checking": "Checking…",
    "available": "Update to {version}",
    "failed": "Update failed. Try Again",
    "downloading": "Downloading…",
    "ready": "Restart to Update",
}
RELEASE_NOTES_LABEL = "Release Notes"
ABOUT_SECTION_TITLE = "About & Updates"
SETTINGS_TITLE = "Cat Type Settings"
PAGES = ("Settings", "Metrics", "Wardrobe")
METRIC_RANGES = (1, 7, 30)
_SETTING_FIELDS = {field.name for field in fields(AppSettings)}


def update_action(state: UpdateUiState | None, status: str) -> dict:
    """The one update button: its label, and whether it can be pressed."""
    phase = state.phase if state is not None else "idle"
    if phase == "available" and status.startswith("Update failed"):
        return {"label": UPDATE_LABELS["failed"], "enabled": True, "busy": False}
    if phase == "available":
        label = UPDATE_LABELS["available"].format(version=state.version)
        return {"label": label, "enabled": True, "busy": False}
    if phase in {"checking", "downloading"}:
        return {"label": UPDATE_LABELS[phase], "enabled": False, "busy": True}
    if phase == "ready":
        return {"label": UPDATE_LABELS["ready"], "enabled": True, "busy": False}
    return {"label": UPDATE_LABELS["idle"], "enabled": True, "busy": False}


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
    """The Settings window (Settings, Metrics, Wardrobe) as a SwiftUI window.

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
        *,
        image_cache: object | None = None,
        now: Callable[[], datetime] = lambda: datetime.now().astimezone(),
    ) -> None:
        self._bridge = bridge
        self._on_save = on_save
        self._icon_path = icon_path
        self._on_check_for_updates = on_check_for_updates
        self._on_open_release_page = on_open_release_page
        self._on_close = on_close
        self._on_request_input_monitoring = on_request_input_monitoring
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
        self._metrics_range_days = 7
        self._metrics_offset = 0
        self.page = "Settings"
        self._open = True
        self._handle = bridge.open("settings", self._payload(), self._handle_event)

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
        return {}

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

    def _wardrobe(self) -> dict:
        return {}

    def _send(self, patch: dict) -> None:
        if self._open:
            self._bridge.update(self._handle, patch)

    # Events from the window ----------------------------------------------

    def _handle_event(self, event: dict) -> None:
        name = event.get("event")
        if name == "closed":
            self._open = False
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
        pass

    def _handle_page_event(self, name: object, event: dict) -> None:
        if name == "metrics-period":
            range_days, offset = event.get("range_days"), event.get("offset")
            if type(range_days) is not int or range_days not in METRIC_RANGES or type(offset) is not int:
                return
            self._metrics_range_days = range_days
            self._metrics_offset = min(0, offset)
            self._send({"metrics": self._metrics()})

    def _save(self, values: object) -> None:
        settings = _settings_from_event(values)
        if settings is None:
            return
        previous = self.settings
        self.settings = settings
        try:
            self._on_save(settings)
        except OSError as error:
            # Saving is silent; a failure is only logged, and the next change
            # tries again.
            print(f"Cat Type: couldn't save settings: {error}", file=sys.stderr)
        self._settings_saved(previous)

    def _settings_saved(self, previous: AppSettings) -> None:
        if self.settings.metrics_view != previous.metrics_view:
            self._send({"metrics": self._metrics()})

    # Calls from the app ----------------------------------------------------

    def exists(self) -> bool:
        return self._open

    def show(self) -> None:
        if self._open:
            self._bridge.show(self._handle, activate=True)

    def show_page(self, label: str) -> None:
        if label in PAGES:
            self.page = label
            self._send({"page": label})
            self._page_changed()

    def set_enabled(self, enabled: bool) -> None:
        """Reflect application state without treating it as a new user edit."""
        self.settings.enabled = bool(enabled)
        self._send({"settings": asdict(self.settings)})

    def update_keystroke_count(self, count: int) -> None:
        self.usage_metrics.total_keystrokes = max(0, count)
        self._send({"metrics": self._metrics()})

    def update_usage_metrics(self, metrics: UsageMetrics) -> None:
        self.usage_metrics = metrics
        self._send({"metrics": self._metrics(), "wardrobe": self._wardrobe()})

    def update_unlocks(
        self, unlocked: set[str], newly_unlocked: tuple[Accessory, ...] = (),
    ) -> None:
        self.unlocked_accessories = set(unlocked)
        self._new_ids.update(item.id for item in newly_unlocked)
        self._send({"wardrobe": self._wardrobe()})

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
