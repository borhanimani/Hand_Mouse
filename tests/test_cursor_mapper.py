# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
import unittest

from handmouse.config import Config
from handmouse.cursor_controller import CursorController
from handmouse.cursor_mapper import CursorMapper
from handmouse.cursor_watchdog import CursorWatchdog
from handmouse.domain import CursorMode
from handmouse.errors import ConfigError
from handmouse.filters import DeadZone, OneEuroFilter, ScalarSmoother
from tests.helpers import make_pose, shifted

# A mapper that passes values straight through, so geometry can be checked exactly.
PLAIN = dict(active_margin=0.0, edge_gain=1.0, palm_smoothing=1.0,
             cursor_min_cutoff_near=1000.0, cursor_min_cutoff_far=1000.0, cursor_beta=0.0,
             steady_radius=0.0)


def mapper(**overrides):
    return CursorMapper(1000, 500, Config(**{**PLAIN, "reach_palms": 2.0, **overrides}))


class RegionTests(unittest.TestCase):
    def test_anchor_spot_maps_to_the_screen_centre(self):
        m = mapper()
        x, y = m.update(make_pose(palm=0.2), 0.0)
        self.assertAlmostEqual(x, 499.5)
        self.assertAlmostEqual(y, 249.5)

    def test_region_shrinks_when_the_hand_is_farther(self):
        near, far = mapper(), mapper()
        near.update(make_pose(palm=0.2), 0.0)
        far.update(make_pose(palm=0.1), 0.0)
        width = lambda r: r.right - r.left
        self.assertAlmostEqual(width(far.region), width(near.region) / 2)

    def test_far_hand_needs_the_same_hand_travel_in_palm_sizes(self):
        # Moving the hand by one palm width moves the cursor equally, near or far.
        results = []
        for palm in (0.2, 0.1):
            m = mapper()
            pose = make_pose(palm=palm)
            m.update(pose, 0.0)
            results.append(m.update(shifted(pose, dx=palm), 1.0)[0])
        self.assertAlmostEqual(results[0], results[1], places=3)

    def test_reaching_the_region_edge_reaches_the_screen_edge(self):
        m = mapper()
        pose = make_pose(palm=0.2)
        m.update(pose, 0.0)
        self.assertAlmostEqual(m.update(shifted(pose, dx=0.2), 1.0)[0], 999.0, delta=0.5)  # half the region width

    def test_edge_gain_reaches_the_edge_early(self):
        m = mapper(edge_gain=2.0)
        pose = make_pose(palm=0.2)
        m.update(pose, 0.0)
        self.assertAlmostEqual(m.update(shifted(pose, dx=0.1), 1.0)[0], 999.0, delta=0.5)

    def test_region_stays_inside_the_image_even_for_a_hand_near_the_edge(self):
        m = mapper(active_margin=0.05)
        m.update(shifted(make_pose(palm=0.2), dx=0.38), 0.0)  # hand almost at the right edge
        r = m.region
        self.assertGreaterEqual(r.left, 0.05 - 1e-9)
        self.assertLessEqual(r.right, 0.95 + 1e-9)

    def test_region_never_exceeds_the_image_for_a_very_close_hand(self):
        m = mapper(active_margin=0.1, reach_palms=50.0)
        m.update(make_pose(palm=0.3), 0.0)
        r = m.region
        self.assertGreaterEqual(r.left, 0.1 - 1e-9)
        self.assertLessEqual(r.right, 0.9 + 1e-9)
        self.assertLessEqual(r.bottom, 0.9 + 1e-9)

    def test_a_resting_hand_does_not_move_the_cursor(self):
        m = mapper(steady_radius=0.01)  # 10 px on a 1000 px wide screen
        pose = make_pose(palm=0.2)
        start = m.update(pose, 0.0)
        for i, dx in enumerate((0.002, -0.002, 0.001, -0.001), start=1):  # 2 px of tremor
            self.assertEqual(m.update(shifted(pose, dx=dx), i * 0.03), start)

    def test_a_real_movement_still_gets_through_and_stays_within_the_dead_zone_radius(self):
        m = mapper(steady_radius=0.01)
        pose = make_pose(palm=0.22)  # a near hand: the dead zone is exactly its base size
        m.update(pose, 0.0)
        x, _ = m.update(shifted(pose, dx=0.1), 1.0)  # 0.1 of a 0.44 wide region = 227.3 px of hand movement
        self.assertAlmostEqual(x, 499.5 + 0.1 / 0.44 * 1000 - 10.0, delta=0.6)

    def test_far_hand_gets_a_bigger_dead_zone(self):
        # The same 6 px of cursor movement is real movement for a near hand (dead zone 4 px)
        # but is still ignored for a far hand (dead zone 8 px).
        results = {}
        for name, palm in (("near", 0.22), ("far", 0.05)):
            m = mapper(steady_radius=0.004)
            pose = make_pose(palm=palm)
            start = m.update(pose, 0.0)
            dx = 6 * 2 * palm / 1000  # image units that equal 6 px with reach_palms = 2
            results[name] = m.update(shifted(pose, dx=dx), 1.0)[0] - start[0]
        self.assertGreater(results["near"], 1.0)
        self.assertEqual(results["far"], 0.0)

    def test_anchor_lifecycle(self):
        m = mapper()
        self.assertFalse(m.has_anchor)
        m.update(make_pose(), 0.0)
        self.assertTrue(m.has_anchor)
        m.reset()
        self.assertTrue(m.has_anchor)  # smoothing state is forgotten, the anchor is not
        m.clear_anchor()
        self.assertFalse(m.has_anchor)
        self.assertIsNone(m.region)


