# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
import unittest

from handmouse.config import Config
from handmouse.domain import CursorMode, MouseAction as A
from handmouse.gesture import GestureRecognizer
from tests.helpers import make_pose, shifted


def recognizer(**overrides):
    return GestureRecognizer(Config(ratio_smoothing=1.0, **overrides))  # no smoothing: exact ratios


class ClickTests(unittest.TestCase):
    def setUp(self):
        self.rec = recognizer()

    def test_open_hand_does_nothing_and_cursor_follows(self):
        result = self.rec.update(make_pose(1.0, 1.0), 0.0)
        self.assertEqual((result.actions, result.cursor_mode, result.pressed), ((), CursorMode.FOLLOW, False))

    def test_index_thumb_pinch_presses_once_and_release_lets_go(self):
        self.assertEqual(self.rec.update(make_pose(0.1), 0.0).actions, (A.LEFT_DOWN,))
        held = self.rec.update(make_pose(0.1), 0.1)
        self.assertEqual((held.actions, held.pressed, held.cursor_mode), ((), True, CursorMode.FREEZE))
        self.assertEqual(self.rec.update(make_pose(1.0), 0.2).actions, (A.LEFT_UP,))

    def test_thumb_pinky_pinch_is_right_click(self):
        self.assertEqual(self.rec.update(make_pose(1.0, 0.1), 0.0).actions, (A.RIGHT_CLICK,))

    def test_cursor_freezes_while_the_pinch_is_closing(self):
        self.assertEqual(self.rec.update(make_pose(0.45), 0.0).cursor_mode, CursorMode.FREEZE)

    def test_hysteresis_keeps_the_press_between_thresholds(self):
        self.rec.update(make_pose(0.1), 0.0)
        self.assertEqual(self.rec.update(make_pose(0.3), 1.0).actions, ())  # between close and open: still held
        self.assertTrue(self.rec.update(make_pose(0.1), 2.0).pressed)

    def test_right_pinch_is_ignored_while_left_is_held(self):
        self.rec.update(make_pose(0.1), 0.0)
        self.assertEqual(self.rec.update(make_pose(0.1, 0.1), 1.0).actions, ())

    def test_closer_pinch_wins_when_both_close_at_once(self):
        self.assertEqual(self.rec.update(make_pose(0.2, 0.1), 0.0).actions, (A.RIGHT_CLICK,))

    def test_pinch_too_soon_after_the_previous_one_is_ignored(self):
        rec = recognizer(click_cooldown_s=0.5)
        rec.update(make_pose(0.1), 0.0)
        rec.update(make_pose(1.0), 0.1)
        self.assertEqual(rec.update(make_pose(0.1), 0.2).actions, ())
        self.assertEqual(rec.update(make_pose(1.0), 0.3).actions, ())  # nothing was pressed, nothing to release


class DoubleClickTests(unittest.TestCase):
    def setUp(self):
        self.rec = recognizer()

    def test_two_quick_pinches_at_the_same_spot_are_a_double_click(self):
        self.rec.update(make_pose(0.1), 0.0)
        self.rec.update(make_pose(1.0), 0.2)
        self.assertEqual(self.rec.update(make_pose(0.1), 0.5).actions, (A.LEFT_DOUBLE_CLICK,))
        self.assertEqual(self.rec.update(make_pose(1.0), 0.7).actions, ())  # no extra release

    def test_slow_second_pinch_is_a_normal_click(self):
        self.rec.update(make_pose(0.1), 0.0)
        self.rec.update(make_pose(1.0), 0.2)
        self.assertEqual(self.rec.update(make_pose(0.1), 2.0).actions, (A.LEFT_DOWN,))

    def test_second_pinch_far_away_is_a_normal_click(self):
        self.rec.update(make_pose(0.1), 0.0)
        self.rec.update(make_pose(1.0), 0.2)
        elsewhere = shifted(make_pose(0.1), dx=0.3)
        self.assertEqual(self.rec.update(elsewhere, 0.5).actions, (A.LEFT_DOWN,))

    def test_third_pinch_starts_fresh(self):
        for t, gap in ((0.0, 0.1), (0.2, 1.0), (0.4, 0.1), (0.6, 1.0)):
            self.rec.update(make_pose(gap), t)
        self.assertEqual(self.rec.update(make_pose(0.1), 0.8).actions, (A.LEFT_DOWN,))


