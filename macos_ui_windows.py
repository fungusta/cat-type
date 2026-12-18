"""SwiftUI windows on macOS, driven from Python.

Each class here takes the same calls the app makes on the matching Tk
window, turns them into JSON for the SwiftUI library (see
``macos_ui_bridge``), and turns the library's events back into the same
callbacks. Wording and logic stay in Python.
"""

from __future__ import annotations

from collections.abc import Callable

from macos_ui_bridge import BRIDGE_VERSION, Bridge
from permission_guide import PRIMARY_LABELS, STATUS_COPY, STEPS, guide_stage, step_states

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