class DeadZoneTests(unittest.TestCase):
    def test_holds_inside_the_circle_and_leashes_outside(self):
        z = DeadZone()
        self.assertEqual(z.apply(100.0, 100.0, 10.0), (100.0, 100.0))
        self.assertEqual(z.apply(105.0, 100.0, 10.0), (100.0, 100.0))  # inside: still
        self.assertEqual(z.apply(130.0, 100.0, 10.0), (120.0, 100.0))  # outside: 10 px behind
        z.reset()
        self.assertEqual(z.apply(7.0, 8.0, 10.0), (7.0, 8.0))


class CursorControllerTests(unittest.TestCase):
    def setUp(self):
        self.ctl = CursorController(1000, 1000, decay_per_s=4.0)

    def test_first_update_starts_exactly_at_the_target(self):
        self.assertEqual(self.ctl.update((300.0, 200.0), CursorMode.FOLLOW, 0.03), (300, 200))

    def test_freeze_keeps_the_cursor_still(self):
        self.ctl.update((300.0, 200.0), CursorMode.FOLLOW, 0.03)
        self.assertEqual(self.ctl.update((400.0, 260.0), CursorMode.FREEZE, 0.03), (300, 200))

    def test_after_a_freeze_there_is_no_jump_and_the_cursor_then_realigns(self):
        self.ctl.update((300.0, 200.0), CursorMode.FOLLOW, 0.03)
        self.ctl.update((400.0, 200.0), CursorMode.FREEZE, 0.03)
        first = self.ctl.update((400.0, 200.0), CursorMode.FOLLOW, 0.0)
        self.assertEqual(first, (300, 200))  # no jump
        self.assertEqual(self.ctl.update((400.0, 200.0), CursorMode.FOLLOW, 10.0), (400, 200))  # realigned

    def test_drag_moves_like_the_hand_relative_to_where_it_started(self):
        self.ctl.update((300.0, 200.0), CursorMode.FOLLOW, 0.03)
        self.ctl.update((350.0, 200.0), CursorMode.FREEZE, 0.03)  # cursor frozen at 300
        self.assertEqual(self.ctl.update((450.0, 200.0), CursorMode.DRAG, 0.03), (400, 200))
        self.assertEqual(self.ctl.update((450.0, 200.0), CursorMode.DRAG, 10.0), (400, 200))  # offset does not fade

    def test_cursor_stays_on_the_screen(self):
        self.ctl.update((900.0, 500.0), CursorMode.FOLLOW, 0.03)
        self.ctl.update((900.0, 500.0), CursorMode.FREEZE, 0.03)
        self.assertEqual(self.ctl.update((1500.0, 500.0), CursorMode.DRAG, 0.03), (999, 500))

    def test_snap_to_and_reset(self):
        self.ctl.update((300.0, 200.0), CursorMode.FOLLOW, 0.03)
        self.ctl.snap_to(10, 20)
        self.assertEqual(self.ctl.update((300.0, 200.0), CursorMode.FREEZE, 0.03), (10, 20))
        self.ctl.reset()
        self.assertEqual(self.ctl.update((5.0, 6.0), CursorMode.FOLLOW, 0.03), (5, 6))


class FilterTests(unittest.TestCase):
    def test_scalar_smoother_moves_part_of_the_way(self):
        s = ScalarSmoother(0.5)
        s.apply(0.0)
        self.assertAlmostEqual(s.apply(1.0), 0.5)

    def test_one_euro_first_sample_and_steady_signal_pass_through(self):
        f = OneEuroFilter(beta=0.0)
        self.assertEqual(f.apply(5.0, 0.0, 1.0), 5.0)
        self.assertAlmostEqual(f.apply(5.0, 0.1, 1.0), 5.0)

    def test_one_euro_follows_fast_moves_more_closely_with_a_higher_beta(self):
        slow, fast = OneEuroFilter(beta=0.0), OneEuroFilter(beta=50.0)
        for f in (slow, fast):
            f.apply(0.0, 0.0, 1.0)
        a, b = slow.apply(1.0, 0.033, 1.0), fast.apply(1.0, 0.033, 1.0)
        self.assertLess(a, b)
        self.assertLess(b, 1.0 + 1e-9)


class WatchdogTests(unittest.TestCase):
    def test_reports_blocked_only_after_the_cursor_refuses_to_follow_for_a_while(self):
        w = CursorWatchdog(tolerance_px=40, blocked_after_s=1.0)
        self.assertFalse(w.update((500, 500), (500, 500), 0.0))
        self.assertFalse(w.update((500, 500), (100, 100), 1.0))
        self.assertTrue(w.update((500, 500), (100, 100), 2.5))
        self.assertFalse(w.update((500, 500), (505, 498), 3.0))  # recovered


class ConfigTests(unittest.TestCase):
    def test_defaults_are_valid(self):
        Config()

    def test_bad_values_are_rejected(self):
        for kwargs in (
            {"active_margin": 0.5},
            {"reach_palms": 0},
            {"edge_gain": 0.9},
            {"pinch_close_ratio": 0.5, "pinch_open_ratio": 0.4},
            {"cursor_hold_ratio": 0.3},
            {"camera_index": -1},
            {"max_hands": 0},
            {"steady_radius": 0.2},
            {"steady_far_gain": -1},
            {"model_complexity": 2},
            {"ratio_smoothing": 0},
            {"drag_threshold_palms": 0},
            {"preview_width": 10},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ConfigError):
                Config(**kwargs)


if __name__ == "__main__":
    unittest.main()
