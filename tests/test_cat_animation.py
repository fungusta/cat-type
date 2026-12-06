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

    def test_stomp_squashes_then_settles(self):
        d = director()
        d.appear(10.0)
        d.record_key(11.0, "stomp")
        self.assertEqual(d.frame_state(11.01, "excited", fading=False).squash, 4)
        self.assertEqual(d.frame_state(11.1, "excited", fading=False).squash, 3)
        self.assertEqual(d.frame_state(11.2, "idle", fading=False).squash, 0)

    def test_enter_during_the_pop_in_lets_the_pop_in_finish(self):
        d = director()
        d.appear(10.0)
        d.record_key(10.05, "stomp")
        self.assertEqual(
            [d.frame_state(10.0 + t, "excited", fading=False).squash for t in (0.07, 0.13, 0.2)],
            [2, 3, 0],
        )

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

    def test_cape_flutters_only_while_typing_fast(self):
        d = director({"back": "superhero-cape"})
        d.appear(10.0)
        self.assertEqual(self.motion(d, 11.0, "tap-left"), 0)
        frames = [self.motion(d, 11.0 + i * 0.05, "excited") for i in range(8)]
        self.assertEqual(set(frames), {1, 2})
        self.assertNotEqual(self.motion(d, 11.6, "idle"), 0)
        self.assertEqual(self.motion(d, 12.0, "idle"), 0)

    def test_bell_swings_toward_the_tapping_paw_then_settles(self):
        d = director({"neck": "bell-collar"})
        d.appear(10.0)
        d.record_key(11.0, "left")
        frame = lambda t: self.motion(d, t, "tap-left", slot="neck")
        self.assertEqual([frame(11.05), frame(11.2), frame(11.4)], [1, 2, 0])
        d.record_key(12.0, "erase")
        self.assertEqual(frame(12.05), 3)
        d.record_key(13.0, "stomp")
        self.assertEqual([frame(13.05), frame(13.2)], [3, 4], "keeps swinging through the squash")

    def test_clips_swing_like_the_bell(self):
        for item in ("leaf-sprout", "daisy-clip", "sunflower-clip"):
            with self.subTest(item=item):
                d = director({"ears": item})
                d.appear(10.0)
                d.record_key(11.0, "left")
                self.assertEqual(self.motion(d, 11.05, slot="ears"), 1)

    def test_fishing_rod_bobs_every_three_seconds(self):
        d = director({"back": "fishing-rod"})
        d.appear(10.0)
        self.assertEqual([self.motion(d, t) for t in (10.2, 12.9, 13.1, 13.5, 16.2)], [0, 0, 1, 0, 1])

    def test_frog_hat_blinks_just_after_the_cat(self):
        d = director({"hat": "frog-hat"})
        d.appear(10.0)
        states = list(scan(d, 10.0, 16.0))
        blink = next(t for t, s in states if s.eyes == "blink")
        frog = {round(t, 2): dict(s.motion).get("hat", 0) for t, s in states}
        self.assertEqual(frog[round(blink, 2)], 0)
        self.assertEqual(frog[round(blink + 0.2, 2)], 1)
        self.assertEqual(frog[round(blink + 0.4, 2)], 0)

    def test_items_rest_and_eyes_stay_open_during_bursts(self):
        d = director({"back": "dragon-wings", "neck": "bell-collar"})
        d.appear(10.0)
        seen = [s for _, s in scan(d, 10.0, 16.0)]
        seen += [s for _, s in fast_typing(d, 16.0, 3.0, step=0.05)]
        for s in seen:
            if s.burst:
                self.assertEqual((s.motion, s.eyes), ((), "open"), s)
        self.assertTrue(any(s.burst for s in seen) and any(s.eyes == "blink" for s in seen))

    def test_likely_states_cover_squashes_oops_and_bursts_in_every_pose(self):
        states = set(director({"back": "dragon-wings"}).likely_states())
        for pose in POSES:
            self.assertIn(FrameState(pose=pose, eyes="oops"), states)
            for squash in (1, 2, 3, 4):
                self.assertIn(FrameState(pose=pose, squash=squash), states)
            self.assertIn(FrameState(pose=pose, mouth_open=True, burst="dragon-wings", burst_frame=3), states)

    def test_likely_states_include_each_motion_frame(self):
        states = set(director({"back": "golden-wings"}).likely_states())
        for pose in POSES:
            for frame in (1, 2, 3):
                self.assertIn(FrameState(pose=pose, motion=(("back", frame),)), states)