class QuickDoubleClickTests(unittest.TestCase):
    def test_a_shallow_fast_double_pinch_still_counts(self):
        rec = recognizer()
        rec.update(make_pose(0.1), 0.0)
        self.assertEqual(rec.update(make_pose(0.35), 0.15).actions, (A.LEFT_UP,))  # opened only a little
        self.assertEqual(rec.update(make_pose(0.1), 0.3).actions, (A.LEFT_DOUBLE_CLICK,))

    def test_a_slower_double_pinch_up_to_a_second_apart_counts(self):
        rec = recognizer()
        rec.update(make_pose(0.1), 0.0)
        rec.update(make_pose(1.0), 0.4)
        self.assertEqual(rec.update(make_pose(0.1), 0.95).actions, (A.LEFT_DOUBLE_CLICK,))


class EarlyFreezeTests(unittest.TestCase):
    def test_fingers_coming_together_fast_freeze_the_cursor_before_they_touch(self):
        rec = recognizer()
        rec.update(make_pose(1.2), 0.0)
        closing = rec.update(make_pose(0.85), 0.03)  # a big, fast drop, but still above the hold ratio
        self.assertEqual(closing.cursor_mode, CursorMode.FREEZE)
        self.assertAlmostEqual(closing.closeness, 0.85)

    def test_slow_finger_movement_does_not_freeze_the_cursor(self):
        rec = recognizer()
        modes = [rec.update(make_pose(1.2 - 0.02 * i), i * 0.03).cursor_mode for i in range(8)]
        self.assertTrue(all(m is CursorMode.FOLLOW for m in modes))

    def test_the_freeze_ends_after_a_moment_if_no_pinch_follows(self):
        rec = recognizer()
        rec.update(make_pose(1.2), 0.0)
        rec.update(make_pose(0.85), 0.03)
        self.assertEqual(rec.update(make_pose(0.85), 0.5).cursor_mode, CursorMode.FOLLOW)


class DragTests(unittest.TestCase):
    def setUp(self):
        self.rec = recognizer()

    def test_moving_while_pinching_starts_a_drag(self):
        self.rec.update(make_pose(0.1), 0.0)
        small = self.rec.update(shifted(make_pose(0.1), dx=0.03), 0.1)  # 0.1 palm: still a click
        self.assertEqual(small.cursor_mode, CursorMode.FREEZE)
        moved = self.rec.update(shifted(make_pose(0.1), dx=0.15), 0.2)  # 0.5 palm: a drag
        self.assertEqual(moved.cursor_mode, CursorMode.DRAG)

    def test_loosening_the_pinch_while_dragging_freezes_the_cursor_before_release(self):
        self.rec.update(make_pose(0.1), 0.0)
        self.rec.update(shifted(make_pose(0.1), dx=0.15), 0.1)
        loosening = self.rec.update(shifted(make_pose(0.30), dx=0.15), 0.2)  # above 1.15 x close, below open
        self.assertEqual((loosening.cursor_mode, loosening.actions), (CursorMode.FREEZE, ()))
        self.assertEqual(self.rec.update(shifted(make_pose(1.0), dx=0.15), 0.3).actions, (A.LEFT_UP,))

    def test_a_drag_is_never_part_of_a_double_click(self):
        self.rec.update(make_pose(0.1), 0.0)
        self.rec.update(shifted(make_pose(0.1), dx=0.15), 0.1)
        self.rec.update(make_pose(1.0), 0.2)
        self.assertEqual(self.rec.update(make_pose(0.1), 0.4).actions, (A.LEFT_DOWN,))


class SafetyTests(unittest.TestCase):
    def test_reset_returns_a_release_for_a_held_button(self):
        rec = recognizer()
        rec.update(make_pose(0.1), 0.0)
        self.assertEqual(rec.reset(), (A.LEFT_UP,))
        self.assertEqual(rec.reset(), ())

    def test_a_button_held_too_long_is_released_and_not_pressed_again_until_open(self):
        rec = recognizer(max_press_s=1.0)
        rec.update(make_pose(0.1), 0.0)
        self.assertEqual(rec.update(make_pose(0.1), 2.0).actions, (A.LEFT_UP,))
        self.assertEqual(rec.update(make_pose(0.1), 3.0).actions, ())
        rec.update(make_pose(1.0), 4.0)
        self.assertEqual(rec.update(make_pose(0.1), 5.0).actions, (A.LEFT_DOWN,))

    def test_far_hand_gets_more_forgiving_pinch_thresholds(self):
        near, far = recognizer(), recognizer()
        self.assertEqual(near.update(make_pose(0.3, palm=0.3), 0.0).actions, ())
        self.assertEqual(far.update(make_pose(0.3, palm=0.05), 0.0).actions, (A.LEFT_DOWN,))

    def test_ratio_smoothing_ignores_a_single_noisy_frame(self):
        rec = GestureRecognizer(Config(ratio_smoothing=0.5))
        rec.update(make_pose(1.0), 0.0)
        self.assertEqual(rec.update(make_pose(0.1), 0.1).actions, ())  # smoothed to 0.55: not a pinch yet


if __name__ == "__main__":
    unittest.main()
