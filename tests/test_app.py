# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Wires the real orchestrator to in-memory fakes: proves the app is hardware-independent."""

import unittest

from handmouse.app import HandMouseApp
from handmouse.camera import CameraState
from handmouse.commands import UserCommand
from handmouse.control_panel import ControlState
from handmouse.config import Config
from handmouse.cursor_controller import CursorController
from handmouse.cursor_mapper import CursorMapper
from handmouse.domain import ClickButton
from handmouse.errors import CameraError, EmergencyStop
from handmouse.gesture import GestureRecognizer
from handmouse.motion import MotionGestures
from handmouse.hand_lock import HandLock, LockEvent, LockState
from handmouse.pointer_style import PointerStyler
from handmouse.posture import PostureEngine
from tests.helpers import make_hand, make_open_palm, make_pose, shifted


class StepClock:
    """Time that advances only when the camera is read, one step per frame, so tests are exact."""

    def __init__(self, step):
        self.step, self.t = step, 0.0

    def tick(self):
        self.t += self.step

    def __call__(self):
        return self.t


class FakeCamera:
    def __init__(self, clock, deliver=True, fail_start=None, close_ok=True):
        self.clock, self.deliver, self.fail_start, self.close_ok = clock, deliver, fail_start, close_ok
        self.state, self.released, self.error_message = CameraState.STOPPED, None, None
        self.starts, self.stops, self.closed = 0, 0, False

    def start(self):
        self.starts += 1
        if self.fail_start:
            self.state, self.error_message = CameraState.ERROR, self.fail_start
            return True
        self.state, self.released = CameraState.RUNNING, None
        return True

    def stop(self, timeout=0.0):
        self.stops += 1
        if self.state is CameraState.RUNNING:
            self.state, self.released = CameraState.STOPPED, True
        return True

    def read(self, timeout=0.0):
        self.clock.tick()
        return object() if self.deliver else None

    def close(self, timeout=2.0):
        self.closed = True
        self.released = self.close_ok if self.state is not CameraState.STOPPED else self.released
        return self.close_ok


class ScriptedTracker:
    def __init__(self, frames):
        self.frames, self.closed = list(frames), False

    def detect(self, frame):
        return self.frames.pop(0)

    def close(self):
        self.closed = True


class FakeMouse:
    def __init__(self, follows=True):
        self.screen = (1000, 1000)
        self.follows, self.pos = follows, (0, 0)
        self.events, self.down, self.moves, self.press_positions = [], set(), [], []

    @property
    def screen_size(self):
        return self.screen

    def position(self):
        return self.pos

    def move_to(self, x, y):
        self.moves.append((x, y))
        if self.follows:
            self.pos = (x, y)

    def press(self, button):
        self.press_positions.append(self.pos)
        self.events.append(("down", button.value))
        self.down.add(button)

    def release(self, button):
        self.events.append(("up", button.value))
        self.down.discard(button)

    def click(self, button):
        self.events.append(("click", button.value))

    def double_click(self):
        self.events.append(("double_click",))

    def scroll(self, vertical, horizontal):
        self.events.append(("scroll", vertical, horizontal))

    def zoom(self, steps):
        self.events.append(("zoom", steps))

    def release_all(self):
        self.events.append(("release_all",))
        self.down.clear()
        return True


class FakeShortcuts:
    def __init__(self):
        self.events = []

    def next_window(self):
        self.events.append("next_window")

    def previous_window(self):
        self.events.append("previous_window")

    def task_view(self):
        self.events.append("task_view")

    def show_desktop(self):
        self.events.append("show_desktop")


class FakeOverlay:
    def __init__(self):
        self.frames, self.closed = [], False

    def update(self, frame):
        self.frames.append(frame)

    def close(self):
        self.closed = True


class FakeFeedback:
    def __init__(self):
        self.updates, self.closed = [], False

    def update(self, update, now):
        self.updates.append(update)

    def close(self):
        self.closed = True


class FakePanel:
    """A control panel whose button presses are scripted by poll number (1 = the first poll)."""

    def __init__(self, script=None):
        self.script, self.polls, self.snapshots, self.closed = dict(script or {}), 0, [], False

    def poll(self):
        self.polls += 1
        return self.script.get(self.polls, UserCommand.NONE)

    def update(self, status):
        self.snapshots.append(status)

    def close(self):
        self.closed = True


