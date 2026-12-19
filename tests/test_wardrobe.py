import sys
import tkinter as tk
import unittest
from tkinter import font as tkfont
from unittest.mock import Mock, patch
from pathlib import Path

from PIL import ImageTk

from cat_settings import AppSettings
from settings_window import SettingsWindow
from usage_metrics import UsageMetrics
from cat_accessories import ACCESSORY_BY_ID, ACCESSORY_SLOTS, visible_accessories
from cat_artwork import item_art
from wardrobe_view import AccessoryTile, ItemCarousel, WardrobeView, TRY_ON_RESTORE_MS, tile_tooltip
from ui_surfaces import RoundedPanel
import inspect


ASSETS = Path(__file__).resolve().parents[1] / 'assets'
HIDDEN = {'angel-wings', 'moon-pendant', 'sunflower-clip', 'cozy-scarf',
          'beta-bandana', 'shooting-star-clip', 'sunrise-scarf', 'butterfly-wings'}


def drawn_text(canvas: tk.Canvas) -> list[str]:
    return [canvas.itemcget(item, 'text') for item in canvas.find_all() if canvas.type(item) == 'text']


def shows_name(test: unittest.TestCase, tile, name: str) -> None:
    """The tile shows its one-line name, cut with an ellipsis only if it must be.

    Windows' Segoe UI fits every name; wider fonts elsewhere may not.
    """
    (text,) = drawn_text(tile)
    if sys.platform == 'win32' or text == name:
        test.assertEqual(text, name)
        return
    test.assertTrue(text.endswith('\u2026'), text)
    test.assertTrue(name.startswith(text[:-1].rstrip()), text)


class WardrobeTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.saved = []

    def window(self, unlocked=(), **settings):
        self.assertIn('unlocked_accessories', SettingsWindow.__init__.__annotations__, 'Settings must accept unlocked rewards')
        window = SettingsWindow(
            self.root, AppSettings(cat_style='white', **settings), self.saved.append,
            str(ASSETS / 'cat-type.png'), unlocked_accessories=set(unlocked),
            usage_metrics=UsageMetrics(total_keystrokes=640),
        )
        self.addCleanup(window.close)
        window.page_buttons['Wardrobe'].invoke()
        window.window.update()
        return window

    def assert_drawing_inside(self, canvas: tk.Canvas) -> None:
        """Every text and badge on a drawn card stays within its canvas."""
        width, height = canvas.winfo_width(), canvas.winfo_height()
        for item in canvas.find_all():
            x1, y1, x2, y2 = canvas.bbox(item)
            with self.subTest(canvas=str(canvas), item=canvas.itemcget(item, 'text')
                              if canvas.type(item) == 'text' else canvas.type(item)):
                self.assertGreaterEqual(x1, -1)
                self.assertGreaterEqual(y1, -1)
                self.assertLessEqual(x2, width + 1)
                self.assertLessEqual(y2, height + 1)


    def _view(self, unlocked=(), **outfit):
        """A bare WardrobeView with its own slot variables and change callback."""
        self.on_change = Mock()
        slots = {slot: tk.StringVar(master=self.root, value=outfit.get(slot, 'none'))
                 for slot in ACCESSORY_SLOTS}
        view = WardrobeView(
            self.root, assets_root=ASSETS, slots=slots, unlocked=set(unlocked),
            on_change=self.on_change, palette=self._palette(), fonts=self._fonts(),
            metrics=lambda: UsageMetrics(total_keystrokes=640),
        )
        view.pack()
        return view

    def _palette(self):
        return {'background': '#FFF9F3', 'card': '#FFFFFF', 'peach': '#FFF1B8', 'ink': '#302A33',
                'muted': '#575059', 'accent': '#F2D66B', 'accent_dark': '#5C4A1F', 'border': '#E8E1DA'}

    def _fonts(self):
        return {name: tkfont.Font(self.root, family='Segoe UI', size=size)
                for name, size in (('section', 14), ('control', 11), ('body', 11),
                                   ('small', 10), ('tiny', 9))}

    def _carousel_with(self, n_items):
        carousel = ItemCarousel(self.root, palette=self._palette(), fonts=self._fonts())
        tiles = []
        for index in range(n_items):
            tile = tk.Frame(carousel.strip, width=40, height=40)
            tile.item_id = f'item-{index}'
            tiles.append(tile)
        carousel.set_tiles(tiles)
        return carousel

    # Locker ----------------------------------------------------------------

    def test_every_visible_accessory_has_one_tile_in_its_slot_carousel(self):
        window = self.window({'crown'})
        view = window.wardrobe
        self.assertEqual(set(view.tiles), {item.id for item in visible_accessories({'crown'})})
        for item_id, tile in view.tiles.items():
            self.assertIsInstance(tile, AccessoryTile)
            # One native window per tile keeps the whole wardrobe cheap to build.
            self.assertEqual(tile.winfo_children(), [])
            carousel = view.carousels[ACCESSORY_BY_ID[item_id].slot]
            self.assertIs(tile.master, carousel.strip)
            self.assertEqual(bool(tile.winfo_ismapped()), item_id in carousel.visible_ids())
        for carousel in view.carousels.values():
            self.assertIsInstance(carousel.master.master, RoundedPanel)

    def test_clicking_worn_item_takes_it_off(self):
        view = self._view(unlocked={"crown"}, hat="crown")
        view.tiles["crown"].invoke()
        self.assertEqual(view.slots["hat"].get(), "none")
        self.on_change.assert_called_once()

    def test_clicking_unlocked_item_wears_it(self):
        view = self._view(unlocked={"crown", "beanie"}, hat="crown")
        view.tiles["beanie"].invoke()
        self.assertEqual(view.slots["hat"].get(), "beanie")

    def test_clicking_locked_item_changes_nothing(self):
        view = self._view(unlocked=set(), hat="none")
        view.tiles["crown"].invoke()
        self.assertEqual(view.slots["hat"].get(), "none")
        self.on_change.assert_not_called()

    def test_no_none_tiles_or_filters(self):
        view = self._view(unlocked=set())
        self.assertFalse(hasattr(view, "none_tiles"))
        self.assertFalse(hasattr(view, "filter_buttons"))
        self.assertFalse(hasattr(view, "tray_shelf"))

    def test_one_carousel_per_slot_with_five_per_page(self):
        view = self._view(unlocked=set())
        self.assertEqual(list(view.carousels), list(ACCESSORY_SLOTS))
        for slot, carousel in view.carousels.items():
            self.assertLessEqual(len(carousel.visible_ids()), ItemCarousel.PAGE_SIZE)
            self.assertEqual(carousel.indicator.get(), f"1 / {carousel.page_count}")
            self.assertEqual(str(carousel.prev_button.cget("state")), "disabled")

    def test_section_headings_name_each_slot(self):
        self.assertEqual(WardrobeView.SECTION_TITLES, {
            "hat": "HATS", "glasses": "GLASSES", "neck": "NECKWEAR", "body": "OUTFITS",
            "back": "BACK", "ears": "EARS"})
        view = self._view(unlocked=set())
        headings = [label.cget('text').replace('\u200a', '') for label in view.section_headings.values()]
        self.assertEqual(headings, ["HATS", "GLASSES", "NECKWEAR", "OUTFITS", "BACK", "EARS"])

    def test_paging_shows_the_next_five_and_dims_arrows_at_the_ends(self):
        view = self._view(unlocked=set())
        carousel = view.carousels["hat"]
        hats = [item.id for item in visible_accessories(set()) if item.slot == "hat"]
        last = (len(hats) - 1) // 5
        self.assertGreaterEqual(last, 2)  # enough hats for a middle page
        self.assertEqual(carousel.page_count, last + 1)
        self.assertEqual(carousel.visible_ids(), tuple(hats[:5]))
        self.assertEqual(str(carousel.next_button.cget("state")), "normal")
        carousel.next_page()
        self.assertEqual(carousel.page, 1)
        self.assertEqual(carousel.visible_ids(), tuple(hats[5:10]))
        self.assertEqual(carousel.indicator.get(), f"2 / {last + 1}")
        self.assertEqual(str(carousel.next_button.cget("state")), "normal")
        self.assertEqual(str(carousel.prev_button.cget("state")), "normal")
        while carousel.page < last:
            carousel.next_page()
        self.assertEqual(carousel.visible_ids(), tuple(hats[last * 5:]))
        self.assertEqual(carousel.indicator.get(), f"{last + 1} / {last + 1}")
        self.assertEqual(str(carousel.next_button.cget("state")), "disabled")
        carousel.next_page()
        self.assertEqual(carousel.page, last)
        while carousel.page > 1:
            carousel.previous_page()
        carousel.prev_button.invoke()
        self.assertEqual(carousel.page, 0)
        carousel.previous_page()
        self.assertEqual(carousel.page, 0)

    def test_paging_keeps_outfit_and_worn_mark(self):
        view = self._view(unlocked={"crown"}, hat="crown")
        carousel = view.carousels["hat"]
        while carousel.page < carousel.page_count - 1: carousel.next_page()
        while carousel.page > 0: carousel.previous_page()
        self.assertEqual(view.slots["hat"].get(), "crown")
        self.assertEqual(view.tiles["crown"].state, "equipped")

    def test_arrows_are_drawn_glyph_links_that_dim_at_the_ends(self):
        # A plain tk.Button draws a grey native bezel on macOS Aqua.
        from ui_surfaces import RoundedAction
        from wardrobe_view import ARROW_OFF
        carousel = self._carousel_with(n_items=7)
        carousel.pack()
        self.root.update()
        prev, nxt = carousel.prev_button, carousel.next_button
        for button in (prev, nxt):
            self.assertIsInstance(button, RoundedAction)
            self.assertEqual(button.cget('accessible_role'), 'button')
            self.assertGreaterEqual(button.winfo_width(), 24)
        self.assertEqual(prev.cget('accessible_name'), 'Previous page')
        self.assertEqual(nxt.cget('accessible_name'), 'Next page')

        def glyph_colour(button):
            (text,) = [item for item in button.find_all() if button.type(item) == 'text']
            return button.itemcget(text, 'fill')

        self.assertEqual(str(prev.cget('state')), 'disabled')
        self.assertEqual(glyph_colour(prev), ARROW_OFF)
        self.assertEqual(str(nxt.cget('state')), 'normal')
        self.assertNotEqual(glyph_colour(nxt), ARROW_OFF)
        nxt.invoke()
        self.assertEqual(carousel.page, 1)
        self.assertEqual(glyph_colour(nxt), ARROW_OFF)
        self.assertNotEqual(glyph_colour(prev), ARROW_OFF)
        # A disabled arrow does nothing.
        nxt.invoke()
        self.assertEqual(carousel.page, 1)

    def test_short_slot_has_single_page(self):
        carousel = self._carousel_with(n_items=3)
        self.assertEqual(carousel.indicator.get(), "1 / 1")
        self.assertEqual(str(carousel.next_button.cget("state")), "disabled")
        self.assertEqual(carousel.visible_ids(), ('item-0', 'item-1', 'item-2'))

    def test_tiles_use_item_only_art(self):
        with patch("wardrobe_view.item_art", wraps=item_art) as spy:
            self._view(unlocked=set())
        self.assertTrue(spy.called)
        self.assertEqual(spy.call_args.args[2], AccessoryTile.THUMBNAIL)

    def test_revealing_or_hiding_secrets_keeps_the_page_in_range(self):
        secrets = {'sunflower-clip', 'shooting-star-clip'}
        view = self._view(unlocked=secrets)
        carousel = view.carousels["ears"]
        self.assertEqual(carousel.page_count, 2)
        carousel.next_page()
        self.assertEqual(carousel.visible_ids(), ('sunflower-clip', 'shooting-star-clip'))
        view.update_unlocks(set())
        self.assertEqual((carousel.page, carousel.page_count), (0, 1))
        self.assertEqual(carousel.indicator.get(), "1 / 1")
        self.assertEqual(carousel.visible_ids(),
                         ('ribbon-clip', 'headphones', 'leaf-sprout', 'daisy-clip', 'holly-sprig'))

    def test_a_new_item_past_page_one_is_paged_into_view(self):
        view = self._view(unlocked=set())
        hats = view.carousels['hat']
        self.assertEqual(hats.page, 0)
        view.update_unlocks({'laurel-wreath'}, (ACCESSORY_BY_ID['laurel-wreath'],))
        self.assertEqual(hats.page, 1)
        self.assertIn('laurel-wreath', hats.visible_ids())
        self.assertEqual(hats.indicator.get(), f'2 / {hats.page_count}')
        # A revealed secret lands on its slot's last page and is shown there.
        neck = view.carousels['neck']
        view.update_unlocks({'laurel-wreath', 'sunrise-scarf'}, (ACCESSORY_BY_ID['sunrise-scarf'],))
        self.assertIn('sunrise-scarf', neck.visible_ids())
        self.assertEqual(neck.page, neck.page_count - 1)
        # Carousels without anything new stay where they were.
        self.assertEqual(hats.page, 1)
        self.assertEqual(view.carousels['glasses'].page, 0)

    def test_the_worn_item_past_page_one_is_shown_when_the_wardrobe_builds(self):
        view = self._view(unlocked={'laurel-wreath'}, hat='laurel-wreath')
        hats = view.carousels['hat']
        self.assertEqual(hats.page, 1)
        self.assertIn('laurel-wreath', hats.visible_ids())
        self.assertEqual(view.carousels['glasses'].page, 0)

    def test_new_unlocks_waiting_at_build_are_shown_in_the_settings_window(self):
        window = SettingsWindow(
            self.root, AppSettings(cat_style='white'), self.saved.append,
            str(ASSETS / 'cat-type.png'), unlocked_accessories={'laurel-wreath'},
            newly_unlocked=(ACCESSORY_BY_ID['laurel-wreath'],),
            usage_metrics=UsageMetrics(total_keystrokes=640),
        )
        self.addCleanup(window.close)
        window.show_page('Wardrobe')
        window.window.update()
        self.assertIn('laurel-wreath', window.wardrobe.carousels['hat'].visible_ids())

    def test_page_count_grows_when_a_secret_is_revealed(self):
        view = self._view(unlocked=set())
        ears = view.carousels['ears']
        self.assertEqual(ears.page_count, 1)
        view.update_unlocks({'sunflower-clip', 'shooting-star-clip'})
        self.assertEqual(ears.page_count, 2)
        self.assertEqual(ears.indicator.get(), '1 / 2')
        self.assertEqual(str(ears.next_button.cget('state')), 'normal')

    def test_focus_item_pages_its_carousel_to_the_item(self):
        window = self.window()
        tile = window.wardrobe.focus_item('laurel-wreath')
        window.window.update()
        self.assertEqual(window.wardrobe.carousels['hat'].page, 1)
        self.assertTrue(tile.winfo_ismapped())
        self.assertIs(window.window.focus_get(), tile)

    def test_arrow_keys_move_between_tiles_and_pages(self):
        window = self.window()
        view = window.wardrobe
        carousel = view.carousels['hat']
        view.focus_item('chef-hat')
        window.window.update()
        view.tiles['chef-hat'].event_generate('<Right>')
        window.window.update()
        self.assertEqual(carousel.page, 1)
        self.assertIs(window.window.focus_get(), view.tiles['wizard-hat'])
        view.tiles['wizard-hat'].event_generate('<Left>')
        window.window.update()
        self.assertEqual(carousel.page, 0)
        self.assertIs(window.window.focus_get(), view.tiles['chef-hat'])
        view.tiles['wizard-hat'].event_generate('<Return>')
        self.assertEqual(window.hat.get(), 'none')

    def test_tiles_show_worn_unlocked_and_locked_states(self):
        window = self.window({'round-glasses', 'crown'}, glasses='round-glasses')
        view = window.wardrobe
        window.window.update()
        worn = view.tiles['round-glasses']
        self.assertEqual(worn.status, 'Equipped')
        # Art plus a one-line name; the marks say worn or locked.
        shows_name(self, worn, 'Round glasses')
        self.assertTrue(worn.find_withtag('check'))
        self.assertEqual(view.tiles['crown'].status, 'Unlocked')
        shows_name(self, view.tiles['crown'], 'Crown')
        self.assertFalse(view.tiles['crown'].find_withtag('check') or view.tiles['crown'].find_withtag('lock'))
        locked = view.tiles['bell-collar']
        self.assertEqual(locked.status, 'Locked')
        self.assertTrue(locked.find_withtag('lock'))
        self.assertIsNotNone(locked._faded)
        self.assertEqual(view.tiles['ribbon-clip'].progress, (250, 250))
        self.assertEqual(view.tiles['bow-tie'].progress, (640, 5000))
        self.assertEqual(view.tiles['crown'].cget('accessible_name'), 'Crown, Unlocked')
        self.assertEqual(view.tiles['crown'].cget('accessible_role'), 'button')
        for tile in view.tiles.values():
            if tile.winfo_ismapped():
                self.assert_drawing_inside(tile)

    def test_tooltips_name_the_item_then_say_what_a_click_does_or_what_unlocks_it(self):
        window = self.window({'crown'}, hat='crown')
        view = window.wardrobe

        def tip(item_id):
            return f"{ACCESSORY_BY_ID[item_id].name}\n"

        self.assertEqual(view.tiles['crown'].tooltip_text, tip('crown') + 'Click to take off')
        view.update_unlocks({'crown', 'beanie'})
        self.assertEqual(view.tiles['beanie'].tooltip_text, tip('beanie') + 'Click to wear')
        self.assertEqual(view.tiles['bow-tie'].tooltip_text,
                         tip('bow-tie') + '5,000 keystrokes \u00b7 640 / 5,000')
        self.assertEqual(view.tiles['daisy-clip'].tooltip_text,
                         tip('daisy-clip') + 'Type on 3 different days \u00b7 0 / 3')
        # Tiles cut long names short; the tooltip gives the whole name.
        self.assertEqual(tile_tooltip(ACCESSORY_BY_ID['aviator-goggles'], 'unlocked', None),
                         'Aviator goggles\nClick to wear')
        self.assertEqual(tile_tooltip(ACCESSORY_BY_ID['beta-bandana'], 'unlocked', None),
                         tip('beta-bandana') + 'Click to wear')

    def test_tooltip_shows_on_hover_and_follows_live_progress(self):
        window = self.window()
        tile = window.wardrobe.tiles['bow-tie']
        tile.show_tooltip()
        self.assertIsNotNone(tile.popup)
        name = ACCESSORY_BY_ID['bow-tie'].name
        self.assertEqual(tile.popup_label.cget('text'), f'{name}\n5,000 keystrokes \u00b7 640 / 5,000')
        window.update_usage_metrics(UsageMetrics(total_keystrokes=4000))
        self.assertEqual(tile.popup_label.cget('text'), f'{name}\n5,000 keystrokes \u00b7 4,000 / 5,000')
        tile.event_generate('<Leave>')
        self.assertIsNone(tile.popup)

    def test_long_names_stay_on_one_line_inside_the_tile(self):
        window = self.window()
        view = window.wardrobe
        view.focus_item('aviator-goggles')
        window.window.update()
        for tile in view.tiles.values():
            if tile.winfo_ismapped():
                self.assert_drawing_inside(tile)
                (name,) = drawn_text(tile)
                self.assertTrue(name == tile.name or name.endswith('\u2026'), name)
                self.assertLessEqual(tile.winfo_height(), 70)

    def test_locked_meters_follow_live_metrics_while_wardrobe_is_open(self):
        window = self.window()
        window.update_usage_metrics(UsageMetrics(total_keystrokes=4000))
        self.assertEqual(window.wardrobe.tiles['bow-tie'].progress, (4000, 5000))

    def test_high_scaling_tiles_and_arrows_keep_all_copy_inside(self):
        original_scaling = self.root.tk.call('tk', 'scaling')
        self.root.tk.call('tk', 'scaling', 2.5)
        self.addCleanup(lambda: self.root.tk.call('tk', 'scaling', original_scaling))
        window = self.window({'round-glasses'}, glasses='round-glasses')
        window.window.minsize(1, 1)
        view = window.wardrobe
        view.update_unlocks({'round-glasses', 'angel-wings'}, (ACCESSORY_BY_ID['angel-wings'],))
        for geometry in ('640x600', '920x800'):
            window.window.geometry(geometry)
            window.window.update()
            for slot, carousel in view.carousels.items():
                panel = carousel.master.master
                for widget in (carousel.prev_button, carousel.next_button,
                               *(view.tiles[item_id] for item_id in carousel.visible_ids())):
                    self.assertTrue(widget.winfo_ismapped())
                    self.assertLessEqual(widget.winfo_rootx() + widget.winfo_width(),
                                         panel.winfo_rootx() + panel.winfo_width())
                for item_id in carousel.visible_ids():
                    self.assert_drawing_inside(view.tiles[item_id])

    def test_new_mark_is_drawn_until_the_reward_is_worn(self):
        window = self.window()
        view = window.wardrobe
        self.assertFalse(any(tile.is_new for tile in view.tiles.values()))
        view.update_unlocks({'round-glasses'}, (ACCESSORY_BY_ID['round-glasses'],))
        window.window.update()
        tile = view.tiles['round-glasses']
        self.assertTrue(tile.is_new)
        self.assertTrue(tile.find_withtag('new'))
        self.assertEqual(tile.cget('accessible_name'), 'Round glasses, Unlocked, New')
        tile.invoke()
        window.window.update()
        self.assertFalse(tile.is_new)
        self.assertFalse(tile.find_withtag('new'))
        self.assertEqual(window.glasses.get(), 'round-glasses')

    def test_mix_it_up_chooses_only_unlocked_and_clears_new_badges(self):
        window = self.window({'crown', 'round-glasses'})
        view = window.wardrobe
        view.update_unlocks({'crown', 'round-glasses', 'angel-wings'}, (ACCESSORY_BY_ID['angel-wings'],))
        view.mix_it_up()
        self.assertIn(window.hat.get(), {'none', 'crown'})
        self.assertIn(window.glasses.get(), {'none', 'round-glasses'})
        self.assertEqual(window.neck.get(), 'none')
        self.assertEqual(window.back.get(), 'angel-wings')
        self.assertNotIn('angel-wings', view._new_ids)
        self.assertEqual(view.tiles['angel-wings'].status, 'Equipped')

    def test_hiding_secrets_again_removes_their_tiles_and_focus_still_works(self):
        window = self.window({'angel-wings', 'beta-bandana'})
        view = window.wardrobe
        self.assertIn('angel-wings', view.tiles)
        old = view.tiles['angel-wings']
        view.update_unlocks(set())
        self.assertNotIn('angel-wings', view.tiles)
        self.assertFalse(old.winfo_exists())
        tile = view.focus_item('round-glasses')
        window.window.update()
        self.assertIs(window.window.focus_get(), tile)

    def test_secrets_and_their_items_are_absent_from_the_wardrobe_and_totals(self):
        self.assertIn('slots', inspect.signature(WardrobeView).parameters)
        window = self.window()
        window.page_buttons['Metrics'].invoke()
        window.page_buttons['Wardrobe'].invoke()
        window.window.update()
        self.assertFalse(HIDDEN & window.wardrobe.tiles.keys())
        self.assertEqual(len(window.wardrobe.tiles), len(visible_accessories(set())))
        self.assertEqual(window.wardrobe.tiles['ribbon-clip'].status, 'Locked')

    def test_wardrobe_omits_repeated_purpose_copy(self):
        window = self.window()
        window.window.update()

        def texts(widget):
            values = []
            for child in widget.winfo_children():
                if isinstance(child, tk.Label):
                    values.append(str(child.cget('text')))
                elif isinstance(child, tk.Canvas):
                    values.extend(drawn_text(child))
                values.extend(texts(child))
            return values

        self.assertNotIn('One outfit for all cats.\nChanges save automatically.', texts(window.wardrobe))
        self.assertNotIn('Favorite spot', texts(window.wardrobe))

    # Try-on ----------------------------------------------------------------

    def test_hovering_a_tile_tries_it_on_the_stage_without_saving(self):
        window = self.window()
        view = window.wardrobe
        window.window.update()
        stage = window.rail_preview
        saved_image = stage.itemcget(window._rail_preview_image, 'image')
        tile = view.tiles['crown']
        tile.event_generate('<Enter>')
        window.window.update()
        self.assertIsNotNone(window._try_on_frame)
        self.assertEqual(stage.itemcget(window._rail_preview_image, 'image'), str(window._try_on_frame))
        # The preview holds while the saved outfit's loop keeps ticking.
        window._display_preview()
        self.assertEqual(stage.itemcget(window._rail_preview_image, 'image'), str(window._try_on_frame))
        self.assertEqual(window.hat.get(), 'none')
        self.assertEqual(self.saved, [])

        # Moving straight to the neighbour keeps the preview up between tiles.
        tile.event_generate('<Leave>')
        view.tiles['party-hat'].event_generate('<Enter>')
        window.window.update()
        view.tiles['party-hat'].event_generate('<Leave>')
        window.window.after(TRY_ON_RESTORE_MS * 3)
        window.window.update()
        self.assertIsNone(window._try_on_frame)
        self.assertNotEqual(stage.itemcget(window._rail_preview_image, 'image'), '')
        self.assertTrue(saved_image)

    def test_try_on_clears_when_leaving_the_page_or_equipping(self):
        window = self.window({'crown'})
        view = window.wardrobe
        view.tiles['crown'].event_generate('<Enter>')
        window.window.update()
        view.tiles['crown'].invoke()
        self.assertIsNone(window._try_on_frame)
        self.assertEqual(window.hat.get(), 'crown')
        view.tiles['party-hat'].event_generate('<Enter>')
        window.window.update()
        self.assertIsNotNone(window._try_on_frame)
        window.page_buttons['Metrics'].invoke()
        self.assertIsNone(window._try_on_frame)

    def test_failed_try_on_render_keeps_the_saved_outfit(self):
        import settings_window
        window = self.window()
        with patch.object(settings_window, 'load_frame', side_effect=tk.TclError('renderer unavailable')):
            window.wardrobe.tiles['crown'].event_generate('<Enter>')
            window.window.update()
        self.assertIsNone(window._try_on_frame)

    # Choosing --------------------------------------------------------------

    def test_locked_tiles_cannot_be_equipped_and_keep_the_wardrobe_open(self):
        window = self.window()
        wardrobe = window.wardrobe
        wardrobe.focus_item('round-glasses').invoke()
        window.window.update()
        self.assertEqual(window.glasses.get(), 'none')
        self.assertEqual(window.active_page.get(), 'Wardrobe')
        self.assertTrue(wardrobe.winfo_ismapped())
        self.assertEqual(self.saved, [])

    def test_live_secret_reveal_keeps_choices_and_autosaves_all_slots(self):
        window = self.window({'crown', 'round-glasses'})
        window.page_buttons['Metrics'].invoke()
        window.page_buttons['Wardrobe'].invoke()
        window.window.update()
        window.wardrobe.focus_item('crown').invoke()
        window.wardrobe.focus_item('round-glasses').invoke()
        new_ids = {'beta-bandana', 'angel-wings', 'sunflower-clip'}
        window.update_unlocks({'crown', 'round-glasses'} | new_ids,
                              tuple(ACCESSORY_BY_ID[item] for item in sorted(new_ids)))
        window.window.update()
        self.assertEqual((window.hat.get(), window.glasses.get()), ('crown', 'round-glasses'))
        self.assertEqual(len(window.wardrobe.tiles), len(visible_accessories(new_ids)))
        for item_id in new_ids:
            window.wardrobe.focus_item(item_id).invoke()
        plain = ImageTk.getimage(window._preview_frames['white']['idle']).tobytes()
        window.page_buttons['Metrics'].invoke()
        window.page_buttons['Wardrobe'].invoke()
        window.window.update()
        self.assertEqual(ImageTk.getimage(window._preview_frames['white']['idle']).tobytes(), plain)
        self.assertEqual(self.saved[-1].outfit(), {'hat': 'crown', 'glasses': 'round-glasses',
                                               'neck': 'beta-bandana', 'body': 'none',
                                               'back': 'angel-wings', 'ears': 'sunflower-clip'})

    def test_taking_off_one_item_keeps_other_slots_when_closed(self):
        window = self.window({'beta-bandana', 'angel-wings', 'sunflower-clip'},
                             neck='beta-bandana', back='angel-wings', ears='sunflower-clip')
        window.wardrobe.focus_item('beta-bandana').invoke()
        self.assertEqual((window.neck.get(), window.back.get(), window.ears.get()),
                         ('none', 'angel-wings', 'sunflower-clip'))
        self.assertEqual(window.wardrobe.tiles['beta-bandana'].status, 'Unlocked')
        window.close()
        self.assertEqual((self.saved[-1].neck, self.saved[-1].back, self.saved[-1].ears),
                         ('none', 'angel-wings', 'sunflower-clip'))

    def test_shared_outfit_updates_real_preview_and_is_saved(self):
        window = self.window({'round-glasses', 'crown'})
        plain = ImageTk.getimage(window._preview_frames['white']['idle']).tobytes()
        window.wardrobe.focus_item('round-glasses').invoke()
        window.wardrobe.focus_item('crown').invoke()
        window.page_buttons['Metrics'].invoke()
        window.page_buttons['Wardrobe'].invoke()
        window.window.update_idletasks()
        dressed = ImageTk.getimage(window._preview_frames['white']['idle']).tobytes()
        self.assertNotEqual(plain, dressed)
        self.assertEqual((window.hat.get(), window.glasses.get()), ('crown', 'round-glasses'))
        self.assertEqual((self.saved[-1].hat, self.saved[-1].glasses), ('crown', 'round-glasses'))

    def test_live_unlock_enables_reward_without_equipping_or_reopening(self):
        window = self.window()
        window.page_buttons['Metrics'].invoke()
        window.update_usage_metrics(UsageMetrics(total_keystrokes=1000))
        window.update_unlocks({'round-glasses'}, (ACCESSORY_BY_ID['round-glasses'],))
        self.assertEqual(window.wardrobe.tiles['round-glasses'].status, 'Unlocked')
        self.assertEqual(window.glasses.get(), 'none')
        window.page_buttons['Wardrobe'].invoke()
        window.wardrobe.focus_item('round-glasses').invoke()
        self.assertEqual(window.glasses.get(), 'round-glasses')

    def test_locked_saved_or_programmatic_selection_is_not_saved(self):
        window = self.window(hat='crown')
        self.assertEqual(window.hat.get(), 'none')
        window.glasses.set('sunglasses')
        self.assertEqual(self.saved, [])

    def test_wardrobe_fits_narrow_width_and_switches_pages(self):
        window = self.window()
        window.page_buttons['Metrics'].invoke()
        window.page_buttons['Wardrobe'].invoke()
        window.window.update()
        window.window.minsize(1, 1)
        window.window.geometry('620x500')
        window.window.update()
        # The pinned rail sits beside the scroll canvas; measure the area the
        # rail and page share, as when the rail scrolled with the page.
        rail = window.page_switcher
        shared_width = window.scroll_canvas.winfo_width() + (
            window.scroll_canvas.winfo_rootx() - rail.winfo_rootx())
        self.assertLessEqual(window.wardrobe.winfo_reqwidth(), shared_width)
        for page in ('Metrics', 'Settings', 'Wardrobe'):
            window.page_buttons[page].invoke()
            window.window.update()
            self.assertEqual(bool(window.wardrobe.winfo_ismapped()), page == 'Wardrobe')
            last_tab = window.page_buttons['Wardrobe']
            self.assertLessEqual(last_tab.winfo_rootx() + last_tab.winfo_width(),
                                 window.scroll_canvas.winfo_rootx() + window.scroll_canvas.winfo_width())

    def test_wardrobe_fits_720x600_without_scrolling(self):
        window = self.window({'crown', 'round-glasses'}, hat='crown')
        window.window.geometry('720x600')
        for _ in range(6):
            window.window.update()
        self.assertEqual((window.window.winfo_width(), window.window.winfo_height()), (720, 600))
        self.assertLessEqual(window.scroll_content.winfo_reqheight(), window.scroll_canvas.winfo_height())
        self.assertFalse(window.scrollbar.winfo_ismapped())
        for carousel in window.wardrobe.carousels.values():
            self.assertTrue(carousel.winfo_ismapped())


if __name__ == '__main__':
    unittest.main()
