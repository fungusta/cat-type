import tkinter as tk
import unittest
from unittest.mock import patch

from PIL import Image, ImageColor, ImageTk

import ui_surfaces
from ui_surfaces import MOTION_FAST_MS, RoundedAction, Tween, render_soft_pill


class SoftPillTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.configure(background="#FFF9F3")
        self.addCleanup(self.root.destroy)

    def test_renders_widths_narrower_than_the_pill_margins(self):
        # Tk reports 1px widths during the first layout passes; the shared
        # renderer must not hand Pillow an inverted rectangle.
        for width in range(1, 20):
            for state in ({}, {"pressed": True}, {"focused": True}, {"disabled": True}):
                with self.subTest(width=width, state=state):
                    image = render_soft_pill(self.root, "#FFF9F3", width, 34, "#FFFFFF", **state)
                    self.assertEqual((image.width(), image.height()), (width, 34))

    def test_action_survives_a_one_pixel_layout_pass(self):
        action = RoundedAction(self.root, text="Progress →", command=lambda: None)
        action.pack()
        action.fit_width(1)
        self.root.update()
        self.assertGreaterEqual(action.winfo_reqwidth(), 1)

    def test_link_action_draws_only_its_text_and_underlines_on_hover(self):
        link = RoundedAction(self.root, text="Check for updates", command=lambda: None,
                             link=True, link_color="#AA5500")
        self.assertEqual([link.type(item) for item in link.find_all()], ["text"])
        self.assertFalse(link._link_face.cget("underline"))
        link._hovered = True
        link._draw()
        self.assertTrue(link._link_face.cget("underline"))
        self.assertEqual(link.itemcget(link.find_all()[0], "fill"), "#AA5500")

    def test_glyph_link_keeps_a_minimum_target_and_a_spoken_name(self):
        link = RoundedAction(self.root, text="‹", command=lambda: None, link=True,
                             min_width=28, accessible_name="Previous period")
        self.assertEqual(link.winfo_reqwidth(), 28)
        self.assertEqual(link.cget("text"), "‹")
        self.assertEqual(link.cget("accessible_name"), "Previous period")
        text = link.find_all()[0]
        self.assertEqual(link.coords(text)[0], 14)

    def test_link_action_wraps_inside_a_narrow_width(self):
        link = RoundedAction(self.root, text="Cat Type 9.9.9 is available.",
                             command=lambda: None, link=True)
        natural_height = link.winfo_reqheight()
        link.fit_width(40)
        self.assertEqual(link.winfo_reqwidth(), 40)
        self.assertGreater(link.winfo_reqheight(), natural_height)
        link.fit_width(1000)
        self.assertEqual(link.winfo_reqheight(), natural_height)


class ShelfFaceTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.addCleanup(self.root.destroy)

    def test_panel_outlines_only_its_own_focus_not_a_focused_child(self):
        panel = ui_surfaces.RoundedPanel(self.root, background="#FFF9F2", fill="#FFFFFF",
                                         border="#E8E1DA", takefocus=True)
        child = tk.Entry(panel.content)
        child.pack()
        panel.pack()
        outside = tk.Entry(self.root)
        outside.pack()
        self.root.deiconify()
        for target, outlined in ((panel, True), (outside, False), (child, False)):
            target.focus_force()
            self.root.update()
            self.assertIs(self.root.focus_get(), target)
            self.assertIs(panel._focused, outlined, target)

    def test_corner_slicing_matches_a_full_supersampled_face(self):
        from PIL import ImageChops
        panel = ui_surfaces.RoundedPanel(self.root, background="#FFF9F2",
                                         fill="#FFFFFF", border="#E8E1DA", radius=20)
        for focused in (False, True):
            panel._focused = focused
            for width, height in ((661, 704), (185, 437), (40, 30)):
                box = (2, 1, width - 2, height - 4)
                radius = min(20, max(1, min(box[2] - box[0], box[3] - box[1]) // 2))
                with self.subTest(focused=focused, size=(width, height)):
                    sliced = panel._render_face(width, height, box, radius)
                    full = panel._paint_face(width, height, box, radius)
                    self.assertIsNone(ImageChops.difference(sliced, full).getbbox())

    def test_tall_shelves_supersample_only_the_corners(self):
        panel = ui_surfaces.RoundedPanel(self.root, background="#FFF9F2",
                                         fill="#FFFFFF", border="#E8E1DA", radius=20)
        sizes = []
        original = panel._paint_face
        def record(width, height, box, radius):
            sizes.append((width, height))
            return original(width, height, box, radius)
        with patch.object(panel, "_paint_face", side_effect=record):
            panel._render_face(661, 2000, (2, 1, 659, 1996), 20)
        self.assertEqual(len(sizes), 1)
        self.assertLess(sizes[0][0] * sizes[0][1], 100 * 100)


class TweenTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.geometry("120x60+40+40")
        self.addCleanup(self.root.destroy)
        self.frames = []
        self.root.update()

    def test_mapped_widgets_ease_toward_the_target(self):
        with patch.object(ui_surfaces, "prefers_reduced_motion", return_value=False):
            tween = Tween(self.root, self.frames.append)
            tween.to(1.0)
            self.assertLess(tween.value, 1.0)
            self.root.after(MOTION_FAST_MS + 40)
            self.root.update()
        self.assertEqual(tween.value, 1.0)
        self.assertEqual(self.frames[-1], 1.0)

    def test_reduced_motion_jumps_straight_to_the_target(self):
        with patch.object(ui_surfaces, "prefers_reduced_motion", return_value=True):
            tween = Tween(self.root, self.frames.append)
            tween.to(1.0)
        self.assertEqual(self.frames, [1.0])

    def test_hover_on_a_disabled_action_stays_at_rest(self):
        action = RoundedAction(self.root, text="Next page", command=lambda: None,
                               state="disabled")
        action.pack()
        self.root.update()
        action.event_generate("<Enter>")
        self.root.after(MOTION_FAST_MS + 40)
        self.root.update()
        self.assertEqual(action._hover.value, 0.0)


class RewardMarkTests(unittest.TestCase):
    def test_progress_bar_fills_its_share_and_keeps_a_rounded_sliver(self):
        from ui_surfaces import BUTTON_ACCENT, PROGRESS_TRACK
        from PIL import ImageColor

        accent = ImageColor.getrgb(BUTTON_ACCENT)
        track = ImageColor.getrgb(PROGRESS_TRACK)
        half = ui_surfaces.progress_bar_image("#FFFFFF", 100, 8, 0.5)
        self.assertEqual(half.size, (100, 8))
        self.assertEqual(half.getpixel((25, 4)), accent)
        self.assertEqual(half.getpixel((75, 4)), track)
        empty = ui_surfaces.progress_bar_image("#FFFFFF", 100, 8, 0)
        self.assertEqual(empty.getpixel((4, 4)), track)
        # A tiny share still draws a full-height cap rather than a dot.
        sliver = ui_surfaces.progress_bar_image("#FFFFFF", 100, 8, 0.001)
        self.assertEqual(sliver.getpixel((4, 4)), accent)
        self.assertIs(half, ui_surfaces.progress_bar_image("#FFFFFF", 100, 8, 0.5))

    def test_status_marks_differ_and_blend_into_their_surface(self):
        check = ui_surfaces.status_mark_image("#FFF1B8", 20, "check")
        lock = ui_surfaces.status_mark_image("#FFF1B8", 20, "lock")
        self.assertEqual(check.size, (20, 20))
        self.assertNotEqual(check.tobytes(), lock.tobytes())
        self.assertEqual(check.getpixel((0, 0)), (255, 241, 184))

    def test_faded_art_is_grey_and_keeps_transparency(self):
        from PIL import Image

        art = Image.new("RGBA", (4, 4), (255, 0, 0, 0))
        art.putpixel((1, 1), (220, 40, 40, 255))
        faded = ui_surfaces.faded_art(art)
        red, green, blue, alpha = faded.getpixel((1, 1))
        self.assertEqual(red, green)
        self.assertEqual(green, blue)
        self.assertEqual(alpha, 255)
        self.assertEqual(faded.getpixel((0, 0))[3], 0)

    def test_navigation_icons_are_distinct_and_transparent(self):
        icons = {kind: ui_surfaces.nav_icon_image(kind, 20)
                 for kind in ("settings", "metrics", "wardrobe", "achievements")}
        self.assertEqual(len({image.tobytes() for image in icons.values()}), 4)
        for image in icons.values():
            self.assertEqual(image.size, (20, 20))
            self.assertEqual(image.getpixel((0, 19))[3], 0)

    def test_icon_choice_keeps_its_plain_label_and_variable(self):
        root = tk.Tk()
        self.addCleanup(root.destroy)
        rail = tk.Frame(root, background="#FFFFFF")
        selected = tk.StringVar(master=root, value="Metrics")
        label = tk.StringVar(master=root, value="Metrics")
        plain = ui_surfaces.RoundedChoice(rail, text="Metrics", variable=selected, value="Metrics")
        icon = ui_surfaces.RoundedChoice(rail, textvariable=label, variable=selected,
                                         value="Metrics", icon="metrics")
        self.assertEqual(icon.cget("text"), "Metrics")
        self.assertEqual(icon["text"], "Metrics")
        self.assertEqual(icon.cget("textvariable"), str(label))
        self.assertGreater(icon._size[0], plain._size[0])
        # The visible label follows the caller's variable.
        label.set("Metrics · New")
        self.assertEqual(icon.cget("text"), "Metrics · New")
        self.assertTrue(str(super(ui_surfaces.RoundedChoice, icon).cget("text")).endswith("Metrics · New"))

    def test_choice_never_enters_the_native_active_state(self):
        # Tk's class bindings switch a pressed or re-entered button to its
        # "active" state; on macOS that draws a dark bevel over the pill face.
        root = tk.Tk()
        self.addCleanup(root.destroy)
        rail = tk.Frame(root, background="#FFFFFF")
        rail.pack()
        chosen = []
        variable = tk.StringVar(master=root)
        choice = ui_surfaces.RoundedChoice(rail, text="Metrics", variable=variable, value="Metrics",
                                           indicatoron=False, command=lambda: chosen.append(1))
        choice.pack()
        root.update()
        choice.event_generate("<Enter>", x=5, y=5)
        choice.event_generate("<Button-1>", x=5, y=5)
        self.assertNotEqual(choice.cget("state"), "active")
        choice.event_generate("<Leave>", x=-5, y=-5)
        choice.event_generate("<Enter>", x=5, y=5)
        self.assertNotEqual(choice.cget("state"), "active")
        choice.event_generate("<ButtonRelease-1>", x=5, y=5)
        self.assertEqual(variable.get(), "Metrics")
        self.assertEqual(chosen, [1])

    def test_badge_sits_after_the_label_and_becomes_a_dot_when_compact(self):
        root = tk.Tk()
        self.addCleanup(root.destroy)
        rail = tk.Frame(root, background="#FFFFFF")
        rail.pack()
        selected = tk.StringVar(master=root, value="Settings")
        choice = ui_surfaces.RoundedChoice(rail, text="Achievements", variable=selected,
                                           value="Achievements", icon="achievements")
        choice.pack()
        root.update()
        plain_width = choice._size[0]
        choice.set_badge("NEW")
        self.assertEqual(choice.cget("text"), "Achievements")
        self.assertEqual(choice.cget("accessible_name"), "Achievements, new")
        badge = ui_surfaces.badge_image("NEW", choice._icon_size)
        self.assertGreaterEqual(choice._size[0], plain_width + badge.width)
        # The badge's orange shows on the face, right of the label's middle.
        face = choice._with_icon(Image.new("RGB", choice._size, "#FFFFFF"))
        orange = ImageColor.getrgb(ui_surfaces.UNREAD_DOT)
        row = face.height // 2
        columns = [x for x in range(face.width)
                   if max(abs(a - b) for a, b in zip(face.getpixel((x, row)), orange)) < 24]
        self.assertTrue(columns)
        self.assertGreater(min(columns), face.width // 2)
        choice.set_compact(True)
        self.assertEqual(choice.cget("text"), "Achievements")
        choice.set_compact(False)
        choice.set_badge("")
        self.assertEqual(choice._size[0], plain_width)

    def test_left_aligned_choice_starts_its_icon_and_label_at_the_padding(self):
        root = tk.Tk()
        self.addCleanup(root.destroy)
        rail = tk.Frame(root, background="#FFFFFF")
        selected = tk.StringVar(master=root, value="Settings")
        options = dict(text="Wardrobe", variable=selected, value="Wardrobe", icon="wardrobe",
                       padx=12, min_width=180)
        left = ui_surfaces.RoundedChoice(rail, align="left", **options)
        centred = ui_surfaces.RoundedChoice(rail, **options)
        nbsp = left._label_face.measure("\u00a0")
        # Tk centres the padded line, so it must start at the padding.
        start = (left._size[0] - left._label_face.measure(left._line())) // 2
        self.assertLessEqual(abs(start - (12 + 4)), nbsp)
        self.assertEqual(left.cget("text"), "Wardrobe")

        def icon_left(choice):
            face = choice._with_icon(Image.new("RGB", choice._size, "#FFFFFF"))
            return min(x for x in range(face.width) for y in range(face.height)
                       if face.getpixel((x, y)) != (255, 255, 255))

        self.assertLessEqual(abs(icon_left(left) - (12 + 4)), nbsp + left._label_face.measure(" "))
        self.assertGreater(icon_left(centred), icon_left(left) + 20)
        # Widening keeps the label at the padding.
        left.set_min_width(240)
        start = (240 - left._label_face.measure(left._line())) // 2
        self.assertLessEqual(abs(start - (12 + 4)), nbsp)

    def test_ghost_choice_shows_only_the_selected_fill_without_outline_or_shadow(self):
        root = tk.Tk()
        self.addCleanup(root.destroy)
        surface, accent = "#FFF9F3", "#F2D66B"
        rail = tk.Frame(root, background=surface)
        selected = tk.StringVar(master=root, value="Settings")
        choice = ui_surfaces.RoundedChoice(rail, text="Metrics", variable=selected, value="Metrics",
                                           variant="ghost", background=surface, selectcolor=accent,
                                           min_width=150)
        unselected_face, selected_face = (ImageTk.getimage(image).convert("RGB")
                                          for image in choice._images)
        # Unselected: nothing but the surface, so no pill outline at all.
        self.assertEqual(set(unselected_face.getdata()), {ImageColor.getrgb(surface)})
        # Selected: only surface, accent, and the antialiased blends between.
        low = [min(a, b) - 2 for a, b in zip(ImageColor.getrgb(surface), ImageColor.getrgb(accent))]
        high = [max(a, b) + 2 for a, b in zip(ImageColor.getrgb(surface), ImageColor.getrgb(accent))]
        for pixel in set(selected_face.getdata()):
            self.assertTrue(all(lo <= value <= hi for lo, value, hi in zip(low, pixel, high)), pixel)
        self.assertIn(ImageColor.getrgb(accent), set(selected_face.getdata()))

    def test_choices_wrap_into_rows_without_sharing_column_widths(self):
        root = tk.Tk()
        self.addCleanup(root.destroy)
        bar = tk.Frame(root, background="#FFFFFF")
        bar.pack(fill="x")
        variable = tk.StringVar(master=root)
        labels = ("All", "A much longer choice", "Mid", "Short")
        buttons = [ui_surfaces.RoundedChoice(bar, text=label, variable=variable, value=label,
                                             indicatoron=False) for label in labels]
        width = buttons[0]._size[0] + buttons[1]._size[0] + 6
        ui_surfaces.flow_choices(bar, buttons, width)
        root.update()
        rows = {}
        for button in buttons:
            rows.setdefault(button.winfo_y(), []).append(button)
            self.assertLessEqual(button.winfo_x() + button.winfo_reqwidth(), width + 1)
        self.assertGreater(len(rows), 1)
        # Each wrapped row starts flush left, whatever the row above holds.
        self.assertTrue(all(min(button.winfo_x() for button in row) == 0 for row in rows.values()))
        self.assertGreaterEqual(bar.winfo_reqheight(), max(rows) + buttons[0].winfo_reqheight())


if __name__ == "__main__":
    unittest.main()