def fast_typing(d, start, seconds, step=0.05):
    """Feed fast typing: an excited pose every step, returning the states."""
    states = []
    t = start
    while t < start + seconds:
        d.record_key(t, "left")
        states.append((t, d.frame_state(t, "excited", fading=False)))
        t = round(t + step, 6)
    return states


class BurstTests(unittest.TestCase):
    def test_fire_needs_a_streak_then_plays_every_frame_with_an_open_mouth(self):
        d = director({"back": "dragon-wings"})
        d.appear(10.0)
        self.assertIsNone(d.frame_state(11.0, "excited", fading=False).burst)
        states = fast_typing(d, 11.0, 3.0, step=0.02)
        fire = [(t, s) for t, s in states if s.burst == "dragon-wings"]
        self.assertTrue(fire)
        self.assertGreaterEqual(fire[0][0] - 11.0, 1.5)
        self.assertTrue(all(s.mouth_open for _, s in fire))
        self.assertEqual(sorted({s.burst_frame for _, s in fire}), list(range(8)))

    def test_fire_cools_down(self):
        d = director({"back": "dragon-wings"})
        d.appear(10.0)
        states = fast_typing(d, 10.2, 9.0, step=0.02)
        starts = [t for (t, s), (_, previous) in zip(states[1:], states)
                  if s.burst and not previous.burst]
        self.assertEqual(len(starts), 1, starts)

    def test_slow_typing_never_breathes_fire(self):
        d = director({"back": "dragon-wings"})
        d.appear(10.0)
        for i in range(40):  # about 36 words a minute, even when the pose is excited
            t = 10.2 + i * 0.33
            d.record_key(t, ("left", "right")[i % 2])
            self.assertIsNone(d.frame_state(t, "excited", fading=False).burst)

    def test_fire_at_a_steady_seventy_words_a_minute(self):
        d = director({"back": "dragon-wings"})
        d.appear(10.0)
        bursts = set()
        for i in range(25):
            t = 10.2 + i * 0.17
            d.record_key(t, ("left", "right")[i % 2])
            bursts.add(d.frame_state(t, ("tap-left", "tap-right")[i % 2], fading=False).burst)
        self.assertIn("dragon-wings", bursts)

    def test_holding_backspace_never_breathes_fire(self):
        d = director({"back": "dragon-wings"})
        d.appear(10.0)
        for i in range(80):
            t = 10.2 + i * 0.05
            d.record_key(t, "erase")
            self.assertIsNone(d.frame_state(t, "excited", fading=False).burst)

    def test_keys_before_the_cat_first_appears_are_counted_safely(self):
        d = director({"hat": "wizard-hat", "glasses": "heart-glasses", "back": "dragon-wings"})
        for i in range(60):
            d.record_key(1.0 + i * 0.01, ("stomp", "left", "erase")[i % 3])
        d.appear(5.0)
        self.assertEqual(d.frame_state(5.5, "idle", fading=False).pose, "idle")

    def test_hours_of_typing_with_no_caret_keep_memory_flat(self):
        d = director({"back": "dragon-wings"})
        for i in range(20000):
            d.record_key(1.0 + i * 0.1, "left")
        self.assertLessEqual(len(d._typed), 11)

    def test_key_count_carries_across_appearances(self):
        d = director({"hat": "party-hat"})
        d.appear(10.0)
        for i in range(60):
            d.record_key(10.2 + i * 0.1, "left")
        d.frame_state(16.5, "idle", fading=False)
        d.appear(30.0)  # the cat hid during a pause, then came back
        for i in range(40):
            d.record_key(30.2 + i * 0.1, "left")
        self.assertEqual(d.frame_state(34.15, "tap-left", fading=False).burst, "party-hat")

    def test_side_and_below_come_from_appear(self):
        d = director({"back": "dragon-wings"})
        d.appear(10.0, side="left", below=True)
        fire = [s for _, s in fast_typing(d, 10.2, 2.5, step=0.02) if s.burst]
        self.assertTrue(fire)
        self.assertTrue(all(s.side == "left" and s.below for s in fire))
        quiet = d.frame_state(30.0, "idle", fading=False)
        self.assertEqual((quiet.side, quiet.below), ("right", False))

    def test_no_burst_starts_during_pop_in_or_fading(self):
        d = director({"hat": "wizard-hat"})
        d.appear(10.0)
        d.record_key(10.05, "stomp")
        self.assertIsNone(d.frame_state(10.1, "excited", fading=False).burst)
        self.assertEqual(d.frame_state(10.2, "idle", fading=False).burst, "wizard-hat",
                         "it waited out the pop-in")
        d.frame_state(10.8, "idle", fading=False)  # finished at 10.7
        d.record_key(13.3, "stomp")
        self.assertIsNone(d.frame_state(13.31, "idle", fading=True).burst)
        d.record_key(14.6, "stomp")
        self.assertEqual(d.frame_state(14.61, "excited", fading=False).burst, "wizard-hat")
        self.assertEqual(d.frame_state(14.8, "idle", fading=True).burst, "wizard-hat",
                         "a started burst finishes during the fade")

    def test_one_burst_at_a_time_and_waiting_bursts_expire(self):
        d = director({"hat": "wizard-hat", "glasses": "heart-glasses"})
        d.appear(10.0)
        for i in range(49):
            d.record_key(10.2 + i * 0.01, "left")
        d.record_key(11.0, "stomp")  # 50th gesture: hearts and sparkles together
        first = d.frame_state(11.01, "excited", fading=False).burst
        self.assertEqual(first, "wizard-hat", "rarer item goes first")
        playing = {d.frame_state(11.01 + i * 0.02, "idle", fading=False).burst for i in range(25)}
        self.assertNotIn("heart-glasses", playing)
        # Hearts waited more than 1 s for the gap: dropped, not played late.
        later = {d.frame_state(13.6 + i * 0.05, "idle", fading=False).burst for i in range(40)}
        self.assertNotIn("heart-glasses", later)

    def test_gap_separates_bursts(self):
        d = director({"hat": "wizard-hat"})
        d.appear(10.0)
        d.record_key(11.0, "stomp")
        d.frame_state(11.0, "excited", fading=False)
        end = next(t for t in (11.0 + i * 0.01 for i in range(200))
                   if d.frame_state(t, "idle", fading=False).burst is None)
        d.record_key(end + 1.0, "stomp")
        self.assertIsNone(d.frame_state(end + 1.01, "excited", fading=False).burst)
        d.record_key(end + 2.6, "stomp")
        self.assertEqual(d.frame_state(end + 2.61, "excited", fading=False).burst, "wizard-hat")

    def test_likely_states_include_burst_frames(self):
        d = director({"back": "dragon-wings"})
        d.appear(10.0, side="left")
        states = set(d.likely_states())
        for frame in range(8):
            self.assertIn(FrameState(pose="excited", mouth_open=True, burst="dragon-wings",
                                     burst_frame=frame, side="left"), states)

    def test_party_hat_confetti_on_every_hundredth_gesture(self):
        d = director({"hat": "party-hat"})
        d.appear(10.0)
        for i in range(99):
            d.record_key(10.2 + i * 0.1, "left")
        self.assertIsNone(d.frame_state(20.0, "idle", fading=False).burst)
        d.record_key(20.05, "left")
        self.assertEqual(d.frame_state(20.1, "tap-left", fading=False).burst, "party-hat")

    def test_periodic_glint_respects_the_gap_with_other_bursts(self):
        d = director({"hat": "crown", "glasses": "sunglasses"})
        d.appear(10.0)
        starts, previous = [], None
        for i in range(1600):
            t = round(10.0 + i * 0.01, 2)
            burst = d.frame_state(t, "idle", fading=False).burst
            if burst and burst != previous:
                starts.append((t, burst))
            previous = burst
        # Both glints come due together every 5 s. Only one fits before the
        # 2.5 s gap, so the other is dropped, and goes first next time.
        self.assertEqual(starts, [(15.0, "crown"), (20.0, "sunglasses"), (25.0, "crown")])

    def test_headphone_notes_repeat_on_their_period(self):
        d = director({"ears": "headphones"})
        d.appear(10.0)
        starts, previous = [], None
        for i in range(1300):
            t = 10.0 + i * 0.01
            burst = d.frame_state(t, "idle", fading=False).burst
            if burst and not previous:
                starts.append(round(t, 2))
            previous = burst
        self.assertEqual(starts, [14.0, 18.0, 22.0])


