# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
import unittest

from handmouse.config import Config
from handmouse.domain import HandPose, Landmark, Point, Swipe
from handmouse.motion import AxisLock, MotionGestures, ScrollTracker, SwipeDetector, TwoHandZoomTracker
from handmouse.posture import Posture
from tests.helpers import make_hand, shifted

DT = 0.033  # one frame at 30 fps


def run_scroll(tracker, moves, start=0.0):
    """Feed hand positions (dx, dy offsets) and total up the wheel notches."""
    total_x = total_y = 0
    for i, (dx, dy) in enumerate(moves):
        x, y = tracker.update(make_hand(("index", "middle"), dx=dx, dy=dy), start + i * DT)
        total_x, total_y = total_x + x, total_y + y
    return total_x, total_y


def line(count, step_x=0.0, step_y=0.0):
    return [(i * step_x, i * step_y) for i in range(count)]


def pinched_hand(dx=0.0, palm=0.3):
    pose = make_hand(("index",), palm=palm, dx=dx)
    points = list(pose.landmarks)
    index = points[Landmark.INDEX_TIP]
    points[Landmark.THUMB_TIP] = Point(index.x - 0.02 * palm, index.y)
    return HandPose(tuple(points), pose.aspect_ratio)


class AxisLockTests(unittest.TestCase):
    def test_a_sloppy_vertical_move_stays_vertical(self):
        lock = AxisLock(lock_distance=0.15, dominance=1.6, idle_reset_s=0.4)
        out = [lock.apply(0.01, 0.1, i * DT) for i in range(10)]  # mostly down, a little sideways
        self.assertTrue(all(dx == 0.0 for dx, _ in out))
        self.assertGreater(sum(dy for _, dy in out), 0.7)  # almost all of the 1.0 travelled came through

    def test_nothing_passes_before_the_direction_is_decided(self):
        lock = AxisLock(0.15, 1.6, 0.4)
        self.assertEqual(lock.apply(0.0, 0.05, 0.0), (0.0, 0.0))

    def test_a_pause_lets_you_choose_the_other_direction(self):
        lock = AxisLock(0.15, 1.6, 0.4)
        for i in range(5):
            lock.apply(0.0, 0.1, i * DT)  # vertical
        for i in range(20):
            lock.apply(0.0, 0.0, 1.0 + i * DT)  # pause
        out = [lock.apply(0.1, 0.0, 2.0 + i * DT) for i in range(5)]
        self.assertGreater(sum(dx for dx, _ in out), 0.2)

    def test_a_diagonal_movement_still_picks_a_direction_eventually(self):
        lock = AxisLock(0.15, 1.6, 0.4)
        out = [lock.apply(0.06, 0.05, i * DT) for i in range(10)]
        self.assertTrue(any(v != (0.0, 0.0) for v in out))


class ScrollTests(unittest.TestCase):
    def setUp(self):
        self.tracker = ScrollTracker(Config())

    def test_hand_moving_down_scrolls_down(self):
        x, y = run_scroll(self.tracker, line(11, step_y=0.03))  # 0.3 = one palm
        self.assertEqual(x, 0)
        self.assertIn(y, (-3, -4))  # about 4 notches per palm, minus the dead zone

    def test_hand_moving_up_scrolls_up(self):
        self.assertGreater(run_scroll(self.tracker, line(11, step_y=-0.03))[1], 0)

    def test_hand_moving_right_scrolls_right_and_left_scrolls_left(self):
        self.assertGreater(run_scroll(self.tracker, line(11, step_x=0.03))[0], 0)
        self.tracker.reset()
        self.assertLess(run_scroll(self.tracker, line(11, step_x=-0.03))[0], 0)

    def test_natural_scrolling_flips_the_direction(self):
        natural = ScrollTracker(Config(natural_scrolling=True))
        self.assertGreater(run_scroll(natural, line(11, step_y=0.03))[1], 0)

    def test_a_crooked_vertical_move_scrolls_only_vertically(self):
        x, y = run_scroll(self.tracker, line(11, step_x=0.008, step_y=0.03))
        self.assertEqual(x, 0)
        self.assertLess(y, 0)

    def test_tremor_does_not_scroll(self):
        jitter = [(0.003 * (-1) ** i, 0.003 * (-1) ** (i + 1)) for i in range(30)]
        self.assertEqual(run_scroll(self.tracker, jitter), (0, 0))

    def test_never_more_than_the_per_frame_limit(self):
        x, y = self.tracker.update(make_hand(("index", "middle")), 0.0)
        x, y = self.tracker.update(make_hand(("index", "middle"), dy=0.5), DT)
        self.assertLessEqual(abs(y), Config().max_scroll_notches_per_frame)

    def test_spreading_the_fingers_stops_scroll_and_clears_the_old_anchor(self):
        self.tracker.update(make_hand(("index", "middle")), 0.0)
        self.tracker.update(make_hand(("index", "middle"), dy=0.3), DT)
        self.assertEqual(self.tracker.update(make_hand(("index", "middle"), 0.8, dy=0.8), 2 * DT), (0, 0))
        self.assertEqual(self.tracker.update(make_hand(("index", "middle"), 0.2, dy=0.8), 3 * DT), (0, 0))