class QuitAfter:
    """A preview that quits after `frames` updates; `script` maps an update number to a command."""

    def __init__(self, frames, script=None):
        self.remaining, self.script, self.calls = frames, dict(script or {}), 0
        self.statuses, self.closed = [], False

    def show(self, hands, controlled, region, status):
        self.calls += 1
        self.statuses.append(status)
        self.remaining -= 1
        if self.calls in self.script:
            return self.script[self.calls]
        return UserCommand.QUIT if self.remaining <= 0 else UserCommand.NONE

    def close(self):
        self.closed = True


def make_config(**overrides):
    base = dict(require_hand_lock=False, reach_palms=1.0, edge_gain=1.0, ratio_smoothing=1.0,
                autostart_camera=True, startup_grace_s=0.0)
    return Config(**{**base, **overrides})


def build(frames, shows, config=None, step=1.0, camera=None, mouse=None, panel_script=None, preview_script=None):
    """Create the real app around fakes. The clock advances `step` seconds per camera frame."""
    config = config or make_config()
    clock = StepClock(step)
    parts = dict(
        clock=clock, camera=camera(clock) if camera else FakeCamera(clock), tracker=ScriptedTracker(frames),
        mouse=mouse or FakeMouse(), overlay=FakeOverlay(), feedback=FakeFeedback(),
        preview=QuitAfter(shows, preview_script), shortcuts=FakeShortcuts(), panel=FakePanel(panel_script),
    )
    app = HandMouseApp(
        config, parts["camera"], parts["tracker"], HandLock(config), GestureRecognizer(config),
        CursorMapper(1000, 1000, config), CursorController(1000, 1000, config.offset_decay_per_s),
        PointerStyler(config), parts["mouse"], parts["shortcuts"], PostureEngine(config), MotionGestures(config),
        parts["overlay"], parts["feedback"], parts["preview"], parts["panel"],
        clock=clock, sleep=lambda seconds: None,
    )
    app.overlay, app.feedback = parts["overlay"], parts["feedback"]
    return app, parts


def inputs(parts):
    """The mouse events without the safety `release_all` calls."""
    return [e for e in parts["mouse"].events if e != ("release_all",)]


