"""Exercise platform image boundaries with real vectors and small OS adapters.

These tests verify the data passed to native APIs; window-manager behavior is
covered separately by tests that run on the corresponding platform.
"""

import sys
import tkinter as tk
import unittest
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image, ImageTk

import cat_type
from cat_settings import CAT_VARIANTS, AppSettings


def _pixel_data(image):
    """Read pixels across Pillow versions without triggering deprecations."""
    flattened = getattr(image, "get_flattened_data", None)
    return flattened() if flattened is not None else image.getdata()


class VectorPlatformSurfaceTests(unittest.TestCase):
    def soft_edge_pixels(self, variant, **outfit):
        preview = cat_type.load_frame(cat_type.APP_DIR / "assets", variant, "idle", 120, **outfit)
        # Ear silhouettes vary; sample their rendered edges instead of a fixed point.
        pixels = [
            (index % preview.width, index // preview.width)
            for index, alpha in enumerate(_pixel_data(preview.getchannel("A")))
            if 0 < alpha < 128
        ]
        self.assertTrue(pixels, "The vector preview must contain soft edge pixels")
        return pixels

    def test_macos_native_image_is_exactly_twice_the_window_on_retina(self):
        """The image fills the window pixel for pixel, so macOS never resamples it."""
        class NativeImage:
            @classmethod
            def alloc(cls):
                return cls()

            def initWithData_(self, data):
                with Image.open(BytesIO(data)) as source:
                    self.size = source.size
                return self

        class NativeImageView:
            def setImage_(self, image):
                self.image = image

        surface = cat_type._MacOSNativeOverlaySurface("test")
        surface._window = SimpleNamespace(backingScaleFactor=lambda: 2.0)
        surface._tk_content_view = object()
        surface._image_view = view = NativeImageView()
        modules = {
            "AppKit": SimpleNamespace(NSImage=NativeImage),
            "Foundation": SimpleNamespace(NSData=SimpleNamespace(
                dataWithBytes_length_=lambda data, length: data[:length],
            )),
        }
        with patch.dict(sys.modules, modules):
            for percent in range(60, 176):
                points = max(1, round(120 * percent / 100))
                with self.subTest(percent=percent):
                    surface.set_cat_size(points)
                    surface.set_frame("gray", "idle")
                    window = cat_type.overlay_geometry(points)
                    self.assertEqual(view.image.size, (2 * window.width, 2 * window.height))

    def test_macos_native_images_are_kept_up_to_the_memory_budget(self):
        from cat_animation import FrameState
        from overlay_frames import frame_capacity

        class NativeImage:
            @classmethod
            def alloc(cls):
                return cls()

            def initWithData_(self, data):
                return self

        surface = cat_type._MacOSNativeOverlaySurface("test")
        surface.set_cat_size(120)
        surface._window = SimpleNamespace(backingScaleFactor=lambda: 2.0)
        surface._tk_content_view = object()
        surface._image_view = SimpleNamespace(setImage_=lambda image: None)
        modules = {
            "AppKit": SimpleNamespace(NSImage=NativeImage),
            "Foundation": SimpleNamespace(NSData=SimpleNamespace(
                dataWithBytes_length_=lambda data, length: data,
            )),
        }
        g = cat_type.overlay_geometry(120, scale=2)
        limit = frame_capacity(g.width, g.height)
        with patch.dict(sys.modules, modules), patch.object(cat_type, "vector_png", return_value=b"png"):
            for n in range(limit + 20):
                surface.set_frame("gray", FrameState(burst="crown", burst_frame=n))
        self.assertEqual(len(surface._images), limit)
        self.assertGreater(limit, 64)

    def test_macos_native_image_receives_vector_pixels_at_backing_resolution(self):
        class NativeImage:
            @classmethod
            def alloc(cls):
                return cls()

            def initWithData_(self, data):
                with Image.open(BytesIO(data)) as source:
                    self.pixels = source.convert("RGBA")
                return self

        class NativeImageView:
            width = 120

            def bounds(self):
                return SimpleNamespace(size=SimpleNamespace(width=self.width))

            def setImage_(self, image):
                self.image = image

        surface = cat_type._MacOSNativeOverlaySurface("test")
        surface.set_cat_size(120)
        surface._window = SimpleNamespace(backingScaleFactor=lambda: 2)
        surface._tk_content_view = object()
        surface._image_view = view = NativeImageView()
        modules = {
            "AppKit": SimpleNamespace(NSImage=NativeImage),
            "Foundation": SimpleNamespace(NSData=SimpleNamespace(
                dataWithBytes_length_=lambda data, length: data[:length],
            )),
        }
        with patch.dict(sys.modules, modules):
            for variant in CAT_VARIANTS:
                with self.subTest(variant=variant):
                    surface.set_cat_size(120)
                    surface.set_frame(variant, "tap-left")
                    first_image = view.image
                    g = cat_type.overlay_geometry(120, scale=2)
                    self.assertEqual(first_image.pixels.size, (g.width, g.height))
                    self.assertEqual(first_image.pixels.getpixel((0, 0))[3], 0)
                    self.assertEqual(
                        first_image.pixels.getpixel((g.left + 120, g.top + 80))[3], 255
                    )
                    surface.set_frame(variant, "tap-left")
                    self.assertIs(view.image, first_image)
                    surface.set_cat_size(210)
                    surface.set_frame(variant, "tap-left")
                    g = cat_type.overlay_geometry(210, scale=2)
                    self.assertEqual(view.image.pixels.size, (g.width, g.height))
                    self.assertIsNot(view.image, first_image)
                    surface.set_outfit("crown", "round-glasses")
                    surface.set_frame(variant, "tap-left")
                    dressed = cat_type.vector_png(
                        cat_type.frame_source_path(cat_type.ASSETS_ROOT, variant, "tap-left"),
                        "tap-left", 420, hat="crown", glasses="round-glasses",
                        margin=True, scale=2,
                    )
                    with Image.open(BytesIO(dressed)) as expected:
                        self.assertEqual(
                            view.image.pixels.tobytes(), expected.convert("RGBA").tobytes()
                        )
                    surface.set_outfit("none", "none")
                    surface.set_frame(variant, "tap-left")
                    with Image.open(BytesIO(dressed)) as expected:
                        self.assertNotEqual(
                            view.image.pixels.tobytes(), expected.convert("RGBA").tobytes()
                        )

    def test_linux_shape_uses_vector_alpha_at_overlay_size_and_empty_input_region(self):
        rectangles_by_kind = {}

        class ShapeWindow:
            def shape_rectangles(self, operation, kind, order, x, y, rectangles):
                rectangles_by_kind[kind] = rectangles

        native_display = SimpleNamespace(
            create_resource_object=lambda kind, identifier: ShapeWindow(),
            sync=lambda: None,
        )
        app = SimpleNamespace(
            settings=AppSettings(),
            _x_display=native_display,
            root=SimpleNamespace(winfo_id=lambda: 123),
            cat_size=210,
            debug=True,
        )
        modules = {
            "Xlib": SimpleNamespace(X=SimpleNamespace(YXBanded=3), display=object()),
            "Xlib.ext": SimpleNamespace(shape=SimpleNamespace(
                SO=SimpleNamespace(Set=0), SK=SimpleNamespace(Bounding=0, Input=2),
            )),
        }
        with patch.dict(sys.modules, modules), patch.object(cat_type, "IS_LINUX", True):
            cat_type.CatTypeApp._shape_linux_overlay(app, "white", "excited")
        self.assertEqual(rectangles_by_kind[2], [])
        bounds = rectangles_by_kind[0]
        self.assertGreater(len(bounds), 100)
        g = cat_type.overlay_geometry(210)
        self.assertTrue(all(0 <= x < g.width and 0 <= y < g.height and x + width <= g.width
                            for x, y, width, height in bounds))
        self.assertFalse(any(x == 0 and y == 0 for x, y, width, height in bounds))
        self.assertTrue(any(y == g.top + 70 and x <= g.left + 105 < x + width
                            for x, y, width, height in bounds))

    def test_linux_shape_matches_binary_display_alpha_and_excludes_soft_edge(self):
        rectangles_by_kind = {}

        class ShapeWindow:
            def shape_rectangles(self, operation, kind, order, x, y, rectangles):
                rectangles_by_kind[kind] = rectangles

        native_display = SimpleNamespace(
            create_resource_object=lambda kind, identifier: ShapeWindow(),
            sync=lambda: None,
        )
        app = SimpleNamespace(
            settings=AppSettings(hat="crown", glasses="round-glasses"),
            _x_display=native_display,
            root=SimpleNamespace(winfo_id=lambda: 123),
            cat_size=120,
            debug=True,
        )
        modules = {
            "Xlib": SimpleNamespace(X=SimpleNamespace(YXBanded=3), display=object()),
            "Xlib.ext": SimpleNamespace(shape=SimpleNamespace(
                SO=SimpleNamespace(Set=0), SK=SimpleNamespace(Bounding=0, Input=2),
            )),
        }
        for variant in CAT_VARIANTS:
            with self.subTest(variant=variant):
                with patch.dict(sys.modules, modules), patch.object(cat_type, "IS_LINUX", True):
                    cat_type.CatTypeApp._shape_linux_overlay(app, variant, "idle")

                g = cat_type.overlay_geometry(120)
                mask = Image.new("1", (g.width, g.height))
                mask_pixels = mask.load()
                for x, y, width, height in rectangles_by_kind[0]:
                    for row in range(y, y + height):
                        for column in range(x, x + width):
                            mask_pixels[column, row] = 1
                displayed = cat_type.load_frame(
                    cat_type.APP_DIR / "assets",
                    variant,
                    "idle",
                    120,
                    color_key_safe=True,
                    hat=app.settings.hat,
                    glasses=app.settings.glasses,
                    margin=True,
                )
                expected = displayed.getchannel("A").point(lambda alpha: 1 if alpha else 0, "1")
                self.assertEqual(mask.tobytes(), expected.tobytes())
                self.assertTrue(all(mask.getpixel((x + g.left, y + g.top)) == 0
                                    for x, y in self.soft_edge_pixels(
                                        variant, hat=app.settings.hat, glasses=app.settings.glasses)))

    def test_linux_tk_vector_frames_use_binary_alpha(self):
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk display unavailable: {error}")
        root.withdraw()
        try:
            app = cat_type.CatTypeApp.__new__(cat_type.CatTypeApp)
            app.root = root
            app.settings = AppSettings(hat="beanie", glasses="star-glasses")
            with (
                patch.object(cat_type, "IS_WINDOWS", False),
                patch.object(cat_type, "IS_LINUX", True),
            ):
                frames = app._load_frames(100)
            for variant in CAT_VARIANTS:
                with self.subTest(variant=variant):
                    displayed = ImageTk.getimage(frames[variant]["idle"]).convert("RGBA")
                    self.assertLessEqual(
                        set(_pixel_data(displayed.getchannel("A"))),
                        {0, 255},
                    )
                    g = cat_type.overlay_geometry(120)
                    self.assertTrue(all(displayed.getpixel((x + g.left, y + g.top))[3] == 0
                                        for x, y in self.soft_edge_pixels(
                                            variant, hat=app.settings.hat, glasses=app.settings.glasses)))

        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
