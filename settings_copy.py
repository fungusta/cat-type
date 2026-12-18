"""Settings wording shared by the Tk and SwiftUI windows.

Nothing here touches a UI toolkit, so both windows read one source and the
wording stays the same on every platform.
"""

from __future__ import annotations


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

# Setting key → (title, subtitle).
ROWS: dict[str, tuple[str, str]] = {
    "enabled": ("Show my cat while I type", "Keep the companion visible as you work."),
    "animations": ("Animate my cat", "Blinks, stomps, and item effects like dragon fire."),
    "launch_at_startup": ("Start Cat Type when I sign in", "Have the companion ready when your day starts."),
    "input_monitoring": ("Input Monitoring", ""),
    "cat_style": ("Cat style", "Choose the look that follows your outfit."),
    "placement": ("Favorite spot", "Where your typing companion settles in."),
    "size_percent": ("Cat size", "Set how large your cat looks."),
    "hold_seconds": ("Hang around", "How long the cat stays after typing."),
    "sounds": ("Play cat sounds", "Soft paw taps as you type, and the odd meow."),
}

SECTIONS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("COMPANION", ("enabled", "animations", "launch_at_startup", "input_monitoring")),
    ("APPEARANCE", ("cat_style", "placement", "size_percent")),
    ("TIMING & SOUND", ("hold_seconds", "sounds")),
)

INPUT_MONITORING_HINTS = {
    "start": "Your cat needs this to notice your typing.",
    "requested": "Switch on Cat Type in System Settings.",
}
INPUT_MONITORING_ACTIONS = {
    "start": "Set Up…",
    "requested": "Show Setup Steps",
}

PRIVACY_TEXT = (
    "Privacy: Cat Type observes key-press events and reads the "
    "pointer position only to animate and position the cat and "
    "count aggregate activity. It never stores key names, typed "
    "text, app names, or window titles, and it never sends usage "
    "data."
)
