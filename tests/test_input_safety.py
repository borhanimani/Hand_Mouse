# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
import unittest

from handmouse.domain import ClickButton
from handmouse.errors import EmergencyStop
from handmouse.input_backend import InputLedger
from handmouse.mouse import SystemMouse
from handmouse.shortcuts import KeyboardShortcuts


class FakeBackend:
    """Records every call. Can be told to fail, and to mimic the fail-safe corner."""

    def __init__(self, size=(1000, 800)):
        self.screen, self.events = size, []
        self.fail = set()  # names of operations that raise
        self.failsafe_active = False  # a non-forced call raises EmergencyStop, like the corner fail-safe

    def _do(self, name, force=False):
        if name in self.fail:
            raise RuntimeError(name)
        if self.failsafe_active and not force:
            raise EmergencyStop("corner")
        self.events.append((name,))

    def size(self):
        return self.screen

    def position(self):
        return (1, 1)

    def move_to(self, x, y):
        self.events.append(("move", x, y))

    def mouse_down(self, button, force=False):
        self._do(f"down:{button}", force)

    def mouse_up(self, button, force=False):
        self._do(f"up:{button}", force)

    def key_down(self, key, force=False):
        self._do(f"keydown:{key}", force)

    def key_up(self, key, force=False):
        self._do(f"keyup:{key}", force)

    def wheel(self, vertical, horizontal):
        self.events.append(("wheel", vertical, horizontal))

    def names(self):
        return [e[0] for e in self.events]


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.backend = FakeBackend()
        self.ledger = InputLedger(self.backend)

    def test_a_second_press_of_the_same_button_is_refused(self):
        self.assertTrue(self.ledger.button_down("left"))
        self.assertFalse(self.ledger.button_down("left"))
        self.assertEqual(self.backend.names(), ["down:left"])

    def test_releasing_something_we_do_not_hold_does_nothing(self):
        self.assertFalse(self.ledger.button_up("left"))
        self.assertFalse(self.ledger.key_up("ctrl"))
        self.assertEqual(self.backend.names(), [])  # never touches inputs that are not ours

    def test_release_all_lets_go_of_exactly_what_we_hold(self):
        self.ledger.button_down("left")
        self.ledger.key_down("ctrl")
        self.assertEqual((self.ledger.held_buttons, self.ledger.held_keys), (("left",), ("ctrl",)))
        self.assertTrue(self.ledger.release_all())
        self.assertTrue(self.ledger.is_clean)
        self.assertEqual(self.backend.names(), ["down:left", "keydown:ctrl", "up:left", "keyup:ctrl"])

    def test_release_all_is_safe_to_repeat(self):
        self.ledger.button_down("right")
        self.ledger.release_all()
        self.ledger.release_all()
        self.assertEqual(self.backend.names().count("up:right"), 1)

    def test_one_failing_release_does_not_stop_the_others(self):
        self.ledger.button_down("left")
        self.ledger.key_down("alt")
        self.backend.fail.add("up:left")
        self.assertFalse(self.ledger.release_all())  # reported honestly
        self.assertEqual((self.ledger.held_buttons, self.ledger.held_keys), (("left",), ()))  # the key was released
        self.backend.fail.clear()
        self.assertTrue(self.ledger.release_all())  # and a later retry succeeds

    def test_a_failed_press_is_not_recorded_as_held(self):
        self.backend.fail.add("down:left")
        with self.assertRaises(RuntimeError):
            self.ledger.button_down("left")
        self.assertTrue(self.ledger.is_clean)

    def test_a_release_is_never_blocked_by_the_failsafe_corner(self):
        self.ledger.button_down("left")
        self.backend.failsafe_active = True  # the user pushed the mouse into the corner
        self.assertTrue(self.ledger.release_all())
        self.assertIn("up:left", self.backend.names())


class SystemMouseTests(unittest.TestCase):
    def setUp(self):
        self.backend = FakeBackend()
        self.ledger = InputLedger(self.backend)
        self.mouse = SystemMouse(self.backend, self.ledger)

    def test_cursor_stays_inside_the_screen_and_away_from_the_failsafe_corner(self):
        self.mouse.move_to(-50, -50)
        self.mouse.move_to(5000, 5000)
        self.assertEqual(self.backend.events, [("move", 1, 1), ("move", 998, 798)])

    def test_the_screen_size_is_read_fresh_each_time(self):
        self.assertEqual(self.mouse.screen_size, (1000, 800))
        self.backend.screen = (1920, 1080)
        self.assertEqual(self.mouse.screen_size, (1920, 1080))
        self.mouse.move_to(5000, 5000)
        self.assertEqual(self.backend.events[-1], ("move", 1918, 1078))

    def test_click_is_a_matched_down_and_up(self):
        self.mouse.click(ClickButton.RIGHT)
        self.assertEqual(self.backend.names(), ["down:right", "up:right"])
        self.assertTrue(self.ledger.is_clean)

    def test_click_while_the_button_is_held_is_ignored(self):
        self.mouse.press(ClickButton.LEFT)
        self.mouse.click(ClickButton.LEFT)
        self.assertEqual(self.backend.names(), ["down:left"])
        self.mouse.release(ClickButton.LEFT)
        self.assertTrue(self.ledger.is_clean)

    def test_double_click_is_two_matched_clicks(self):
        self.mouse.double_click()
        self.assertEqual(self.backend.names(), ["down:left", "up:left"] * 2)

    def test_zoom_always_releases_the_modifier_key_even_if_the_wheel_fails(self):
        self.mouse.zoom(2)
        self.assertTrue(self.ledger.is_clean)

        class FailingWheel(FakeBackend):
            def wheel(self, vertical, horizontal):
                raise RuntimeError("wheel")

        backend = FailingWheel()
        mouse = SystemMouse(backend, InputLedger(backend))
        with self.assertRaises(RuntimeError):
            mouse.zoom(1)
        self.assertTrue(mouse.release_all())  # nothing is left held
        self.assertEqual(backend.names()[-1].split(":")[0], "keyup")

    def test_release_all_reports_whether_everything_was_released(self):
        self.mouse.press(ClickButton.LEFT)
        self.assertTrue(self.mouse.release_all())
        self.assertTrue(self.ledger.is_clean)


class ShortcutTests(unittest.TestCase):
    def setUp(self):
        self.backend = FakeBackend()
        self.ledger = InputLedger(self.backend)
        self.shortcuts = KeyboardShortcuts(self.ledger)

    def test_a_chord_presses_in_order_and_releases_in_reverse(self):
        self.shortcuts.previous_window()
        names = self.backend.names()
        downs = [n for n in names if n.startswith("keydown")]
        ups = [n for n in names if n.startswith("keyup")]
        self.assertEqual([n.split(":")[1] for n in ups], [n.split(":")[1] for n in reversed(downs)])
        self.assertTrue(self.ledger.is_clean)

    def test_a_failure_half_way_still_releases_the_keys_that_were_pressed(self):
        self.backend.fail.add("keydown:tab")
        with self.assertRaises(RuntimeError):
            self.shortcuts.next_window()
        self.assertTrue(self.ledger.is_clean)
        self.assertEqual(self.backend.names().count("keyup:alt"), 1)


if __name__ == "__main__":
    unittest.main()
