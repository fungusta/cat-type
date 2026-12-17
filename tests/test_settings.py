import json
import tempfile
import unittest
from pathlib import Path

from cat_settings import (
    CAT_VARIANTS,
    AppSettings,
    SettingsStore,
)


class AppSettingsTests(unittest.TestCase):
    def test_only_six_canonical_cat_styles_are_registered(self) -> None:
        self.assertEqual(
            CAT_VARIANTS,
            (
                "gray",
                "ginger",
                "charcoal",
                "brown-tabby",
                "white",
                "black-white",
            ),
        )

    def test_all_bundled_cat_variants_are_valid_styles(self) -> None:
        for variant in CAT_VARIANTS:
            with self.subTest(variant=variant):
                self.assertEqual(
                    AppSettings(cat_style=variant).normalized().cat_style,
                    variant,
                )

    def test_legacy_monitoring_consent_is_ignored_and_not_resaved(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            path.write_text(
                '{"enabled": false, "monitoring_consent": true}',
                encoding="utf-8",
            )

            store = SettingsStore(path)
            settings = store.load()
            store.save(settings)

            self.assertFalse(settings.enabled)
            self.assertFalse(hasattr(settings, "monitoring_consent"))
            self.assertNotIn("monitoring_consent", json.loads(path.read_text()))

    def test_metrics_view_defaults_to_line_and_normalizes_invalid_values(
        self,
    ) -> None:
        self.assertEqual(AppSettings().metrics_view, "line")
        self.assertEqual(
            AppSettings(metrics_view="columns").normalized().metrics_view,
            "columns",
        )
        self.assertEqual(
            AppSettings(metrics_view="curve").normalized().metrics_view,
            "line",
        )

    def test_store_round_trips_metrics_view_and_defaults_older_files(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            path.write_text('{"enabled": true}', encoding="utf-8")
            self.assertEqual(SettingsStore(path).load().metrics_view, "line")

            saved = SettingsStore(path).save(
                AppSettings(metrics_view="columns")
            )
            self.assertEqual(saved.metrics_view, "columns")
            self.assertEqual(
                SettingsStore(path).load().metrics_view,
                "columns",
            )

    def test_animations_setting_defaults_on_and_round_trips(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            path.write_text('{"enabled": true}', encoding="utf-8")
            self.assertTrue(SettingsStore(path).load().animations)
            SettingsStore(path).save(AppSettings(animations=False))
            self.assertFalse(SettingsStore(path).load().animations)
        self.assertIs(AppSettings(animations=0).normalized().animations, False)

    def test_sounds_default_off_at_half_volume_and_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            path.write_text('{"enabled": true}', encoding="utf-8")
            loaded = SettingsStore(path).load()
            self.assertFalse(loaded.sounds)
            self.assertEqual(loaded.sound_volume, 50)
            SettingsStore(path).save(AppSettings(sounds=True, sound_volume=80))
            loaded = SettingsStore(path).load()
            self.assertTrue(loaded.sounds)
            self.assertEqual(loaded.sound_volume, 80)
        self.assertEqual(AppSettings(sound_volume=140).normalized().sound_volume, 100)
        self.assertEqual(AppSettings(sound_volume=-3).normalized().sound_volume, 0)
        self.assertIs(AppSettings(sounds=1).normalized().sounds, True)

    def test_store_round_trips_vector_cat_style(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            store = SettingsStore(path)

            for family in CAT_VARIANTS:
                with self.subTest(family=family):
                    variant = family
                    saved = store.save(AppSettings(cat_style=variant))
                    self.assertEqual(saved.cat_style, variant)
                    self.assertEqual(store.load().cat_style, variant)

    def test_preview_svg_style_aliases_migrate_without_losing_other_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            store = SettingsStore(path)
            for family in CAT_VARIANTS:
                with self.subTest(family=family):
                    path.write_text(json.dumps({
                        "cat_style": f"{family}-svg", "size_percent": 175,
                        "placement": "below-left", "enabled": False,
                    }), encoding="utf-8")
                    settings = store.load()
                    self.assertEqual(settings.cat_style, family)
                    self.assertEqual(settings.size_percent, 175)
                    self.assertEqual(settings.placement, "below-left")
                    self.assertFalse(settings.enabled)
                    store.save(settings)
                    self.assertEqual(json.loads(path.read_text())["cat_style"], family)

    def test_normalizes_invalid_and_out_of_range_values(self) -> None:
        settings = AppSettings(
            cat_style="blue",
            size_percent=999,
            hold_seconds=0.1,
            placement="middle",
        ).normalized()

        self.assertEqual(settings.cat_style, "alternate")
        self.assertEqual(settings.size_percent, 175)
        self.assertEqual(settings.hold_seconds, 0.5)
        self.assertEqual(settings.placement, "above-right")

    def test_store_round_trips_settings_and_ignores_unknown_keys(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            path.write_text(
                json.dumps(
                    {
                        "version": 99,
                        "enabled": False,
                        "cat_style": "ginger",
                        "future_option": "safe to ignore",
                    }
                ),
                encoding="utf-8",
            )

            settings = SettingsStore(path).load()
            self.assertFalse(settings.enabled)
            self.assertEqual(settings.cat_style, "ginger")

            settings.size_percent = 125
            saved = SettingsStore(path).save(settings)
            self.assertEqual(saved.size_percent, 125)
            self.assertEqual(SettingsStore(path).load(), saved)

    def test_bad_file_falls_back_to_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            path.write_text("{bad json", encoding="utf-8")
            self.assertEqual(SettingsStore(path).load(), AppSettings())


if __name__ == "__main__":
    unittest.main()
