import unittest
from unittest.mock import Mock, patch

import cat_type
from cat_type import HoverFade, make_window_non_interactive, pointer_over_cat
from cat_artwork import overlay_geometry


class TopLevelClickThroughTests(unittest.TestCase):
    def test_click_through_style_lands_on_the_top_level_window(self) -> None:
        # Tk's winfo_id() is a child inside the frame window that Windows
        # hit-tests, so the style must reach that top-level ancestor too.
        user32 = Mock()
        user32.GetAncestor.return_value = 0xBEEF
        user32.GetWindowLongW.return_value = 0
        with patch.object(cat_type, "IS_WINDOWS", True), patch.object(
            cat_type, "user32", user32
        ):
            make_window_non_interactive(0x1234)

        user32.GetAncestor.assert_called_once_with(0x1234, cat_type.GA_ROOT)
        styled = {call.args[0]: call.args[2] for call in user32.SetWindowLongW.call_args_list}
        self.assertIn(0xBEEF, styled)
        self.assertTrue(styled[0xBEEF] & cat_type.WS_EX_TRANSPARENT)
        self.assertTrue(styled[0xBEEF] & cat_type.WS_EX_LAYERED)


class PointerOverCatTests(unittest.TestCase):
    def test_pointer_inside_the_cat_counts_as_hovering(self) -> None:
        geometry = overlay_geometry(120)
        x = 100 + geometry.left + 60
        y = 200 + geometry.top + 60
        self.assertTrue(pointer_over_cat((x, y), (100, 200), 120))

    def test_pointer_over_a_hat_above_the_cat_counts_as_hovering(self) -> None:
        geometry = overlay_geometry(120)
        self.assertTrue(pointer_over_cat((100 + geometry.left + 60, 201), (100, 200), 120))

    def test_pointer_beside_or_away_from_the_cat_does_not(self) -> None:
        geometry = overlay_geometry(120)
        self.assertFalse(pointer_over_cat((100 + geometry.left - 1, 260), (100, 200), 120))
        self.assertFalse(pointer_over_cat((100 + geometry.left + 120, 260), (100, 200), 120))
        self.assertFalse(pointer_over_cat((150, 199), (100, 200), 120))
        self.assertFalse(pointer_over_cat((150, 200 + geometry.height), (100, 200), 120))


class HoverFadeTests(unittest.TestCase):
    def test_fades_down_while_hovering_and_back_up_after(self) -> None:
        fade = HoverFade(dimmed=0.25, seconds=0.2)
        self.assertEqual(fade.update(True, 0.0), 1.0)
        self.assertAlmostEqual(fade.update(True, 0.1), 0.625)
        self.assertAlmostEqual(fade.update(True, 0.5), 0.25)
        self.assertAlmostEqual(fade.update(False, 0.6), 0.625)
        self.assertAlmostEqual(fade.update(False, 1.0), 1.0)

    def test_snap_jumps_straight_to_the_target(self) -> None:
        fade = HoverFade(dimmed=0.25, seconds=0.2)
        fade.snap(True, 3.0)
        self.assertEqual(fade.update(True, 3.016), 0.25)
        fade.snap(False, 4.0)
        self.assertEqual(fade.update(False, 4.016), 1.0)


if __name__ == "__main__":
    unittest.main()
