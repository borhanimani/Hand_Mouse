# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
import unittest

from handmouse.config import Config
from handmouse.errors import ConfigError
from handmouse.pointer_overlay import to_logical_coords
from handmouse.pointer_style import PointerStyler, gradient_color
from tests.helpers import make_pose


class PointerStyleTests(unittest.TestCase):
    def setUp(self):
        self.config = Config(pointer_style_smoothing=1.0)  # no smoothing: exact values
        self.styler = PointerStyler(self.config)

    def test_close_hand_gives_smallest_pointer_and_first_colour(self):
        style = self.styler.style_for(make_pose(palm=self.config.near_palm_size))
        self.assertEqual(style.diameter, self.config.pointer_min_diameter)
        self.assertEqual(style.color, self.config.pointer_colors[0])
        self.assertAlmostEqual(style.distance, 0.0)

    def test_far_hand_gives_largest_pointer_and_last_colour(self):
        style = self.styler.style_for(make_pose(palm=0.02))  # beyond "far": clamped
        self.assertEqual(style.diameter, self.config.pointer_max_diameter)
        self.assertEqual(style.color, self.config.pointer_colors[-1])
        self.assertAlmostEqual(style.distance, 1.0)

    def test_pointer_size_caps_at_mid_gradient_while_colour_keeps_changing(self):
        middle_palm = (self.config.near_palm_size + self.config.far_palm_size) / 2
        middle = self.styler.style_for(make_pose(palm=middle_palm))
        far = self.styler.style_for(make_pose(palm=0.02))
        self.assertEqual(middle.diameter, self.config.pointer_max_diameter)
        self.assertEqual(far.diameter, self.config.pointer_max_diameter)
        self.assertEqual(middle.color, self.config.pointer_colors[1])
        self.assertEqual(far.color, self.config.pointer_colors[-1])

    def test_pointer_grows_as_hand_moves_away(self):
        sizes = [PointerStyler(self.config).style_for(make_pose(palm=p)).diameter for p in (0.20, 0.15, 0.10, 0.06)]
        self.assertEqual(sizes, sorted(sizes))
        self.assertLess(sizes[0], sizes[-1])

    def test_middle_distance_uses_middle_colour(self):
        mid_palm = (self.config.near_palm_size + self.config.far_palm_size) / 2
        self.assertEqual(self.styler.style_for(make_pose(palm=mid_palm)).color, self.config.pointer_colors[1])

    def test_smoothing_moves_part_of_the_way_and_reset_forgets(self):
        styler = PointerStyler(Config(pointer_style_smoothing=0.5))
        styler.style_for(make_pose(palm=0.22))  # distance 0.0
        self.assertAlmostEqual(styler.style_for(make_pose(palm=0.05)).distance, 0.5)
        styler.reset()
        self.assertAlmostEqual(styler.style_for(make_pose(palm=0.05)).distance, 1.0)

    def test_gradient_endpoints(self):
        stops = ((0, 0, 0), (100, 100, 100), (200, 200, 200))
        self.assertEqual(gradient_color(stops, 0.0), (0, 0, 0))
        self.assertEqual(gradient_color(stops, 0.25), (50, 50, 50))
        self.assertEqual(gradient_color(stops, 1.0), (200, 200, 200))

    def test_invalid_pointer_config_is_rejected(self):
        for kwargs in ({"pointer_min_diameter": 200}, {"far_palm_size": 0.3}, {"pointer_colors": ((1, 2, 3),)},
                       {"pointer_colors": ((0, 0, 300), (0, 0, 0))}, {"pointer_style_smoothing": 0}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ConfigError):
                Config(**kwargs)


class CoordinateTests(unittest.TestCase):
    def test_scaled_display_divides_by_pixel_ratio(self):
        self.assertEqual(to_logical_coords(300, 150, 1.5, "win32"), (200, 100))

    def test_macos_is_unchanged(self):
        self.assertEqual(to_logical_coords(300, 150, 2.0, "darwin"), (300, 150))


if __name__ == "__main__":
    unittest.main()