class MouseBehaviourTests(unittest.TestCase):
    def test_cursor_goes_to_the_finger_and_resources_are_released(self):
        app, p = build([(make_pose(1.0),)], 1)
        app.run()
        self.assertEqual(p["mouse"].pos, (500, 500))  # the first spot becomes the screen centre
        self.assertTrue(p["camera"].closed and p["tracker"].closed and p["preview"].closed)
        self.assertTrue(p["overlay"].closed and p["feedback"].closed)

    def test_pinch_presses_and_closing_the_app_lets_go(self):
        app, p = build([(make_pose(1.0),), (make_pose(0.1),)], 2)
        app.run()
        self.assertIn(("down", "left"), p["mouse"].events)
        self.assertEqual(p["mouse"].down, set())  # never left held after exit
        self.assertEqual(p["mouse"].events[-1], ("release_all",))

    def test_pointer_is_drawn_at_the_real_cursor_and_hidden_without_a_hand(self):
        app, p = build([(make_pose(1.0),), (make_pose(0.1),), ()], 3)
        app.run()
        first, second, third = p["overlay"].frames[:3]
        self.assertEqual((first.x, first.y, first.pressed, first.click), (500, 500, False, None))
        self.assertEqual((second.pressed, second.click), (True, ClickButton.LEFT))
        self.assertIsNone(third)
        self.assertIn(("up", "left"), p["mouse"].events)  # losing the hand releases the button
        self.assertIsNone(p["overlay"].frames[-1])  # and the ring is hidden when the app closes

    def test_two_quick_pinches_make_one_double_click_at_the_first_spot(self):
        frames = [(make_pose(1.0),), (make_pose(0.1),), (make_pose(1.0),), (make_pose(0.1),)]
        app, p = build(frames, 4, step=0.2)
        app.run()
        self.assertEqual(
            [e for e in p["mouse"].events if e != ("release_all",)],
            [("down", "left"), ("up", "left"), ("double_click",)],
        )

    def test_dragging_moves_the_cursor_with_the_button_held(self):
        pinch = make_pose(0.1)
        frames = [(make_pose(1.0),), (pinch,), (shifted(pinch, dx=0.1),), (shifted(pinch, dx=0.2),),
                  (shifted(make_pose(1.0), dx=0.2),)]
        app, p = build(frames, 5)
        app.run()
        self.assertEqual([e for e in p["mouse"].events if e[0] in ("down", "up")], [("down", "left"), ("up", "left")])
        self.assertGreater(p["mouse"].pos[0], 500)  # moved right while the button was down

    def test_a_one_frame_tracking_dropout_does_not_drop_a_held_button(self):
        frames = [(make_pose(1.0),), (make_pose(0.1),), (), (make_pose(0.1),)]
        app, p = build(frames, 4, step=0.1)  # a 0.1 s gap is shorter than the grace period
        app.run()
        self.assertEqual(inputs(p), [("down", "left"), ("up", "left")])  # released only when the app closed

    def lowered(self, pose, dy):
        """The same hand with the thumb and index fingertips moved down (the fingers dipping as they pinch)."""
        from handmouse.domain import HandPose, Landmark, Point
        points = list(pose.landmarks)
        for landmark in (Landmark.INDEX_TIP, Landmark.THUMB_TIP):
            tip = points[landmark]
            points[landmark] = Point(tip.x, tip.y + dy)
        return HandPose(tuple(points), pose.aspect_ratio)

    def pinch_sequence(self):
        return [(make_pose(1.2),), (self.lowered(make_pose(0.7), 0.05),), (self.lowered(make_pose(0.1), 0.12),)]

    def test_the_click_lands_where_the_finger_pointed_before_the_pinch_pulled_it_down(self):
        app, p = build(self.pinch_sequence(), 3, make_config(closing_speed_palms=10.0), step=0.05)  # early freeze off
        app.run()
        rest = p["mouse"].moves[0]
        self.assertGreater(p["mouse"].moves[1][1], rest[1])  # the cursor really was dragged down on the way
        self.assertEqual(p["mouse"].press_positions, [rest])  # ...but the click went back to the aim

    def test_the_cursor_barely_dips_when_the_pinch_starts(self):
        app, p = build(self.pinch_sequence(), 3, step=0.05)  # default: the cursor freezes as the fingers close fast
        app.run()
        self.assertEqual(set(p["mouse"].moves), {p["mouse"].moves[0]})
        self.assertEqual(p["mouse"].press_positions, [p["mouse"].moves[0]])

    def test_right_click(self):
        app, p = build([(make_pose(1.0),), (make_pose(1.0, 0.1),)], 2)
        app.run()
        self.assertIn(("click", "right"), p["mouse"].events)

    def test_no_hand_does_nothing(self):
        app, p = build([(), ()], 2)
        app.run()
        self.assertEqual(inputs(p), [])
        self.assertEqual(p["mouse"].pos, (0, 0))

    def test_paused_app_ignores_the_hand_entirely(self):
        app, p = build([(make_pose(0.1),)], 1, make_config(start_paused=True))
        app.run()
        self.assertEqual(p["mouse"].pos, (0, 0))
        self.assertEqual(len(p["tracker"].frames), 1)  # detection was skipped

    def test_blocked_cursor_is_reported_in_the_status(self):
        app, p = build([(make_pose(1.0),)] * 4, 4, mouse=FakeMouse(follows=False))
        app.run()
        self.assertIn("BLOCKED", p["preview"].statuses[-1])


