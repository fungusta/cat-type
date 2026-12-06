import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

from cat_accessories import ACCESSORY_BY_ID
from cat_animation import ITEM_BURSTS, ITEM_MOTIONS, FrameState
from cat_artwork import load_frame, overlay_geometry
from cat_settings import CAT_VARIANTS


ASSETS = Path(__file__).resolve().parents[1] / "assets"


def edge_alpha(image):
    """Highest alpha on the outermost one-pixel border of a picture."""
    alpha = image.getchannel("A")
    w, h = image.size
    return max(
        alpha.crop(box).getextrema()[1]
        for box in ((0, 0, w, 1), (0, h - 1, w, h), (0, 0, 1, h), (w - 1, 0, w, h))
    )


def side_alpha(image, size):
    """Highest alpha on the cat box's own left/right columns in a margin frame."""
    g = overlay_geometry(size)
    alpha = image.getchannel("A")
    return max(
        alpha.crop((g.left, 0, g.left + 1, g.height)).getextrema()[1],
        alpha.crop((g.left + size - 1, 0, g.left + size, g.height)).getextrema()[1],
    )


class ItemMotionArtworkTests(unittest.TestCase):
    def test_every_motion_item_declares_matching_frames(self):
        for item, spec in ITEM_MOTIONS.items():
            with self.subTest(item=item):
                root = ET.parse(ASSETS / "accessories" / f"{item}.svg").getroot()
                moving = [el for el in root.iter() if el.get("data-motion-frames") is not None]
                visible = [el for el in root.iter() if el.get("data-motion-visible") is not None]
                self.assertTrue(moving or visible)
                for el in moving:
                    self.assertEqual(len(el.get("data-motion-frames").split(";")), spec.frames)
                    self.assertIsNone(el.get("transform"))
                for el in visible:
                    frames = {int(value) for value in el.get("data-motion-visible").split()}
                    self.assertTrue(frames <= set(range(spec.frames)))

    def test_every_motion_frame_renders_differently_and_stays_inside(self):
        for item, spec in ITEM_MOTIONS.items():
            slot = ACCESSORY_BY_ID[item].slot
            for variant in CAT_VARIANTS:
                pictures = set()
                for frame in range(spec.frames):
                    with self.subTest(item=item, variant=variant, frame=frame):
                        state = FrameState(motion=((slot, frame),) if frame else ())
                        image = load_frame(
                            ASSETS, variant, "idle", 120, margin=True, state=state, **{slot: item}
                        )
                        self.assertEqual(edge_alpha(image), 0)
                        self.assertEqual(side_alpha(image, 120), 0)
                        pictures.add(image.tobytes())
                self.assertGreaterEqual(len(pictures), min(spec.frames, 2), (item, variant))


def burst_state(item, frame, side="right", below=False):
    spec = ITEM_BURSTS[item]
    return FrameState(
        pose="excited" if spec.open_mouth else "idle",
        mouth_open=spec.open_mouth,
        burst=item,
        burst_frame=frame,
        side=side,
        below=below,
    )


class BurstArtworkTests(unittest.TestCase):
    def test_every_burst_has_its_frames_on_the_margin_canvas(self):
        for item, spec in ITEM_BURSTS.items():
            with self.subTest(item=item):
                root = ET.parse(ASSETS / "effects" / f"{item}.svg").getroot()
                self.assertEqual(root.get("viewBox"), "-36 -30 192 150")
                ids = {el.get("id") for el in root.iter() if el.get("id", "").startswith("frame-")}
                self.assertEqual(ids, {f"frame-{n}" for n in range(spec.frames)})

    def test_effects_have_no_partial_opacity(self):
        for item in ITEM_BURSTS:
            with self.subTest(item=item):
                root = ET.parse(ASSETS / "effects" / f"{item}.svg").getroot()
                for el in root.iter():
                    for attribute in ("opacity", "fill-opacity", "stroke-opacity"):
                        self.assertIn(el.get(attribute), (None, "1"), (item, attribute))
                    self.assertFalse(el.tag.endswith("Gradient"), item)

    def test_every_burst_frame_draws_and_stays_inside_for_every_cat_and_side(self):
        for item, spec in ITEM_BURSTS.items():
            slot = ACCESSORY_BY_ID[item].slot
            for variant in CAT_VARIANTS:
                for side in ("right", "left"):
                    for frame in range(spec.frames):
                        with self.subTest(item=item, variant=variant, side=side, frame=frame):
                            state = burst_state(item, frame, side)
                            still = load_frame(ASSETS, variant, state.pose, 120, margin=True,
                                               state=FrameState(pose=state.pose, mouth_open=state.mouth_open),
                                               **{slot: item})
                            image = load_frame(ASSETS, variant, state.pose, 120, margin=True,
                                               state=state, **{slot: item})
                            self.assertEqual(edge_alpha(image), 0)
                            self.assertNotEqual(image.tobytes(), still.tobytes())

    def test_fire_reaches_into_the_margin_on_the_side_away_from_the_caret(self):
        g = overlay_geometry(120)
        peak = max(range(ITEM_BURSTS["dragon-wings"].frames), key=lambda f: f == 4)
        for side, box in (("right", (g.left + 120, 0, g.width, g.height)),
                          ("left", (0, 0, g.left, g.height))):
            image = load_frame(ASSETS, "gray", "excited", 120, margin=True,
                               state=burst_state("dragon-wings", peak, side), back="dragon-wings")
            self.assertEqual(image.getchannel("A").crop(box).getextrema()[1], 255, side)

    def test_below_clips_bursts_to_the_cat_box_top(self):
        g = overlay_geometry(120)
        for item, spec in ITEM_BURSTS.items():
            slot = ACCESSORY_BY_ID[item].slot
            for frame in range(spec.frames):
                with self.subTest(item=item, frame=frame):
                    image = load_frame(ASSETS, "white", "idle" if not spec.open_mouth else "excited", 120,
                                       margin=True, state=burst_state(item, frame, below=True),
                                       **{slot: item})
                    plain = load_frame(ASSETS, "white", "idle" if not spec.open_mouth else "excited", 120,
                                       margin=True, **{slot: item})
                    top = (0, 0, g.width, g.top)
                    self.assertEqual(image.crop(top).tobytes(), plain.crop(top).tobytes())
