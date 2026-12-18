from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import ui_image_cache
from ui_image_cache import STAGE_PIXELS, THUMB_PIXELS, StageImageCache


OUTFIT = {"hat": "none", "glasses": "round-glasses", "neck": "none", "back": "none", "ears": "none"}


class Counter:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def frame(self, assets_root, variant, pose, size, **outfit):
        self.calls.append((variant, pose, size, outfit))
        return Image.new("RGBA", (size, size), (255, 0, 0, 255))

    def item(self, assets_root, item_id, size):
        self.calls.append((item_id, size))
        return Image.new("RGBA", (size, size), (0, 0, 255, 255))


class StageImageCacheTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = Path(tempfile.mkdtemp())
        self.counter = Counter()
        patcher = patch.multiple(ui_image_cache, load_frame=self.counter.frame, item_art=self.counter.item)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.cache = StageImageCache(Path("assets"), self.directory)

    def test_frame_cached_on_second_call(self) -> None:
        first = self.cache.frame("gray", OUTFIT, "idle")
        second = self.cache.frame("gray", dict(OUTFIT), "idle")

        self.assertEqual(first, second)
        self.assertTrue(first.is_file())
        self.assertEqual(self.counter.calls, [("gray", "idle", STAGE_PIXELS, OUTFIT)])
        with Image.open(first) as image:
            self.assertEqual(image.size, (STAGE_PIXELS, STAGE_PIXELS))

    def test_cached_frame_never_renders(self) -> None:
        self.assertIsNone(self.cache.cached_frame("gray", OUTFIT, "idle"))
        self.assertEqual(self.counter.calls, [])

        rendered = self.cache.frame("gray", OUTFIT, "idle")

        self.assertEqual(self.cache.cached_frame("gray", OUTFIT, "idle"), rendered)
        self.assertEqual(len(self.counter.calls), 1)

    def test_different_arguments_get_different_files(self) -> None:
        paths = {
            self.cache.frame("gray", OUTFIT, "idle"),
            self.cache.frame("ginger", OUTFIT, "idle"),
            self.cache.frame("gray", OUTFIT, "excited"),
            self.cache.frame("gray", {**OUTFIT, "hat": "beanie"}, "idle"),
        }
        self.assertEqual(len(paths), 4)

    def test_thumbnail_cached(self) -> None:
        first = self.cache.thumbnail("beanie")
        second = self.cache.thumbnail("beanie")

        self.assertEqual(first, second)
        self.assertEqual(self.counter.calls, [("beanie", THUMB_PIXELS)])
        self.assertIsNone(self.cache.cached_thumbnail("round-glasses"))

    def test_stale_files_cleared_at_init(self) -> None:
        old = self.cache.frame("gray", OUTFIT, "idle")
        unrelated = self.directory / "notes.txt"
        unrelated.write_text("keep")

        StageImageCache(Path("assets"), self.directory)

        self.assertFalse(old.exists())
        self.assertTrue(unrelated.exists())

    def test_missing_cache_dir_is_created(self) -> None:
        nested = self.directory / "a" / "b"
        cache = StageImageCache(Path("assets"), nested)
        self.assertTrue(cache.frame("gray", OUTFIT, "idle").is_file())

    def test_default_cache_dir_is_under_library_caches(self) -> None:
        self.assertEqual(
            ui_image_cache.default_cache_dir(Path("/Users/someone")),
            Path("/Users/someone/Library/Caches/Cat Type/ui"),
        )


if __name__ == "__main__":
    unittest.main()