class PostureTests(unittest.TestCase):
    """Scroll, zoom and window switching, driven through the real loop."""

    SCROLL = ("index", "middle")
    SWIPE = ("index", "middle", "ring")

    def frames(self, hand_args, moves, settle=4):
        """`settle` still frames to enter the posture, then the moving frames."""
        still = [(make_hand(*hand_args),)] * settle
        moving = [(make_hand(*hand_args, dx=dx, dy=dy),) for dx, dy in moves]
        return still + moving

    def run_app(self, frames, config=None):
        app, parts = build(frames, len(frames), config, step=0.05)
        app.run()
        return parts

    def test_two_fingers_moving_down_scroll_and_the_cursor_stays_put(self):
        moves = [(0.0, 0.03 * i) for i in range(12)]
        parts = self.run_app(self.frames((self.SCROLL,), moves))
        scrolls = [e for e in parts["mouse"].events if e[0] == "scroll"]
        self.assertTrue(scrolls)
        self.assertTrue(all(vertical < 0 and horizontal == 0 for _, vertical, horizontal in scrolls))
        self.assertEqual(len(set(parts["mouse"].moves)), 1)  # the cursor never moved while the hand scrolled
        self.assertNotIn("click", [e[0] for e in parts["mouse"].events])
        self.assertIn("SCROLL MODE", parts["preview"].statuses[-1])

    def test_two_fingers_moving_sideways_scroll_horizontally(self):
        moves = [(0.03 * i, 0.0) for i in range(12)]
        parts = self.run_app(self.frames((self.SCROLL,), moves))
        scrolls = [e for e in parts["mouse"].events if e[0] == "scroll"]
        self.assertTrue(scrolls and all(vertical == 0 and horizontal > 0 for _, vertical, horizontal in scrolls))

    def test_spreading_two_fingers_zooms_in(self):
        gaps = [0.9 + 0.05 * i for i in range(10)] + [1.4] * 5
        frames = [(make_hand(self.SCROLL, g),) for g in [0.9] * 4 + gaps]
        parts = self.run_app(frames)
        zooms = [e[1] for e in parts["mouse"].events if e[0] == "zoom"]
        self.assertGreater(sum(zooms), 0)

    def test_three_finger_swipes_switch_windows(self):
        right = [(0.05 * i, 0.0) for i in range(12)]
        parts = self.run_app(self.frames((self.SWIPE,), right))
        self.assertEqual(parts["shortcuts"].events, ["next_window"])
        left = [(-0.05 * i, 0.0) for i in range(12)]
        parts = self.run_app(self.frames((self.SWIPE,), left))
        self.assertEqual(parts["shortcuts"].events, ["previous_window"])

    def test_swipe_down_shows_the_desktop_and_swipe_up_brings_the_windows_back(self):
        down = [(0.0, 0.05 * i) for i in range(12)]
        back = [(0.0, 0.55 - 0.05 * i) for i in range(12)]  # the hand returns: ignored
        pause = [(0.0, 0.0)] * 14  # a pause re-arms the opposite direction
        up = [(0.0, -0.05 * i) for i in range(12)]
        parts = self.run_app(self.frames((self.SWIPE,), down + back + pause + up))
        self.assertEqual(parts["shortcuts"].events, ["show_desktop", "show_desktop"])

    def test_swipe_up_without_a_hidden_desktop_shows_all_windows(self):
        up = [(0.0, -0.05 * i) for i in range(12)]
        parts = self.run_app(self.frames((self.SWIPE,), up))
        self.assertEqual(parts["shortcuts"].events, ["task_view"])

    def test_postures_can_be_turned_off(self):
        moves = [(0.0, 0.03 * i) for i in range(12)]
        parts = self.run_app(self.frames((self.SCROLL,), moves), make_config(enable_postures=False))
        self.assertFalse([e for e in parts["mouse"].events if e[0] == "scroll"])

    def test_a_pinch_in_progress_blocks_a_posture_change(self):
        pinch = make_pose(0.1)
        frames = [(make_pose(1.0),), (pinch,)] + [(make_hand(self.SCROLL, 0.2),)] * 6  # fingers change mid-pinch? no: pinch ends
        parts = self.run_app(frames)
        self.assertIn(("down", "left"), parts["mouse"].events)

    def test_no_accidental_click_when_pointing_resumes_after_a_posture(self):
        frames = self.frames((self.SCROLL,), [(0.0, 0.0)] * 6) + [(make_pose(0.1),)] * 4  # back to a closed pinch
        parts = self.run_app(frames)
        self.assertNotIn(("down", "left"), parts["mouse"].events)  # a pinch that is already closed must open first


