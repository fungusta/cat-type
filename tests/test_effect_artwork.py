import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

from cat_accessories import ACCESSORY_BY_ID
from cat_animation import ITEM_MOTIONS, FrameState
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
