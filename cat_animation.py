"""Decide what the typing companion looks like at each moment.

The director is pure: key gestures and the clock go in, a hashable
``FrameState`` comes out. Rendering and windows live elsewhere.
"""

from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass
from typing import Mapping, TypeVar

T = TypeVar("T")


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
    "burst_fps": 12,
    "burst_wait": 1.0,
    "burst_gap": 2.5,
    # A typing streak: this many keys (not erases) within the window.
    "streak_keys": 5,
    "streak_window": 1.0,
    "flutter_hold": 0.5,
    "flutter_step": 0.1,
    # (ends at, size) after a key: big, then small, then rest.
    "swing": ((0.1, "big"), (0.3, "small")),
    "bob_every": 3.0,
    "bob": 0.4,
    "echo_delay": 0.15,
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
    "superhero-cape": MotionSpec("flutter", 3),
    "royal-cape": MotionSpec("flutter", 3),
    "adventure-cape": MotionSpec("flutter", 3),
    # Swing frames: 1 big left, 2 small left, 3 big right, 4 small right.
    "bell-collar": MotionSpec("swing", 5),
    "leaf-sprout": MotionSpec("swing", 5),
    "daisy-clip": MotionSpec("swing", 5),
    "sunflower-clip": MotionSpec("swing", 5),
    "fishing-rod": MotionSpec("bob", 2),
    "frog-hat": MotionSpec("echo-blink", 2),
}
SWING_FRAMES = {("left", "big"): 1, ("left", "small"): 2, ("right", "big"): 3, ("right", "small"): 4}


@dataclass(frozen=True)
class BurstSpec:
    trigger: str  # "streak" | "keys" | "stomp" | "every"
    value: float  # streak seconds, gestures, or period seconds
    frames: int
    cooldown: float = 0.0
    open_mouth: bool = False


# Short effects that fly off an item. Only one plays at a time.
ITEM_BURSTS: dict[str, BurstSpec] = {
    "dragon-wings": BurstSpec("streak", 1.5, 8, cooldown=8.0, open_mouth=True),
    "golden-wings": BurstSpec("every", 5.0, 5),
    "wizard-hat": BurstSpec("stomp", 0, 6),
    "crown": BurstSpec("every", 5.0, 5),
    "chef-hat": BurstSpec("every", 6.0, 8),
    "party-hat": BurstSpec("keys", 100, 8),
    "star-glasses": BurstSpec("every", 5.0, 5),
    "heart-glasses": BurstSpec("keys", 50, 8),
    "headphones": BurstSpec("every", 4.0, 8),
    "sunglasses": BurstSpec("every", 5.0, 5),
}
# Rarer first: when two bursts are ready together, the rarer one plays.
BURST_PRIORITY = (
    "dragon-wings", "golden-wings", "wizard-hat", "crown", "chef-hat",
    "party-hat", "star-glasses", "heart-glasses", "headphones", "sunglasses",
)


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