def run_swipe(detector, moves, start=0.0, step=DT):
    found = []
    for i, (dx, dy) in enumerate(moves):
        swipe = detector.update(make_hand(("index", "middle", "ring"), dx=dx, dy=dy), start + i * step)
        if swipe is not None:
            found.append(swipe)
    return found


class SwipeTests(unittest.TestCase):
    def setUp(self):
        self.detector = SwipeDetector(Config())

    def test_swipes_in_the_four_directions(self):
        for step, expected in (((0.05, 0), Swipe.RIGHT), ((-0.05, 0), Swipe.LEFT),
                               ((0, 0.05), Swipe.DOWN), ((0, -0.05), Swipe.UP)):
            self.detector.reset()
            self.assertEqual(run_swipe(self.detector, line(12, *step)), [expected], expected)

    def test_a_crooked_horizontal_swipe_still_counts(self):
        self.assertEqual(run_swipe(self.detector, line(12, 0.05, 0.015)), [Swipe.RIGHT])

    def test_a_diagonal_movement_is_not_a_swipe(self):
        self.assertEqual(run_swipe(self.detector, line(12, 0.04, 0.04)), [])

    def test_a_slow_drift_is_not_a_swipe(self):
        self.assertEqual(run_swipe(self.detector, line(60, 0.004), step=0.1), [])

    def test_the_way_back_is_ignored_until_the_hand_pauses(self):
        forward = line(12, 0.05)
        back = [(0.55 - i * 0.05, 0.0) for i in range(12)]
        self.assertEqual(run_swipe(self.detector, forward + back), [Swipe.RIGHT])  # no LEFT from the return

    def test_after_a_pause_the_opposite_swipe_works_again(self):
        forward = line(12, 0.05)
        back = [(0.55 - i * 0.05, 0.0) for i in range(12)]
        pause = [(0.0, 0.0)] * 15  # hold still, which re-arms
        again = [(-i * 0.05, 0.0) for i in range(12)]
        found = run_swipe(self.detector, forward + back + pause + again)
        self.assertEqual(found, [Swipe.RIGHT, Swipe.LEFT])

    def test_a_second_swipe_in_the_same_direction_works_after_the_cooldown(self):
        first = line(12, 0.05)
        found = run_swipe(self.detector, first + [(0.55, 0.0)] * 20 + [(0.55 + i * 0.05, 0.0) for i in range(12)])
        self.assertEqual(found, [Swipe.RIGHT, Swipe.RIGHT])


class TwoHandZoomTests(unittest.TestCase):
    def test_both_pinches_must_be_present_and_within_the_allowed_range(self):
        tracker = TwoHandZoomTracker(Config())
        primary = pinched_hand()
        self.assertIsNone(tracker.update(primary, (), 0.0))
        self.assertIsNone(tracker.update(primary, (pinched_hand(1.5),), 0.1))
        self.assertIsNone(tracker.update(primary, (pinched_hand(0.15),), 0.2))

    def test_spreading_hands_zooms_in_and_bringing_them_together_zooms_out(self):
        tracker = TwoHandZoomTracker(Config())
        primary = pinched_hand()
        for now in (0.0, 0.1, 0.2):
            self.assertEqual(tracker.update(primary, (pinched_hand(0.6),), now), 0)
        outward = [tracker.update(primary, (pinched_hand(0.7),), 0.23 + i * DT) for i in range(10)]
        self.assertTrue(any(step > 0 for step in outward))

        tracker.reset()
        for now in (0.0, 0.1, 0.2):
            tracker.update(primary, (pinched_hand(0.7),), now)
        inward = [tracker.update(primary, (pinched_hand(0.6),), 0.23 + i * DT) for i in range(10)]
        self.assertTrue(any(step < 0 for step in inward))

    def test_opening_either_pinch_ends_the_zoom_gesture(self):
        tracker = TwoHandZoomTracker(Config())
        primary = pinched_hand()
        for now in (0.0, 0.1, 0.2):
            tracker.update(primary, (pinched_hand(0.6),), now)
        self.assertIsNone(tracker.update(primary, (make_hand(("index",), dx=0.6),), 0.23))


class MotionGesturesTests(unittest.TestCase):
    def test_changing_posture_starts_clean(self):
        motion = MotionGestures(Config())
        for i in range(6):
            motion.update(make_hand(("index", "middle", "ring"), dx=i * 0.01), Posture.SWIPE, i * DT)
        motion.update(make_hand(("index", "middle")), Posture.SCROLL, 1.0)  # switches posture: everything reset
        result = motion.update(make_hand(("index", "middle"), dy=0.001), Posture.SCROLL, 1.1)
        self.assertEqual((result.scroll_x, result.scroll_y, result.swipe), (0, 0, None))

    def test_pointing_produces_nothing(self):
        result = MotionGestures(Config()).update(make_hand(("index",)), Posture.POINTING, 0.0)
        self.assertEqual((result.scroll_x, result.scroll_y, result.zoom, result.swipe), (0, 0, 0, None))


if __name__ == "__main__":
    unittest.main()