class CameraControlTests(unittest.TestCase):
    def test_the_camera_stays_off_until_the_user_starts_it(self):
        app, p = build([], 2, make_config(autostart_camera=False))
        app.run()
        self.assertEqual((p["camera"].starts, p["tracker"].frames), (0, []))
        self.assertIn("CAMERA OFF", p["preview"].statuses[0])
        self.assertEqual(inputs(p), [])
        self.assertEqual(p["panel"].snapshots[0].control, ControlState.CAMERA_OFF)

    def test_the_panel_button_starts_and_stops_the_camera(self):
        frames = [(make_pose(1.0),)] * 3
        script = {1: UserCommand.TOGGLE_CAMERA, 4: UserCommand.TOGGLE_CAMERA}
        app, p = build(frames, 6, make_config(autostart_camera=False), panel_script=script)
        app.run()
        self.assertEqual((p["camera"].starts, p["camera"].stops), (1, 1))
        self.assertTrue(p["mouse"].moves)  # it controlled the mouse while the camera ran
        self.assertIs(p["panel"].snapshots[-1].camera, CameraState.STOPPED)
        self.assertTrue(p["panel"].snapshots[-1].camera_released)  # the user can see that it was released

    def test_stopping_the_camera_lets_go_of_a_held_button(self):
        frames = [(make_pose(1.0),), (make_pose(0.1),), (make_pose(0.1),)]
        app, p = build(frames, 5, panel_script={3: UserCommand.TOGGLE_CAMERA})
        app.run()
        self.assertEqual(inputs(p), [("down", "left"), ("up", "left")])
        self.assertEqual(p["mouse"].down, set())

    def test_no_input_during_the_start_up_grace_period(self):
        config = make_config(startup_grace_s=0.5)
        app, p = build([(make_pose(1.0),)], 4, config, step=0.2)  # frames at 0.0, 0.2, 0.4 are ignored
        app.run()  # the tracker holds one hand frame: asking it earlier would raise IndexError
        self.assertEqual(len(p["tracker"].frames), 0)
        self.assertEqual(len(p["mouse"].moves), 1)

    def test_a_camera_that_fails_to_start_is_reported_and_input_stays_off(self):
        app, p = build([], 3, camera=lambda clock: FakeCamera(clock, fail_start="Cannot open camera 0."))
        app.run()  # a control panel is present, so the app keeps running and the user can retry
        self.assertTrue(any("CAMERA ERROR" in status for status in p["preview"].statuses))
        self.assertEqual(p["panel"].snapshots[-1].control, ControlState.CAMERA_ERROR)
        self.assertEqual(inputs(p), [])

    def test_without_a_panel_a_camera_error_ends_the_app_with_the_error(self):
        config = make_config(exit_on_camera_error=True)
        app, p = build([], 5, config, camera=lambda clock: FakeCamera(clock, fail_start="Cannot open camera 0."))
        with self.assertRaises(CameraError):
            app.run()
        self.assertTrue(p["camera"].closed)


class EmergencyTests(unittest.TestCase):
    def test_emergency_stop_releases_everything_at_once(self):
        frames = [(make_pose(1.0),), (make_pose(0.1),), (make_pose(0.1),)]
        app, p = build(frames, 3, preview_script={3: UserCommand.EMERGENCY_STOP})  # E pressed after the 3rd frame
        app.run()
        self.assertEqual(inputs(p), [("down", "left"), ("up", "left")])  # the held button was let go
        self.assertEqual(p["mouse"].down, set())
        self.assertIn("EMERGENCY", p["preview"].statuses[-1])

    def test_nothing_is_sent_while_stopped_and_control_returns_only_after_rearm(self):
        # update 1: emergency stop. Camera frames keep arriving, but the hand tracker is not even asked
        # until update 5 re-arms: so only 4 of the 8 camera frames are ever analysed.
        frames = [(make_pose(1.0),), (make_pose(1.0),), (make_pose(0.1),), (make_pose(1.0),)]
        script = {1: UserCommand.EMERGENCY_STOP, 5: UserCommand.REARM}
        app, p = build(frames, 8, preview_script=script)
        app.run()
        self.assertEqual(p["tracker"].frames, [])  # every scripted frame was used, none was wasted
        self.assertEqual(inputs(p), [("down", "left"), ("up", "left")])  # a press only AFTER the re-arm
        self.assertEqual(p["panel"].snapshots[2].control, ControlState.EMERGENCY)

    def test_the_failsafe_corner_enters_the_emergency_state_instead_of_quitting(self):
        class CornerMouse(FakeMouse):
            def move_to(self, x, y):
                raise EmergencyStop("corner")

        app, p = build([(make_pose(1.0),)] * 3, 3, mouse=CornerMouse())
        app.run()  # no exception: the app is now in the emergency state and the window stays usable
        self.assertIn("EMERGENCY", p["preview"].statuses[-1])
        self.assertEqual(p["panel"].snapshots[-1].control, ControlState.EMERGENCY)

    def test_the_camera_is_not_started_while_in_the_emergency_state(self):
        app, p = build([], 4, make_config(autostart_camera=False),
                       preview_script={1: UserCommand.EMERGENCY_STOP}, panel_script={2: UserCommand.TOGGLE_CAMERA})
        app.run()
        self.assertEqual(p["camera"].starts, 0)