def _step(sequence: tuple[tuple[float, T], ...], elapsed: float) -> T | int:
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
        self._erases: deque[float] = deque(maxlen=TIMINGS["oops_keys"])
        self._typed: deque[float] = deque()
        # Kept across appearances: the keystroke count and cooldowns.
        self._keys = 0
        self._cooldown_until: dict[str, float] = {}
        self._dropped: set[str] = set()
        self.set_outfit(outfit)
        self._reset(float("-inf"))
        self._next_blink_at = float("inf")

    def set_outfit(self, outfit: Mapping[str, str]) -> None:
        self._outfit = {slot: item for slot, item in outfit.items() if item and item != "none"}
        self._motions = {
            slot: ITEM_MOTIONS[item]
            for slot, item in sorted(self._outfit.items())
            if item in ITEM_MOTIONS
        }
        self._bursts = {
            item: ITEM_BURSTS[item]
            for item in self._outfit.values()
            if item in ITEM_BURSTS
        }

    def appear(self, now: float, *, side: str = "right", below: bool = False) -> None:
        self._reset(now, side=side, below=below)

    def _reset(self, now: float, *, side: str = "right", below: bool = False) -> None:
        """Start a fresh appearance; before the first one ``now`` is -inf."""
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
        self._pending: dict[str, float] = {}
        self._playing: tuple[str, float] | None = None
        self._last_burst_end = float("-inf")
        self._fast_since: float | None = None
        self._last_fast = float("-inf")
        self._swing_at = float("-inf")
        self._swing_side = "right"
        self._next_every = {
            item: now + spec.value
            for item, spec in self._bursts.items()
            if spec.trigger == "every"
        }

    def record_key(self, now: float, gesture: str) -> None:
        self._keys += 1
        if gesture != "erase":
            self._typed.append(now)
        while self._typed and now - self._typed[0] > TIMINGS["streak_window"]:
            self._typed.popleft()
        self._swing_at = now
        if gesture == "left":
            self._swing_side = "left"
        elif gesture in ("right", "erase"):
            self._swing_side = "right"
        for item, spec in self._bursts.items():
            if spec.trigger == "keys" and self._keys % int(spec.value) == 0:
                self._trigger(item, now)
            elif spec.trigger == "stomp" and gesture == "stomp":
                self._trigger(item, now)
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
        clock = self._clock if self._clock > float("-inf") else now
        elapsed = max(0.0, now - clock)
        self._clock = max(now, clock)
        period = TIMINGS["flap_period_fast" if pose == "excited" else "flap_period"]
        # Integrate the phase so a change of speed never jumps the wings.
        self._flap_phase = (self._flap_phase + elapsed / period) % 1.0
        burst, burst_frame = self._burst(now, pose, fading)
        spec = ITEM_BURSTS.get(burst) if burst else None
        eyes = self._eyes(now)
        squash = self._squash(now)
        motion = self._motion(now)
        # Items rest through brief moments (a blink, a squash, a burst), so
        # those few pictures don't multiply by every item position.
        if burst or squash or eyes != "open":
            motion = ()
        if burst:
            eyes = "open"
        return FrameState(
            pose=pose,
            eyes=eyes,
            mouth_open=bool(spec and spec.open_mouth),
            squash=squash,
            motion=motion,
            burst=burst,
            burst_frame=burst_frame,
            side=self._side if burst else "right",
            below=self._below if burst else False,
        )

    def likely_states(self) -> tuple[FrameState, ...]:
        states = [
            FrameState(pose=pose, eyes=eyes)
            for pose in POSES
            for eyes in ("open", "blink", "oops")
        ]
        states.extend(
            FrameState(pose=pose, squash=squash)
            for pose in POSES
            for squash in sorted(SQUASH) if squash
        )
        for slot, spec in self._motions.items():
            states.extend(
                FrameState(pose=pose, motion=((slot, frame),))
                for pose in POSES
                for frame in range(1, spec.frames)
            )
        for item, burst in self._bursts.items():
            states.extend(
                FrameState(
                    pose=pose,
                    mouth_open=burst.open_mouth,
                    burst=item,
                    burst_frame=frame,
                    side=self._side,
                    below=self._below,
                )
                for pose in POSES
                for frame in range(burst.frames)
            )
        return tuple(states)

    def _trigger(self, item: str, now: float) -> None:
        playing = self._playing
        if playing is not None and playing[0] == item:
            return
        if now < self._cooldown_until.get(item, float("-inf")):
            return
        # A fresh trigger restarts the wait.
        self._pending[item] = now

    def _burst(self, now: float, pose: str, fading: bool) -> tuple[str | None, int]:
        self._track_triggers(now, pose)
        fps = TIMINGS["burst_fps"]
        if self._playing is not None:
            item, started = self._playing
            frame = int((now - started) * fps)
            if frame < ITEM_BURSTS[item].frames:
                return item, max(0, frame)
            self._playing = None
            self._last_burst_end = started + ITEM_BURSTS[item].frames / fps
        for item, at in list(self._pending.items()):
            if now - at > TIMINGS["burst_wait"]:
                # A burst that missed its turn goes first next time.
                del self._pending[item]
                self._dropped.add(item)
        popping_in = now - self._appeared_at < TIMINGS["pop_in"][-1][0]
        if (
            not self._pending
            or fading
            or popping_in
            or now - self._last_burst_end < TIMINGS["burst_gap"]
        ):
            return None, 0
        item = min(self._pending, key=lambda i: (i not in self._dropped, BURST_PRIORITY.index(i)))
        del self._pending[item]
        self._dropped.discard(item)
        spec = ITEM_BURSTS[item]
        self._playing = (item, now)
        self._cooldown_until[item] = now + spec.frames / fps + spec.cooldown
        return item, 0

    def _track_triggers(self, now: float, pose: str) -> None:
        if pose == "excited":
            self._last_fast = now
        while self._typed and now - self._typed[0] > TIMINGS["streak_window"]:
            self._typed.popleft()
        if len(self._typed) >= TIMINGS["streak_keys"]:
            if self._fast_since is None:
                self._fast_since = now
        else:
            self._fast_since = None
        for item, spec in self._bursts.items():
            if (
                spec.trigger == "streak"
                and self._fast_since is not None
                and now - self._fast_since >= spec.value
            ):
                self._trigger(item, now)
            elif spec.trigger == "every" and now >= self._next_every.get(item, float("inf")):
                self._trigger(item, now)
                self._next_every[item] = now + spec.value

    def _motion(self, now: float) -> tuple[tuple[str, int], ...]:
        frames = []
        for slot, spec in self._motions.items():
            frame = 0
            if spec.kind == "flap":
                frame = int(self._flap_phase * spec.frames) % spec.frames
            elif spec.kind == "flutter":
                if now - self._last_fast < TIMINGS["flutter_hold"]:
                    frame = 1 + int(now / TIMINGS["flutter_step"]) % 2
            elif spec.kind == "swing":
                size = _step(TIMINGS["swing"], now - self._swing_at)
                if size:
                    frame = SWING_FRAMES[(self._swing_side, size)]
            elif spec.kind == "bob":
                elapsed = now - self._appeared_at
                if elapsed >= TIMINGS["bob_every"] and elapsed % TIMINGS["bob_every"] < TIMINGS["bob"]:
                    frame = 1
            elif spec.kind == "echo-blink":
                since = now - self._blink_at - TIMINGS["echo_delay"]
                if 0 <= since < TIMINGS["blink"]:
                    frame = 1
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
