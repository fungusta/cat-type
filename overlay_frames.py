"""A bounded, on-demand store of rendered overlay pictures."""

from __future__ import annotations

from collections import OrderedDict, deque
from typing import Callable, Generic, Iterable, TypeVar

from cat_animation import FrameState


T = TypeVar("T")


class FrameCache(Generic[T]):
    """Render a picture the first time a state is needed and keep it.

    Least recently used pictures are dropped past ``capacity``. ``warm``
    queues states to render ahead of time, one per ``warm_step``, so the
    caller can spread the work over idle moments.
    """

    def __init__(self, render: Callable[[str, FrameState], T], capacity: int = 192) -> None:
        self._render = render
        self._capacity = max(1, capacity)
        self._pictures: OrderedDict[tuple[str, FrameState], T] = OrderedDict()
        self._queue: deque[tuple[str, FrameState]] = deque()
        self.renders = 0

    def __len__(self) -> int:
        return len(self._pictures)

    def get(self, variant: str, state: FrameState) -> T:
        key = (variant, state)
        picture = self._pictures.get(key)
        if picture is None:
            picture = self._render(variant, state)
            self.renders += 1
            self._pictures[key] = picture
            while len(self._pictures) > self._capacity:
                self._pictures.popitem(last=False)
        else:
            self._pictures.move_to_end(key)
        return picture

    def warm(self, variant: str, states: Iterable[FrameState]) -> None:
        self._queue.extend((variant, state) for state in states)

    def warm_step(self) -> bool:
        while self._queue:
            key = self._queue.popleft()
            if key not in self._pictures:
                self.get(*key)
                break
        return bool(self._queue)

    def clear(self) -> None:
        self._pictures.clear()
        self._queue.clear()
