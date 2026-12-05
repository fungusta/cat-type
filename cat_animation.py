"""Decide what the typing companion looks like at each moment.

The director is pure: key gestures and the clock go in, a hashable
``FrameState`` comes out. Rendering and windows live elsewhere.
"""

from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass
from typing import Mapping


POSES = ("idle", "tap-left", "tap-right", "excited")

# Every timing in one place, in seconds unless noted.
TIMINGS = {
    "blink_every": (2.5, 5.0),
    "blink": 0.12,
    "oops_keys": 4,
    "oops_window": 1.5,
    "oops": 0.6,
    # (ends at, squash step) from the moment the cat appears or stomps.
    "pop_in": ((0.06, 1), (0.12, 2), (0.18, 3)),
    "stomp": ((0.08, 4), (0.16, 3)),
}

# (sx, sy) scale about the cat's baseline centre (60, 102).
SQUASH = {
    0: (1.0, 1.0),
    1: (1.06, 0.90),
    2: (0.96, 1.06),
    3: (1.02, 0.98),
    4: (1.03, 0.94),
}


@dataclass(frozen=True)
class FrameState:
    pose: str = "idle"
    eyes: str = "open"  # "open" | "blink" | "oops"
    mouth_open: bool = False  # forced open mouth (fire)
    squash: int = 0  # key into SQUASH
    motion: tuple[tuple[str, int], ...] = ()  # (slot, frame), non-rest only, sorted
    burst: str | None = None  # item id whose effect plays
    burst_frame: int = 0
    side: str = "right"  # burst direction; "right" unless a burst plays
    below: bool = False  # cat sits below the caret; only set with a burst

    @property
    def still(self) -> bool:
        return self == FrameState(pose=self.pose)


def _step(sequence: tuple[tuple[float, int], ...], elapsed: float) -> int:
    if elapsed < 0:
        return 0
    for ends_at, step in sequence:
        if elapsed < ends_at:
            return step
    return 0


class AnimationDirector:
    def __init__(
        self,
        outfit: Mapping[str, str],
        *,
        rng: random.Random | None = None,
    ) -> None:
        self._rng = rng or random.Random()
        self.set_outfit(outfit)
        self._appeared_at = float("-inf")
        self._stomp_at = float("-inf")
        self._next_blink_at = float("inf")
        self._blink_at = float("-inf")
        self._oops_at = float("-inf")
        self._erases: deque[float] = deque(maxlen=TIMINGS["oops_keys"])

    def set_outfit(self, outfit: Mapping[str, str]) -> None:
        self._outfit = {slot: item for slot, item in outfit.items() if item and item != "none"}

    def appear(self, now: float, *, side: str = "right", below: bool = False) -> None:
        self._appeared_at = now
        self._stomp_at = float("-inf")
        self._blink_at = float("-inf")
        self._oops_at = float("-inf")
        self._erases.clear()
        self._next_blink_at = now + self._rng.uniform(*TIMINGS["blink_every"])
        self._side = side
        self._below = below

    def record_key(self, now: float, gesture: str) -> None:
        if gesture == "stomp":
            self._stomp_at = now
        if gesture == "erase":
            self._erases.append(now)
            if (
                len(self._erases) == TIMINGS["oops_keys"]
                and now - self._erases[0] <= TIMINGS["oops_window"]
            ):
                self._oops_at = now
                self._erases.clear()
        else:
            # Only an unbroken run of erasing counts as an oops.
            self._erases.clear()

    def frame_state(self, now: float, pose: str, *, fading: bool) -> FrameState:
        return FrameState(
            pose=pose,
            eyes=self._eyes(now),
            squash=self._squash(now),
        )

    def likely_states(self) -> tuple[FrameState, ...]:
        return tuple(
            FrameState(pose=pose, eyes=eyes)
            for pose in POSES
            for eyes in ("open", "blink")
        )

    def _eyes(self, now: float) -> str:
        if 0 <= now - self._oops_at < TIMINGS["oops"]:
            return "oops"
        while now >= self._next_blink_at:
            self._blink_at = self._next_blink_at
            self._next_blink_at = self._blink_at + self._rng.uniform(*TIMINGS["blink_every"])
        if 0 <= now - self._blink_at < TIMINGS["blink"]:
            return "blink"
        return "open"

    def _squash(self, now: float) -> int:
        if now >= self._stomp_at and now - self._stomp_at < TIMINGS["stomp"][-1][0]:
            return _step(TIMINGS["stomp"], now - self._stomp_at)
        return _step(TIMINGS["pop_in"], now - self._appeared_at)
