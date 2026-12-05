import unittest

from cat_animation import FrameState
from overlay_frames import FrameCache


class FrameCacheTests(unittest.TestCase):
    def test_get_renders_once_and_evicts_least_recent(self):
        cache = FrameCache(lambda variant, state: (variant, state), capacity=2)
        a, b, c = FrameState(eyes="blink"), FrameState(squash=1), FrameState(squash=2)
        cache.get("gray", a)
        cache.get("gray", a)
        self.assertEqual(cache.renders, 1)
        cache.get("gray", b)
        cache.get("gray", a)
        cache.get("gray", c)
        self.assertEqual(cache.renders, 3)
        cache.get("gray", a)
        self.assertEqual(cache.renders, 3, "a was used recently and survives")
        cache.get("gray", b)
        self.assertEqual(cache.renders, 4, "b was least recent and was evicted")

    def test_warm_renders_one_per_step_and_then_serves_without_render(self):
        cache = FrameCache(lambda variant, state: object(), capacity=8)
        states = [FrameState(eyes="blink"), FrameState(squash=1), FrameState(squash=2)]
        cache.get("gray", states[0])
        cache.warm("gray", states)
        self.assertEqual(cache.renders, 1)
        self.assertTrue(cache.warm_step())
        self.assertEqual(cache.renders, 2)
        self.assertFalse(cache.warm_step())
        self.assertEqual(cache.renders, 3)
        self.assertFalse(cache.warm_step())
        for state in states:
            cache.get("gray", state)
        self.assertEqual(cache.renders, 3)

    def test_clear_drops_pictures_and_queue(self):
        cache = FrameCache(lambda variant, state: object(), capacity=8)
        cache.get("gray", FrameState(eyes="blink"))
        cache.warm("gray", [FrameState(squash=1)])
        cache.clear()
        self.assertFalse(cache.warm_step())
        self.assertEqual(cache.renders, 1)
        cache.get("gray", FrameState(eyes="blink"))
        self.assertEqual(cache.renders, 2)

    def test_alternate_variants_stay_within_capacity(self):
        cache = FrameCache(lambda variant, state: object(), capacity=40)
        for variant in ("gray", "ginger", "charcoal", "brown-tabby", "white", "black-white"):
            cache.warm(variant, [FrameState(squash=step % 5, burst_frame=step) for step in range(50)])
            while cache.warm_step():
                pass
        self.assertLessEqual(len(cache), 40)