def typing(d, start, seconds, gap, pose="tap-left", gestures=("left", "right"), step=0.01):
    """Type a key every ``gap`` seconds and sample every ``step``; returns (t, state)."""
    states, t, next_key, n = [], start, start, 0
    while t < start + seconds:
        if t >= next_key:
            d.record_key(t, gestures[n % len(gestures)])
            n += 1
            next_key = round(next_key + gap, 6)
        states.append((t, d.frame_state(t, pose, fading=False)))
        t = round(t + step, 6)
    return states


def runs(states, value):
    """Lengths (in samples) of each unbroken run where value(state) is truthy."""
    lengths, count = [], 0
    for _, state in states:
        if value(state):
            count += 1
        elif count:
            lengths.append(count)
            count = 0
    return lengths


class RunToCompletionTests(unittest.TestCase):
    """Once an animation starts, nothing cuts it short; then it cools down."""

    def test_more_typing_never_restarts_a_swing(self):
        d = director({"neck": "bell-collar"})
        d.appear(10.0)
        frame = lambda t: dict(d.frame_state(t, "tap-left", fading=False).motion).get("neck", 0)
        d.record_key(11.0, "left")
        self.assertEqual(frame(11.05), 1)
        d.record_key(11.08, "right")
        self.assertEqual([frame(11.09), frame(11.2), frame(11.31)], [1, 2, 0], "the first swing finishes")

    def test_a_swing_cools_down_before_the_next(self):
        d = director({"neck": "bell-collar"})
        d.appear(10.0)
        frame = lambda t: dict(d.frame_state(t, "tap-left", fading=False).motion).get("neck", 0)
        d.record_key(11.0, "left")
        frame(11.31)
        d.record_key(11.4, "right")
        self.assertEqual(frame(11.42), 0, "still cooling down")
        d.record_key(11.55, "right")
        self.assertEqual(frame(11.57), 3)

    def test_steady_typing_only_shows_whole_swings(self):
        for gap in (0.06, 0.13, 0.25, 0.4):
            with self.subTest(gap=gap):
                d = director({"neck": "bell-collar", "ears": "daisy-clip"})
                d.appear(10.0)
                states = typing(d, 10.3, 6.0, gap)
                for slot in ("neck", "ears"):
                    swings = runs(states, lambda s: dict(s.motion).get(slot, 0))
                    self.assertTrue(swings)
                    self.assertTrue(all(29 <= n <= 31 for n in swings), (slot, swings))

    def test_a_stomp_finishes_before_another_and_then_cools_down(self):
        d = director()
        d.appear(10.0)
        squash = lambda t: d.frame_state(t, "excited", fading=False).squash
        d.record_key(11.0, "stomp")
        d.record_key(11.1, "stomp")
        self.assertEqual([squash(11.12), squash(11.17)], [3, 0], "the second Enter did not restart it")
        d.record_key(11.3, "stomp")
        self.assertEqual(squash(11.31), 0, "still cooling down")
        d.record_key(11.45, "stomp")
        self.assertEqual(squash(11.46), 4)

    def test_oops_plays_once_in_full_then_cools_down(self):
        d = director()
        d.appear(10.0)
        eyes = lambda t: d.frame_state(t, "idle", fading=False).eyes
        for t in (11.0, 11.1, 11.2, 11.3):
            d.record_key(t, "erase")
        for t in (11.4, 11.5, 11.6, 11.7):
            d.record_key(t, "erase")
        self.assertEqual([eyes(11.85), eyes(11.95)], ["oops", "open"], "not extended by more Backspaces")
        for t in (12.1, 12.2, 12.3, 12.4):
            d.record_key(t, "erase")
        self.assertNotEqual(eyes(12.45), "oops", "still cooling down")
        for t in (13.0, 13.1, 13.2, 13.3):
            d.record_key(t, "erase")
        self.assertEqual(eyes(13.35), "oops")

    def test_items_keep_moving_through_blinks_and_squashes(self):
        d = director({"back": "dragon-wings", "neck": "bell-collar"})
        d.appear(10.0)
        states = [s for _, s in scan(d, 10.0, 16.0)]
        self.assertTrue(any(s.eyes == "blink" and dict(s.motion).get("back") for s in states))
        d.record_key(16.5, "left")
        d.record_key(16.55, "stomp")
        s = d.frame_state(16.56, "excited", fading=False)
        self.assertEqual((s.squash, dict(s.motion).get("neck")), (4, 1))

    def test_wings_finish_each_beat_and_bursts_wait_for_them(self):
        d = director({"back": "dragon-wings"})
        d.appear(10.0)
        states = typing(d, 10.3, 12.0, 0.13, pose="excited")
        self.assertTrue(any(s.burst for _, s in states))
        frames = [dict(s.motion).get("back", 0) for _, s in states]
        for before, after in zip(frames, frames[1:]):
            self.assertIn(after, (before, (before + 1) % 4), "the wings never snap back mid-beat")
        for (_, before), (_, after) in zip(states, states[1:]):
            if after.burst and not before.burst:
                self.assertEqual(after.motion, (), "a burst starts with the wings at rest")
                self.assertIn(before.motion, ((), (("back", 3),)), "after a finished beat")

    def test_a_cape_finishes_its_flutter_and_a_glint_still_gets_its_turn(self):
        d = director({"back": "royal-cape", "hat": "crown"})
        d.appear(10.0)
        states = typing(d, 10.3, 12.0, 0.06, pose="excited")
        flutters = runs(states, lambda s: dict(s.motion).get("back", 0))
        self.assertTrue(flutters)
        self.assertTrue(all(n % 20 in (0, 1, 19) for n in flutters), flutters)
        self.assertTrue(any(s.burst == "crown" for _, s in states), "the glint is not starved")

    def test_bobs_and_frog_blinks_play_whole(self):
        d = director({"back": "fishing-rod", "hat": "frog-hat"})
        d.appear(10.0)
        states = list(scan(d, 10.0, 30.0))
        bobs = runs(states, lambda s: dict(s.motion).get("back", 0))
        frogs = runs(states, lambda s: dict(s.motion).get("hat", 0))
        self.assertTrue(bobs and frogs)
        self.assertTrue(all(39 <= n <= 41 for n in bobs), bobs)
        self.assertTrue(all(11 <= n <= 13 for n in frogs), frogs)

    def test_busy_until_covers_a_playing_burst_but_not_endless_flapping(self):
        d = director({"back": "dragon-wings"})
        d.appear(10.0)
        self.assertLess(d.busy_until(), 10.5, "flapping alone never keeps the cat up")
        states = typing(d, 10.3, 6.0, 0.13, pose="excited")
        start = next(t for t, s in states if s.burst)
        d2 = director({"back": "dragon-wings"})
        d2.appear(10.0)
        for t, _ in typing(d2, 10.3, start - 10.3 + 0.011, 0.13, pose="excited"):
            pass
        self.assertGreaterEqual(d2.busy_until(), start + 8 / 12 - 0.02)
