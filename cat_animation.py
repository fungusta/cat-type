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
    "flap_period": 0.6,
    "flap_period_fast": 0.35,
}

# (sx, sy) scale about the cat's baseline centre (60, 102).
SQUASH = {
    0: (1.0, 1.0),
    1: (1.04, 0.92),
    2: (0.97, 1.04),
    3: (1.02, 0.98),
    4: (1.03, 0.94),
}


@dataclass(frozen=True)
class MotionSpec:
    kind: str
    frames: int


# Items that move by themselves while the cat is on screen.
ITEM_MOTIONS: dict[str, MotionSpec] = {
    "dragon-wings": MotionSpec("flap", 4),
    "angel-wings": MotionSpec("flap", 4),
    "golden-wings": MotionSpec("flap", 4),
    "butterfly-wings": MotionSpec("flap", 4),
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
        self._motions = {
            slot: ITEM_MOTIONS[item]
            for slot, item in sorted(self._outfit.items())
            if item in ITEM_MOTIONS
        }

    def appear(self, now: float, *, side: str = "right", below: bool = False) -> None:
        self._appeared_at = now
        self._stomp_at = float("-inf")
        self._blink_at = float("-inf")
        self._oops_at = float("-inf")
        self._erases.clear()
        self._next_blink_at = now + self._rng.uniform(*TIMINGS["blink_every"])
        self._side = side
        self._below = below
        self._flap_phase = 0.0
        self._clock = now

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
        elapsed = max(0.0, now - getattr(self, "_clock", now))
        self._clock = max(now, getattr(self, "_clock", now))
        period = TIMINGS["flap_period_fast" if pose == "excited" else "flap_period"]
        # Integrate the phase so a change of speed never jumps the wings.
        self._flap_phase = (getattr(self, "_flap_phase", 0.0) + elapsed / period) % 1.0
        return FrameState(
            pose=pose,
            eyes=self._eyes(now),
            squash=self._squash(now),
            motion=self._motion(),
        )

    def likely_states(self) -> tuple[FrameState, ...]:
        states = [
            FrameState(pose=pose, eyes=eyes)
            for pose in POSES
            for eyes in ("open", "blink")
        ]
        for slot, spec in self._motions.items():
            states.extend(
                FrameState(pose=pose, motion=((slot, frame),))
                for pose in POSES
                for frame in range(1, spec.frames)
            )
        return tuple(states)

    def _motion(self) -> tuple[tuple[str, int], ...]:
        frames = []
        for slot, spec in self._motions.items():
            frame = 0
            if spec.kind == "flap":
                frame = int(self._flap_phase * spec.frames) % spec.frames
            if frame:
                frames.append((slot, frame))
        return tuple(frames)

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
