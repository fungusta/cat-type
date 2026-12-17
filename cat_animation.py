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
    # The pop-in played backwards at twice the speed, from the moment the
    # cat starts to leave; it is gone when this ends.
    "pop_out": ((0.03, 3), (0.06, 2), (0.09, 1)),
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
    # Once started an animation always plays to its end; then it rests this
    # long before it can start again.
    "swing_cooldown": 0.2,
    "stomp_cooldown": 0.25,
    "oops_cooldown": 1.0,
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
        self._blink_waiting = False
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
        self._swing_ready_at = now
        self._squash_ready_at = now + TIMINGS["pop_in"][-1][0]
        self._oops_ready_at = now
        self._bob_at = float("-inf")
        self._next_bob_at = now + TIMINGS["bob_every"]
        self._flutter_from: float | None = None
        self._flutter_end = float("-inf")
        self._leaving = False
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
        if now >= self._swing_ready_at and not self._items_held(now):
            # A swing plays out in full; keys during it or its cooldown
            # neither restart it nor change its side.
            if gesture == "left":
                self._swing_side = "left"
            elif gesture in ("right", "erase"):
                self._swing_side = "right"
            self._swing_at = now
            self._swing_ready_at = now + TIMINGS["swing"][-1][0] + TIMINGS["swing_cooldown"]
        for item, spec in self._bursts.items():
            if spec.trigger == "keys" and self._keys % int(spec.value) == 0:
                self._trigger(item, now)
            elif spec.trigger == "stomp" and gesture == "stomp":
                self._trigger(item, now)
        if gesture == "stomp" and now >= self._squash_ready_at:
            self._stomp_at = now
            self._squash_ready_at = now + TIMINGS["stomp"][-1][0] + TIMINGS["stomp_cooldown"]
        if gesture == "erase":
            self._erases.append(now)
            if (
                len(self._erases) == TIMINGS["oops_keys"]
                and now - self._erases[0] <= TIMINGS["oops_window"]
            ):
                if now >= self._oops_ready_at:
                    # A blink already under way finishes first.
                    start = max(now, self._blink_at + TIMINGS["blink"])
                    self._oops_at = start
                    self._oops_ready_at = start + TIMINGS["oops"] + TIMINGS["oops_cooldown"]
                self._erases.clear()
        else:
            # Only an unbroken run of erasing counts as an oops.
            self._erases.clear()

    def frame_state(
        self, now: float, pose: str, *, leaving: float | None = None,
    ) -> FrameState:
        """``leaving`` is the time since the cat began to pop out, if it has."""
        clock = self._clock if self._clock > float("-inf") else now
        elapsed = max(0.0, now - clock)
        self._clock = max(now, clock)
        self._leaving = leaving is not None
        self._end_finished_burst(now)
        self._track_triggers(now, pose)
        playing = self._playing is not None
        if not playing:
            # Wings hold still at rest while a burst plays, then carry on.
            period = TIMINGS["flap_period_fast" if pose == "excited" else "flap_period"]
            self._flap_phase = (self._flap_phase + elapsed / period) % 1.0
        eyes = self._eyes(now, hold=playing or self._leaving)
        squash = self._squash(now, leaving)
        motion = self._motion(now, hold=self._items_held(now) or self._leaving)
        if (
            not playing
            and self._burst_ready(now)
            and not motion
            and eyes == "open"
            and not self._echo_due(now)
        ):
            self._start_burst(now)
        burst, burst_frame = self._burst(now)
        spec = ITEM_BURSTS.get(burst) if burst else None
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

    def busy_until(self) -> float:
        """When everything already under way ends (endless flapping aside)."""
        ends = [
            self._appeared_at + TIMINGS["pop_in"][-1][0],
            self._stomp_at + TIMINGS["stomp"][-1][0],
            self._oops_at + TIMINGS["oops"],
            self._blink_at + TIMINGS["blink"],
        ]
        kinds = {spec.kind for spec in self._motions.values()}
        if "echo-blink" in kinds:
            ends.append(self._blink_at + TIMINGS["echo_delay"] + TIMINGS["blink"])
        if "swing" in kinds:
            ends.append(self._swing_at + TIMINGS["swing"][-1][0])
        if "bob" in kinds:
            ends.append(self._bob_at + TIMINGS["bob"])
        if self._flutter_from is not None:
            ends.append(self._flutter_end)
        if self._playing is not None:
            item, started = self._playing
            ends.append(started + ITEM_BURSTS[item].frames / TIMINGS["burst_fps"])
        return max(ends)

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

    def _end_finished_burst(self, now: float) -> None:
        if self._playing is None:
            return
        item, started = self._playing
        ends_at = started + ITEM_BURSTS[item].frames / TIMINGS["burst_fps"]
        if now >= ends_at:
            self._playing = None
            self._last_burst_end = ends_at

    def _burst_ready(self, now: float) -> bool:
        """A waiting burst could start now, once items and eyes are at rest."""
        for item, at in list(self._pending.items()):
            if now - at > TIMINGS["burst_wait"]:
                # A burst that missed its turn goes first next time.
                del self._pending[item]
                self._dropped.add(item)
        popping_in = now - self._appeared_at < TIMINGS["pop_in"][-1][0]
        return bool(
            self._pending
            and not self._leaving
            and not popping_in
            and now - self._last_burst_end >= TIMINGS["burst_gap"]
        )

    def _items_held(self, now: float) -> bool:
        """Items start no new motion while a burst plays or is about to."""
        return self._playing is not None or self._burst_ready(now)

    def _start_burst(self, now: float) -> None:
        item = min(self._pending, key=lambda i: (i not in self._dropped, BURST_PRIORITY.index(i)))
        del self._pending[item]
        self._dropped.discard(item)
        spec = ITEM_BURSTS[item]
        self._playing = (item, now)
        self._cooldown_until[item] = now + spec.frames / TIMINGS["burst_fps"] + spec.cooldown

    def _burst(self, now: float) -> tuple[str | None, int]:
        if self._playing is None:
            return None, 0
        item, started = self._playing
        return item, max(0, int((now - started) * TIMINGS["burst_fps"]))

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

    def _motion(self, now: float, *, hold: bool) -> tuple[tuple[str, int], ...]:
        """Item frames. ``hold`` stops new motions starting; ones under way finish."""
        frames = []
        for slot, spec in self._motions.items():
            frame = 0
            if spec.kind == "flap":
                frame = int(self._flap_phase * spec.frames) % spec.frames
            elif spec.kind == "flutter":
                frame = self._flutter(now, hold=hold)
            elif spec.kind == "swing":
                size = _step(TIMINGS["swing"], now - self._swing_at)
                if size:
                    frame = SWING_FRAMES[(self._swing_side, size)]
            elif spec.kind == "bob":
                if now >= self._next_bob_at and not hold and now - self._bob_at >= TIMINGS["bob"]:
                    late = now - self._next_bob_at
                    self._bob_at = self._next_bob_at if late < TIMINGS["bob"] else now
                    self._next_bob_at = self._bob_at + TIMINGS["bob_every"]
                if 0 <= now - self._bob_at < TIMINGS["bob"]:
                    frame = 1
            elif spec.kind == "echo-blink":
                since = now - self._blink_at - TIMINGS["echo_delay"]
                if 0 <= since < TIMINGS["blink"]:
                    frame = 1
            if frame:
                frames.append((slot, frame))
        return tuple(frames)

    def _flutter(self, now: float, *, hold: bool) -> int:
        """Whole flutter cycles while typing fast; the last one always finishes."""
        step = TIMINGS["flutter_step"]
        cycle = 2 * step
        if self._flutter_from is not None and now >= self._flutter_end:
            self._flutter_from = None
        if now - self._last_fast < TIMINGS["flutter_hold"] and not hold:
            if self._flutter_from is None:
                self._flutter_from = now
            whole = int((now - self._flutter_from) / cycle) + 1
            self._flutter_end = self._flutter_from + whole * cycle
        if self._flutter_from is None:
            return 0
        return 1 + int((now - self._flutter_from) / step) % 2

    def _echo_due(self, now: float) -> bool:
        if "echo-blink" not in {spec.kind for spec in self._motions.values()}:
            return False
        return now - self._blink_at < TIMINGS["echo_delay"] + TIMINGS["blink"]

    def _eyes(self, now: float, *, hold: bool) -> str:
        if 0 <= now - self._oops_at < TIMINGS["oops"]:
            return "oops"
        if 0 <= now - self._blink_at < TIMINGS["blink"]:
            return "blink"
        if now < self._next_blink_at:
            return "open"
        if hold or now < self._oops_at + TIMINGS["oops"]:
            # A blink waits while a burst plays, the cat pops out, or an oops is due.
            self._blink_waiting = True
            return "open"
        if self._blink_waiting:
            self._blink_waiting = False
            self._blink_at = now
            self._next_blink_at = now + self._rng.uniform(*TIMINGS["blink_every"])
        else:
            while now >= self._next_blink_at:
                self._blink_at = self._next_blink_at
                self._next_blink_at = self._blink_at + self._rng.uniform(*TIMINGS["blink_every"])
        if 0 <= now - self._blink_at < TIMINGS["blink"]:
            return "blink"
        return "open"

    def _squash(self, now: float, leaving: float | None) -> int:
        if leaving is not None:
            return _step(TIMINGS["pop_out"], leaving)
        if now >= self._stomp_at and now - self._stomp_at < TIMINGS["stomp"][-1][0]:
            return _step(TIMINGS["stomp"], now - self._stomp_at)
        return _step(TIMINGS["pop_in"], now - self._appeared_at)
