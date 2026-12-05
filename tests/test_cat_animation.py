import random
import unittest

from cat_animation import AnimationDirector, FrameState, POSES


def director(outfit=None, seed=1):
    return AnimationDirector(outfit or {}, rng=random.Random(seed))


def scan(d, start, stop, pose="idle", step=0.01):
    t = start
    while t < stop:
        yield t, d.frame_state(t, pose, fading=False)
        t = round(t + step, 6)


class CatAnimationTests(unittest.TestCase):
    def test_still_when_nothing_happens(self):
        d = director()
        d.appear(10.0)
        self.assertEqual(d.frame_state(10.5, "tap-left", fading=False), FrameState(pose="tap-left"))
        self.assertTrue(FrameState(pose="tap-left").still)
        self.assertFalse(FrameState(pose="tap-left", eyes="blink").still)

    def test_pop_in_squash_steps_then_settles(self):
        d = director()
        d.appear(10.0)
        self.assertEqual(
            [d.frame_state(10.0 + t, "idle", fading=False).squash for t in (0.01, 0.07, 0.13, 0.2)],
            [1, 2, 3, 0],
        )

    def test_stomp_squashes_and_overrides_pop_in(self):
        d = director()
        d.appear(10.0)
        d.record_key(10.05, "stomp")
        self.assertEqual(d.frame_state(10.06, "excited", fading=False).squash, 4)
        self.assertEqual(d.frame_state(10.15, "excited", fading=False).squash, 3)
        self.assertEqual(d.frame_state(10.25, "idle", fading=False).squash, 0)

    def test_blink_happens_within_the_window_and_lasts_120ms(self):
        d = director()
        d.appear(10.0)
        blinks = [t for t, state in scan(d, 10.0, 16.0) if state.eyes == "blink"]
        self.assertTrue(blinks)
        self.assertGreaterEqual(blinks[0] - 10.0, 2.5)
        self.assertLessEqual(blinks[0] - 10.0, 5.0)
        first_run = [t for t in blinks if t - blinks[0] < 1.0]
        self.assertAlmostEqual(first_run[-1] - first_run[0], 0.11, delta=0.02)

    def test_blinks_repeat_and_vary(self):
        d = director()
        d.appear(10.0)
        starts, previous = [], False
        for t, state in scan(d, 10.0, 40.0):
            blinking = state.eyes == "blink"
            if blinking and not previous:
                starts.append(t)
            previous = blinking
        gaps = [b - a for a, b in zip(starts, starts[1:])]
        self.assertGreater(len(starts), 5)
        self.assertTrue(all(2.5 <= gap <= 5.2 for gap in gaps), gaps)
        self.assertGreater(len({round(gap, 1) for gap in gaps}), 1)

    def test_four_quick_erases_show_oops_and_suppress_blink(self):
        d = director()
        d.appear(10.0)
        for t in (11.0, 11.2, 11.4, 11.6):
            d.record_key(t, "erase")
        self.assertEqual(d.frame_state(11.7, "tap-right", fading=False).eyes, "oops")
        self.assertEqual(d.frame_state(12.15, "idle", fading=False).eyes, "oops")
        self.assertEqual(d.frame_state(12.3, "idle", fading=False).eyes, "open")

    def test_three_erases_or_slow_erases_do_not_oops(self):
        d = director()
        d.appear(10.0)
        for t in (11.0, 11.2, 11.4):
            d.record_key(t, "erase")
        self.assertNotEqual(d.frame_state(11.45, "idle", fading=False).eyes, "oops")
        d = director()
        d.appear(10.0)
        for t in (11.0, 11.6, 12.2, 12.8):
            d.record_key(t, "erase")
        self.assertNotEqual(d.frame_state(12.85, "idle", fading=False).eyes, "oops")

    def test_other_keys_break_an_erase_run(self):
        d = director()
        d.appear(10.0)
        for t, gesture in ((11.0, "erase"), (11.1, "erase"), (11.2, "left"), (11.3, "erase"), (11.4, "erase")):
            d.record_key(t, gesture)
        self.assertNotEqual(d.frame_state(11.45, "idle", fading=False).eyes, "oops")

    def test_likely_states_cover_every_pose_open_and_blinking(self):
        states = set(director().likely_states())
        for pose in POSES:
            self.assertIn(FrameState(pose=pose), states)
            self.assertIn(FrameState(pose=pose, eyes="blink"), states)


class ItemMotionTests(unittest.TestCase):
    def motion(self, d, t, pose="idle", slot="back"):
        return dict(d.frame_state(t, pose, fading=False).motion).get(slot, 0)

    def test_wings_flap_through_four_frames(self):
        d = director({"back": "dragon-wings"})
        d.appear(10.0)
        frames = [self.motion(d, 10.0 + i * 0.05) for i in range(13)]
        self.assertEqual(set(frames), {0, 1, 2, 3})
        self.assertEqual(frames[0], 0)

    def test_wings_flap_faster_when_excited(self):
        def cycles(pose):
            d = director({"back": "angel-wings"})
            d.appear(10.0)
            changes, last = 0, 0
            for i in range(200):
                frame = self.motion(d, 10.0 + i * 0.01, pose)
                changes += frame != last
                last = frame
            return changes
        self.assertGreater(cycles("excited"), cycles("idle"))

    def test_no_motion_without_a_motion_item(self):
        d = director({"hat": "crown"})
        d.appear(10.0)
        self.assertEqual(d.frame_state(10.3, "idle", fading=False).motion, ())

    def test_likely_states_include_each_motion_frame(self):
        states = set(director({"back": "golden-wings"}).likely_states())
        for pose in POSES:
            for frame in (1, 2, 3):
                self.assertIn(FrameState(pose=pose, motion=(("back", frame),)), states)
