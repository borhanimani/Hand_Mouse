# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
import unittest

from handmouse.aim_history import AimHistory


class AimHistoryTests(unittest.TestCase):
    def test_aims_where_the_cursor_was_when_the_fingers_started_to_close(self):
        history = AimHistory(0.6)
        for t, closeness, pos in ((0.0, 1.2, (100, 100)), (0.1, 1.1, (100, 101)), (0.2, 0.7, (100, 140)),
                                  (0.3, 0.4, (100, 180)), (0.4, 0.1, (100, 190))):
            history.add(t, closeness, pos)
        self.assertEqual(history.aim(0.9), (100, 101))  # not the lowered positions during the pinch

    def test_relaxed_fingers_aim_where_the_closing_started(self):
        history = AimHistory(0.6)
        for t, closeness, pos in ((0.0, 0.7, (50, 50)), (0.1, 0.68, (50, 52)), (0.2, 0.4, (50, 90)), (0.3, 0.1, (50, 120))):
            history.add(t, closeness, pos)
        self.assertEqual(history.aim(0.9), (50, 52))  # the fingers never got "clearly apart"

    def test_old_entries_are_forgotten_and_empty_history_gives_nothing(self):
        history = AimHistory(0.5)
        self.assertIsNone(history.aim(0.9))
        history.add(0.0, 1.2, (1, 1))
        history.add(1.0, 0.1, (2, 2))
        self.assertEqual(history.aim(0.9), (2, 2))  # the old open moment expired
        history.clear()
        self.assertIsNone(history.aim(0.9))


if __name__ == "__main__":
    unittest.main()
