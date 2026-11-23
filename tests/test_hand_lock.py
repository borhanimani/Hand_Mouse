# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
import unittest

from handmouse.config import Config
from handmouse.hand_lock import HandLock, LockEvent, LockState, is_open_palm
from tests.helpers import make_open_palm, make_pose


class OpenPalmTests(unittest.TestCase):
    def test_open_palm_is_recognised(self):
        self.assertTrue(is_open_palm(make_open_palm(), 1.25))

    def test_pinch_and_pointing_poses_are_not_open_palms(self):
        self.assertFalse(is_open_palm(make_pose(0.1, 1.0), 1.25))
        self.assertFalse(is_open_palm(make_pose(1.0, 1.0), 1.25))


class HandLockTests(unittest.TestCase):
    def setUp(self):
        self.lock = HandLock(Config(lock_hold_s=1.5, lock_release_s=1.0))

    def lock_on(self, hand, start=0.0):
        """Hold the palm until locked; returns the final update."""
        update = None
        for t in (start, start + 0.5, start + 1.0, start + 1.6):
            update = self.lock.update([hand], t)
        return update

    def test_nothing_controls_before_activation(self):
        update = self.lock.update([make_pose(0.1)], 0.0)  # a hand, but not an open palm
        self.assertIsNone(update.hand)
        self.assertEqual(update.state, LockState.SEARCHING)

    def test_holding_open_palm_shows_progress_then_locks(self):
        palm = make_open_palm()
        first = self.lock.update([palm], 0.0)
        middle = self.lock.update([palm], 0.75)
        self.assertEqual(first.state, LockState.CONFIRMING)
        self.assertAlmostEqual(middle.progress, 0.5)
        self.assertIsNone(middle.hand)
        done = self.lock.update([palm], 1.6)
        self.assertEqual((done.state, done.event), (LockState.LOCKED, LockEvent.LOCKED))
        self.assertIs(done.hand, palm)

    def test_moving_the_hand_restarts_the_hold(self):
        self.lock.update([make_open_palm()], 0.0)
        update = self.lock.update([make_open_palm(dx=0.2)], 1.4)  # moved well beyond tolerance
        self.assertEqual(update.state, LockState.CONFIRMING)
        self.assertAlmostEqual(update.progress, 0.0)

    def test_a_slightly_wandering_hand_does_not_restart_the_hold(self):
        self.lock.update([make_open_palm()], 0.0)
        update = self.lock.update([make_open_palm(dx=0.08)], 0.8)  # 0.27 palm: well within the tolerance
        self.assertGreater(update.progress, 0.5)

    def test_slow_drift_over_a_long_distance_is_tolerated(self):
        update = None
        for i in range(31):  # 0.15 in total (half a palm) drifting over 1.2 s
            update = self.lock.update([make_open_palm(dx=0.005 * i)], i * 0.04)
        self.assertEqual(update.state, LockState.CONFIRMING)
        self.assertGreater(update.progress, 0.7)  # never restarted
        self.assertEqual(Config(lock_hold_s=1.2).lock_hold_s, 1.2)

    def test_a_short_dropout_of_the_palm_does_not_restart_the_hold(self):
        self.lock.update([make_open_palm()], 0.0)
        dropout = self.lock.update([make_pose(0.1)], 0.2)  # not recognised as an open palm for a moment
        self.assertEqual(dropout.state, LockState.CONFIRMING)
        back = self.lock.update([make_open_palm()], 0.4)
        self.assertAlmostEqual(back.progress, 0.4 / 1.5)

    def test_a_long_dropout_restarts_the_hold(self):
        self.lock.update([make_open_palm()], 0.0)
        self.lock.update([make_pose(0.1)], 0.6)
        self.assertAlmostEqual(self.lock.update([make_open_palm()], 0.7).progress, 0.0)

    def test_closing_the_hand_cancels_activation(self):
        self.lock.update([make_open_palm()], 0.0)
        self.lock.update([make_pose(0.1)], 0.5)
        self.assertAlmostEqual(self.lock.update([make_open_palm()], 0.6).progress, 0.0)

    def test_locked_hand_keeps_control_while_it_moves(self):
        self.lock_on(make_open_palm())
        moved = make_open_palm(dx=0.1)
        update = self.lock.update([moved], 2.0)
        self.assertEqual(update.state, LockState.LOCKED)
        self.assertIs(update.hand, moved)

    def test_other_hands_are_ignored_while_locked(self):
        mine = make_open_palm()
        self.lock_on(mine)
        stranger = make_open_palm(dx=-0.4, dy=-0.2)
        update = self.lock.update([stranger, make_open_palm(dx=0.02)], 2.0)
        self.assertEqual(update.hand.point(0).x, make_open_palm(dx=0.02).point(0).x)  # the nearby hand
        self.assertIsNone(self.lock.update([stranger], 2.1).hand)  # only a far-away hand: no control

    def test_short_absence_keeps_the_lock_long_absence_releases_it(self):
        hand = make_open_palm()
        self.lock_on(hand)
        brief = self.lock.update([], 2.2)
        self.assertEqual((brief.state, brief.hand, brief.event), (LockState.LOCKED, None, None))
        back = self.lock.update([hand], 2.5)
        self.assertIs(back.hand, hand)
        released = self.lock.update([], 4.0)
        self.assertEqual((released.state, released.event), (LockState.SEARCHING, LockEvent.RELEASED))

    def test_a_new_person_can_take_over_after_release(self):
        self.lock_on(make_open_palm())
        self.lock.update([], 5.0)  # release
        newcomer = make_open_palm(dx=-0.2)
        update = self.lock_on(newcomer, start=6.0)
        self.assertIs(update.hand, newcomer)
        self.assertEqual(update.event, LockEvent.LOCKED)

    def test_reset_drops_the_lock(self):
        self.lock_on(make_open_palm())
        self.lock.reset()
        self.assertEqual(self.lock.update([make_open_palm()], 9.0).state, LockState.CONFIRMING)

    def test_without_required_activation_the_first_hand_controls(self):
        lock = HandLock(Config(require_hand_lock=False))
        hand = make_pose(1.0)
        update = lock.update([hand], 0.0)
        self.assertIs(update.hand, hand)
        self.assertIsNone(update.event)


if __name__ == "__main__":
    unittest.main()
