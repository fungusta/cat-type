"""Cat and item art as PNG files, for the SwiftUI windows on macOS.

The SwiftUI side draws images from paths, so Python renders the art once
with the same ``cat_artwork`` code the Tk windows use and keeps the files in
a per-run cache folder.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path

from cat_artwork import item_art, load_frame

STAGE_POSES = ("idle", "tap-left", "tap-right", "excited")
STAGE_SEQUENCE = ("idle", "tap-left", "idle", "tap-right", "excited", "idle")
# 2× for Retina: the stage card shows the cat at about 128 points.
STAGE_PIXELS = 256
THUMB_PIXELS = 128
_PREFIXES = ("stage-", "item-")


def default_cache_dir(home: Path | None = None) -> Path:
    return (home or Path.home()) / "Library" / "Caches" / "Cat Type" / "ui"


class StageImageCache:
    def __init__(self, assets_root: Path, cache_dir: Path | None = None) -> None:
        self.assets_root = assets_root
        self.cache_dir = cache_dir or default_cache_dir()
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        # Art can change between versions, so each run starts empty.
        for path in self.cache_dir.iterdir():
            if path.name.startswith(_PREFIXES) and path.suffix == ".png":
                path.unlink(missing_ok=True)

    def _frame_path(self, variant: str, outfit: dict[str, str], pose: str) -> Path:
        key = json.dumps([variant, sorted(outfit.items()), pose, STAGE_PIXELS])
        digest = hashlib.sha1(key.encode()).hexdigest()[:20]
        return self.cache_dir / f"stage-{digest}.png"

    def _thumbnail_path(self, item_id: str) -> Path:
        digest = hashlib.sha1(f"{item_id}:{THUMB_PIXELS}".encode()).hexdigest()[:20]
        return self.cache_dir / f"item-{digest}.png"

    def frame(self, variant: str, outfit: dict[str, str], pose: str) -> Path:
        path = self._frame_path(variant, outfit, pose)
        if not path.exists():
            image = load_frame(self.assets_root, variant, pose, STAGE_PIXELS, **outfit)
            _save(image, path)
        return path

    def cached_frame(self, variant: str, outfit: dict[str, str], pose: str) -> Path | None:
        path = self._frame_path(variant, outfit, pose)
        return path if path.exists() else None

    def thumbnail(self, item_id: str) -> Path:
        path = self._thumbnail_path(item_id)
        if not path.exists():
            _save(item_art(self.assets_root, item_id, THUMB_PIXELS), path)
        return path

    def cached_thumbnail(self, item_id: str) -> Path | None:
        path = self._thumbnail_path(item_id)
        return path if path.exists() else None


def _save(image, path: Path) -> None:
    # Write then rename, so SwiftUI never reads a half-written file.
    handle, temporary = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    os.close(handle)
    try:
        image.save(temporary, format="PNG")
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
