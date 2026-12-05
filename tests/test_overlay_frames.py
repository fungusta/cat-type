import unittest

from cat_animation import FrameState
from overlay_frames import FrameCache, frame_capacity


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


class FrameCapacityTests(unittest.TestCase):
    def test_capacity_follows_a_memory_budget_within_bounds(self):
        self.assertEqual(frame_capacity(192, 150), 256)  # 100 %, plain screen
        retina = frame_capacity(384, 300)  # 100 % on Retina
        self.assertLessEqual(retina * 384 * 300 * 4, 48 * 2**20)
        self.assertGreaterEqual(retina, 100)
        self.assertEqual(frame_capacity(672, 525), 48)  # 175 % on Retina: the floor

    def test_set_capacity_drops_least_recent_pictures(self):
        cache = FrameCache(lambda variant, state: object(), capacity=4)
        for squash in (1, 2, 3, 4):
            cache.get("gray", FrameState(squash=squash))
        cache.set_capacity(2)
        self.assertEqual(len(cache), 2)
        cache.get("gray", FrameState(squash=4))
        self.assertEqual(cache.renders, 4, "the most recent picture survived")
