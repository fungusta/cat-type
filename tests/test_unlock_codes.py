import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from achievements import AchievementStore, AchievementTracker, Redemption, progress, requirement
from cat_accessories import ACCESSORIES, ACCESSORY_BY_ID
from cat_settings import AppSettings, SettingsStore
from settings_copy import code_message
from usage_metrics import UsageMetrics
import unlock_codes


ROOT = Path(__file__).resolve().parents[1]
# A made-up code for these tests: real codes must never appear in the repo.
TEST_CODES = {
    unlock_codes.code_hash("MEWMEW"): ("flower-crown",),
    unlock_codes.code_hash("TWOFOLD"): ("monocle", "paw-print-tee"),
    unlock_codes.code_hash("WHOLELOT"): unlock_codes.EVERY_ITEM,
}


class UnlockCodeTests(unittest.TestCase):
    def tracker(self, metrics=None):
        return AchievementTracker(AchievementStore(self.path), metrics or UsageMetrics())

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "achievements.json"
        codes = patch.dict(unlock_codes.CODES, TEST_CODES)
        codes.start()
        self.addCleanup(codes.stop)

    def test_codes_match_ignoring_case_spaces_and_dashes(self):
        for typed in ("MEWMEW", "mewmew", "  Mew-mew ", "mew mew", "MEW_MEW"):
            with self.subTest(typed=typed):
                self.assertEqual(unlock_codes.items_for_code(typed), ("flower-crown",))
        for typed in ("", "   ", "MEWME", "MEWMEWW", None, 7, "X" * 200):
            with self.subTest(typed=typed):
                self.assertEqual(unlock_codes.items_for_code(typed), ())

    def test_every_code_gives_hidden_code_only_items_and_every_such_item_has_a_code(self):
        given = {item_id for code_hash, items in unlock_codes.CODES.items()
                 if code_hash not in TEST_CODES and items != unlock_codes.EVERY_ITEM
                 for item_id in items}
        code_items = {item.id for item in ACCESSORIES if item.metric == "code"}
        self.assertEqual(given, code_items)
        for item_id in code_items:
            with self.subTest(item=item_id):
                self.assertTrue(ACCESSORY_BY_ID[item_id].hidden)
                self.assertEqual(requirement(ACCESSORY_BY_ID[item_id]), "Redeem an unlock code")

    def test_only_hashes_of_codes_are_kept(self):
        for code_hash in unlock_codes.CODES:
            self.assertRegex(code_hash, re.compile(r"^[0-9a-f]{64}$"))

    def test_activity_never_unlocks_a_code_item(self):
        metrics = UsageMetrics(total_keystrokes=10_000_000, daily={f"2026-12-{day:02d}": 50 for day in range(1, 32)})
        tracker = self.tracker(metrics)
        for item in ACCESSORIES:
            if item.metric == "code":
                self.assertEqual(progress(item, metrics), 0)
                self.assertNotIn(item.id, tracker.unlocked)

    def test_redeeming_unlocks_once_and_saves_at_once(self):
        tracker = self.tracker()
        self.assertEqual(tracker.redeem(" mew mew "),
                         Redemption("unlocked", (ACCESSORY_BY_ID["flower-crown"],)))
        self.assertIn("flower-crown", self.tracker().unlocked)
        self.assertEqual(tracker.redeem("MEWMEW"),
                         Redemption("owned", (ACCESSORY_BY_ID["flower-crown"],)))
        self.assertEqual(tracker.redeem("MEWMOW"), Redemption("unknown"))
        self.assertEqual(tracker.redeem("   "), Redemption("empty"))
        self.assertEqual(tracker.redeem(None), Redemption("empty"))
        self.assertEqual(tracker.allowed("flower-crown", "hat"), "flower-crown")

    def test_a_code_can_give_several_items_and_only_the_new_ones_are_reported(self):
        tracker = self.tracker()
        tracker.unlocked.add("monocle")
        self.assertEqual(tracker.redeem("twofold"),
                         Redemption("unlocked", (ACCESSORY_BY_ID["paw-print-tee"],)))

    def test_a_code_can_unlock_the_whole_wardrobe(self):
        self.assertEqual(sum(items == unlock_codes.EVERY_ITEM for code_hash, items
                             in unlock_codes.CODES.items() if code_hash not in TEST_CODES), 1)
        tracker = self.tracker()
        tracker.unlocked.add("crown")
        result = tracker.redeem("whole lot")
        self.assertEqual(result.status, "unlocked")
        self.assertNotIn(ACCESSORY_BY_ID["crown"], result.items)
        everything = {item.id for item in ACCESSORIES}
        self.assertEqual(tracker.unlocked, everything)
        self.assertEqual(self.tracker().unlocked, everything)
        self.assertEqual(tracker.redeem("WHOLELOT").status, "owned")

    def test_messages_count_items_when_there_are_too_many_to_name(self):
        self.assertEqual(code_message("unlocked", ("Hat",) * 54),
                         "Unlocked 54 items. They're waiting in the Wardrobe.")

    def test_messages_name_what_was_unlocked(self):
        self.assertEqual(code_message("unlocked", ("Monocle",)),
                         "Unlocked: Monocle. It's waiting in the Wardrobe.")
        self.assertEqual(code_message("unlocked", ("Monocle", "Flower crown")),
                         "Unlocked: Monocle and Flower crown. They're waiting in the Wardrobe.")
        self.assertIn("already", code_message("owned"))
        self.assertIn("didn't work", code_message("unknown"))
        self.assertIn("didn't work", code_message("something-new"))


class OutfitSlotTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = SettingsStore(Path(directory.name) / "settings.json")

    def test_clothing_is_an_outfit_not_neckwear(self):
        self.assertEqual(ACCESSORY_BY_ID["suit-and-tie"].slot, "body")
        self.assertEqual(ACCESSORY_BY_ID["tuxedo"].slot, "body")
        for item in ACCESSORIES:
            self.assertNotIn("cape", item.id)

    def test_a_suit_saved_as_neckwear_is_still_worn_as_an_outfit(self):
        self.store.path.write_text('{"neck": "suit-and-tie"}', encoding="utf-8")
        loaded = self.store.load()
        self.assertEqual((loaded.neck, loaded.body), ("none", "suit-and-tie"))

    def test_a_chosen_outfit_wins_over_an_old_neckwear_suit(self):
        self.store.path.write_text('{"neck": "tuxedo", "body": "striped-tee"}', encoding="utf-8")
        loaded = self.store.load()
        self.assertEqual((loaded.neck, loaded.body), ("none", "striped-tee"))

    def test_outfits_round_trip(self):
        self.store.save(AppSettings(body="overalls"))
        self.assertEqual(self.store.load().body, "overalls")
        self.assertEqual(AppSettings(body="bow-tie").normalized().body, "none")


if __name__ == "__main__":
    unittest.main()