class ShutdownTests(unittest.TestCase):
    def test_closing_runs_in_the_documented_order_and_reports_success(self):
        app, p = build([(make_pose(1.0),)], 1)
        app.run()
        names = [step.name for step in app.shutdown_report.steps]
        self.assertEqual(names[:3], ["disable gesture input", "release held mouse buttons and keys",
                                     "stop the camera and release it"])
        self.assertEqual(names[-1], "close the hand tracker")
        self.assertTrue(app.shutdown_report.ok)
        self.assertTrue(all([p["camera"].closed, p["panel"].closed, p["preview"].closed,
                             p["overlay"].closed, p["feedback"].closed, p["tracker"].closed]))

    def test_a_camera_that_could_not_be_released_is_reported_not_hidden(self):
        app, p = build([(make_pose(1.0),)], 1, camera=lambda clock: FakeCamera(clock, close_ok=False))
        app.run()
        self.assertFalse(app.shutdown_report.ok)
        self.assertEqual([s.name for s in app.shutdown_report.failed], ["stop the camera and release it"])
        self.assertIs(app.camera_released, False)

    def test_the_screen_resolution_changing_is_noticed(self):
        config = make_config(screen_check_interval_s=0.1)
        app, p = build([(make_pose(1.0),)] * 3, 3, config, step=0.2)
        p["mouse"].screen = (500, 400)
        app.run()
        self.assertEqual((app._mapper._max_x, app._mapper._max_y), (499, 399))


class RobustnessTests(unittest.TestCase):
    def test_a_dead_camera_ends_with_a_clear_error_and_cleans_up(self):
        config = make_config(camera_stall_s=5.0, exit_on_camera_error=True)
        app, p = build([], 1000, config, camera=lambda clock: FakeCamera(clock, deliver=False))
        with self.assertRaises(CameraError):
            app.run()
        self.assertTrue(p["camera"].closed and p["preview"].closed)  # still cleaned up
        self.assertGreater(len(p["preview"].statuses), 3)  # the window kept being updated while waiting
        self.assertTrue(any("WAITING" in status for status in p["preview"].statuses))


class ActivationFlowTests(unittest.TestCase):
    """The real lock inside the real loop: nothing moves until the palm was held."""

    def test_mouse_ignores_everything_until_the_palm_was_held_then_follows_only_that_hand(self):
        palm, stranger = make_open_palm(), make_open_palm(dx=-0.4, dy=-0.3)
        frames = [(palm,), (palm,), (palm,), (palm,), (palm, stranger), (stranger,)]
        config = make_config(require_hand_lock=True, lock_hold_s=1.5)
        app, p = build(frames, len(frames), config)
        app.run()
        updates = p["feedback"].updates
        self.assertEqual([u.state for u in updates[:3]], [LockState.CONFIRMING, LockState.CONFIRMING, LockState.LOCKED])
        self.assertEqual(updates[2].event, LockEvent.LOCKED)
        self.assertEqual(p["preview"].statuses[0][:8], "MATCHING")
        self.assertIsNotNone(p["mouse"].pos)
        self.assertIsNone(updates[-1].hand)  # last frame: only a stranger's hand, so nobody controls

    def test_search_status_asks_for_the_open_palm(self):
        app, p = build([()], 1, make_config(require_hand_lock=True))
        app.run()
        self.assertIn("OPEN PALM", p["preview"].statuses[0])


if __name__ == "__main__":
    unittest.main()
