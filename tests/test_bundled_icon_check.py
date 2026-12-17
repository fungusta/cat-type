import importlib
import importlib.util
import tempfile
import unittest
from pathlib import Path


class BundledIconCheckTests(unittest.TestCase):
    def _module(self):
        spec = importlib.util.find_spec("scripts.check_bundled_icon")
        self.assertIsNotNone(spec, "bundled icon checker must exist")
        return importlib.import_module("scripts.check_bundled_icon")

    def test_accepts_expected_platform_icon(self) -> None:
        checker = self._module()
        entry = checker.validate_bundled_icon(
            {"assets/cat-type.icns"},
            "darwin",
        )
        self.assertEqual(entry, "assets/cat-type.icns")

    def test_accepts_windows_archive_path_separator(self) -> None:
        checker = self._module()
        try:
            entry = checker.validate_bundled_icon(
                {r"assets\cat-type.ico"},
                "win32",
            )
        except ValueError as exc:
            self.fail(str(exc))
        self.assertEqual(entry, "assets/cat-type.ico")

    def test_rejects_another_platforms_icon(self) -> None:
        checker = self._module()
        with self.assertRaisesRegex(
            ValueError,
            "assets/cat-type.png",
        ):
            checker.validate_bundled_icon(
                {"assets/cat-type.ico"},
                "linux",
            )

    def test_reads_resources_from_a_macos_one_directory_bundle(self) -> None:
        checker = self._module()
        with tempfile.TemporaryDirectory() as directory:
            contents = Path(directory) / "Cat Type.app" / "Contents"
            executable = contents / "MacOS" / "Cat Type"
            icon = contents / "Resources" / "assets" / "cat-type.icns"
            executable.parent.mkdir(parents=True)
            executable.touch()
            icon.parent.mkdir(parents=True)
            icon.touch()

            entries = checker.external_bundle_entries(executable, "darwin")

        self.assertIn("assets/cat-type.icns", entries)


class BundledRuntimeModuleCheckTests(unittest.TestCase):
    def _module(self):
        return importlib.import_module("scripts.check_bundled_icon")

    def test_accepts_expected_linux_runtime_modules(self) -> None:
        checker = self._module()
        modules = checker.validate_bundled_runtime_modules(
            {
                "PIL._tkinter_finder",
                "pynput.keyboard._xorg",
                "pynput.mouse._xorg",
                "pystray._xorg",
            },
            "linux",
        )
        self.assertEqual(
            modules,
            (
                "PIL._tkinter_finder",
                "pynput.keyboard._xorg",
                "pynput.mouse._xorg",
                "pystray._xorg",
            ),
        )

    def test_rejects_missing_linux_input_backends(self) -> None:
        checker = self._module()
        with self.assertRaisesRegex(
            ValueError,
            "pynput.keyboard._xorg, pynput.mouse._xorg",
        ):
            checker.validate_bundled_runtime_modules(
                {"PIL._tkinter_finder", "pystray._xorg"},
                "linux",
            )


    def test_rejects_missing_windows_pynput_backends(self) -> None:
        checker = self._module()
        with self.assertRaisesRegex(ValueError, "pynput.keyboard._win32"):
            checker.validate_bundled_runtime_modules(
                {"PIL._tkinter_finder", "pynput.mouse._win32"},
                "win32",
            )

    def test_rejects_missing_pillow_tk_bridge(self) -> None:
        checker = self._module()
        with self.assertRaisesRegex(ValueError, "PIL._tkinter_finder"):
            checker.validate_bundled_runtime_modules(
                {
                    "pynput.keyboard._xorg",
                    "pynput.mouse._xorg",
                    "pystray._xorg",
                },
                "linux",
            )


class BundledCatArtworkCheckTests(unittest.TestCase):
    def test_every_wardrobe_accessory_is_required_in_release_packages(self):
        from cat_accessories import ACCESSORIES
        checker = importlib.import_module("scripts.check_bundled_icon")
        validator = getattr(checker, "validate_bundled_accessories", None)
        self.assertIsNotNone(validator, "Release checks must validate accessory assets")
        entries = {f"assets/accessories/{item.id}.svg" for item in ACCESSORIES}
        self.assertEqual(set(validator(entries)), entries)
        self.assertEqual(set(validator({entry.replace('/', '\\') for entry in entries})), entries)
        for entry in entries:
            with self.subTest(missing=entry), self.assertRaisesRegex(ValueError, entry):
                validator(entries - {entry})

    def test_every_typing_sound_is_required_in_release_packages(self):
        from typing_sounds import ALL_SOUNDS
        checker = importlib.import_module("scripts.check_bundled_icon")
        entries = {f"assets/sounds/{name}.wav" for name in ALL_SOUNDS}
        self.assertEqual(set(checker.validate_bundled_sounds(entries)), entries)
        self.assertEqual(
            set(checker.validate_bundled_sounds({entry.replace('/', '\\') for entry in entries})),
            entries,
        )
        for entry in entries:
            with self.subTest(missing=entry), self.assertRaisesRegex(ValueError, entry):
                checker.validate_bundled_sounds(entries - {entry})

    def test_all_six_svg_masters_are_required(self):
        from cat_settings import CAT_VARIANTS
        checker = importlib.import_module("scripts.check_bundled_icon")
        entries = {f"assets/vector-cats/{cat}.svg" for cat in CAT_VARIANTS}
        self.assertEqual(set(checker.validate_bundled_cat_artwork(entries)), entries)
        entries.remove("assets/vector-cats/ginger.svg")
        with self.assertRaisesRegex(ValueError, "ginger.svg"):
            checker.validate_bundled_cat_artwork(entries)

    def test_obsolete_animation_pngs_are_rejected_but_native_icon_is_allowed(self):
        from cat_settings import CAT_VARIANTS
        checker = importlib.import_module("scripts.check_bundled_icon")
        entries = {f"assets\\vector-cats\\{cat}.svg" for cat in CAT_VARIANTS}
        entries.add("assets/cat-type.png")
        checker.validate_bundled_cat_artwork(entries)
        for legacy in ("tabby-frames/gray/idle.png", "bongo-frames/idle.png", "frames/idle.png"):
            with self.subTest(legacy=legacy), self.assertRaisesRegex(ValueError, "obsolete"):
                checker.validate_bundled_cat_artwork(entries | {f"assets/{legacy}"})


if __name__ == "__main__":
    unittest.main()
