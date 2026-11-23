# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
import unittest

from handmouse.config import Config
from handmouse.posture import FingerStates, Posture, PostureEngine
from tests.helpers import make_hand, make_open_palm


def settle(engine, pose, start=0.0, frames=5, step=0.1):
    """Show the same pose for a while; returns the posture afterwards."""
    posture = None
    for i in range(frames):
        posture = engine.update(pose, start + i * step, busy=False)
    return posture


class PostureTests(unittest.TestCase):
    def setUp(self):
        self.engine = PostureEngine(Config())

    def test_index_finger_alone_is_pointing(self):
        self.assertEqual(settle(self.engine, make_hand(("index",))), Posture.POINTING)

    def test_open_hand_is_pointing_not_a_gesture(self):
        self.assertEqual(settle(self.engine, make_open_palm()), Posture.POINTING)

    def test_two_fingers_together_is_scroll(self):
        self.assertEqual(settle(self.engine, make_hand(("index", "middle"), 0.2)), Posture.SCROLL)

    def test_two_fingers_apart_is_zoom(self):
        self.assertEqual(settle(self.engine, make_hand(("index", "middle"), 0.9)), Posture.ZOOM)

    def test_three_fingers_together_is_swipe(self):
        self.assertEqual(settle(self.engine, make_hand(("index", "middle", "ring"), 0.2, 0.2)), Posture.SWIPE)

    def test_three_fingers_spread_is_not_a_swipe(self):
        self.assertEqual(settle(self.engine, make_hand(("index", "middle", "ring"), 0.9, 0.9)), Posture.POINTING)

    def test_a_passing_pose_is_ignored(self):
        self.assertEqual(self.engine.update(make_hand(("index", "middle")), 0.0, busy=False), Posture.POINTING)
        self.assertEqual(self.engine.update(make_hand(("index", "middle")), 0.1, busy=False), Posture.POINTING)
        self.assertEqual(self.engine.update(make_hand(("index",)), 0.15, busy=False), Posture.POINTING)
        self.assertEqual(self.engine.update(make_hand(("index", "middle")), 0.3, busy=False), Posture.POINTING)  # restarted

    def test_posture_cannot_change_while_a_pinch_is_in_progress(self):
        pose = make_hand(("index", "middle"), 0.2)
        for i in range(5):
            self.assertEqual(self.engine.update(pose, i * 0.1, busy=True), Posture.POINTING)

    def test_zoom_survives_closing_the_fingers_until_they_nearly_touch(self):
        settle(self.engine, make_hand(("index", "middle"), 0.9))
        self.assertEqual(settle(self.engine, make_hand(("index", "middle"), 0.35), start=1.0), Posture.ZOOM)
        self.assertEqual(settle(self.engine, make_hand(("index", "middle"), 0.15), start=2.0), Posture.SCROLL)

    def test_scroll_survives_a_slightly_wider_gap(self):
        settle(self.engine, make_hand(("index", "middle"), 0.2))
        self.assertEqual(settle(self.engine, make_hand(("index", "middle"), 0.6), start=1.0), Posture.SCROLL)

    def test_reset_returns_to_pointing(self):
        settle(self.engine, make_hand(("index", "middle"), 0.2))
        self.engine.reset()
        self.assertEqual(self.engine.stable, Posture.POINTING)


class FingerStateTests(unittest.TestCase):
    def test_a_half_bent_finger_keeps_its_last_state(self):
        states = FingerStates(extended_ratio=1.25, curled_ratio=1.10)
        self.assertFalse(states.update(make_hand(("index",), palm=0.3) if False else make_hand(()))["index"])
        self.assertTrue(states.update(make_hand(("index",)))["index"])  # stretched
        # tip at a reach ratio of about 1.17 (between the thresholds): stays stretched
        half = make_hand(("index",))
        from handmouse.domain import Landmark, Point, HandPose
        points = list(half.landmarks)
        points[Landmark.INDEX_TIP] = Point(points[Landmark.INDEX_TIP].x, 0.8 - 1.17 * 0.4)
        self.assertTrue(states.update(HandPose(tuple(points), 1.0))["index"])
        fresh = FingerStates(1.25, 1.10)
        self.assertFalse(fresh.update(HandPose(tuple(points), 1.0))["index"])  # no history: curled


if __name__ == "__main__":
    unittest.main()
