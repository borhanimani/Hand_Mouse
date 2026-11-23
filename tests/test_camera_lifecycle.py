# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Camera lifecycle tests with fake capture devices (no real camera needed).

These prove the state machine and the release rules. They do NOT prove anything
about a real driver: that needs the manual checks listed in docs/SECURITY_AUDIT.md.
"""

import threading
import time
import unittest

from handmouse.camera import Camera, CameraState
from handmouse.config import Config
from handmouse.errors import CameraError


class Frame:
    shape = (4, 4, 3)


def wait_for(condition, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.002)
    return False


class FakeCapture:
    """A device that records misuse: release() while read() is running, or releasing twice."""

    def __init__(self, behaviour="frames", release_fails=False):
        self.behaviour, self.release_fails = behaviour, release_fails
        self.release_calls, self.violations = 0, 0
        self.reading = False
        self.read_started, self.unblock = threading.Event(), threading.Event()

    def read(self):
        self.reading = True
        try:
            self.read_started.set()
            if self.behaviour == "frames":
                time.sleep(0.001)
                return True, Frame()
            if self.behaviour == "no_frames":
                time.sleep(0.005)
                return False, None
            if self.behaviour == "invalid":
                time.sleep(0.001)
                return True, None
            if self.behaviour == "raise":
                raise RuntimeError("driver exploded")
            if self.behaviour == "block":
                self.unblock.wait(5)
                return True, Frame()
            raise AssertionError(self.behaviour)
        finally:
            self.reading = False

    def release(self):
        if self.reading:
            self.violations += 1  # a release in the middle of a read would be a race
        self.release_calls += 1
        if self.release_fails:
            raise RuntimeError("release failed")


def camera_for(*captures, **config):
    queue = list(captures)
    return Camera(Config(**config), capture_factory=lambda cfg: queue.pop(0))


def camera_threads():
    return [t for t in threading.enumerate() if t.name == "camera-reader"]


class LifecycleTests(unittest.TestCase):
    def tearDown(self):
        for thread in camera_threads():
            thread.join(2.0)

    def test_start_read_stop_releases_the_device_exactly_once(self):
        capture = FakeCapture()
        camera = camera_for(capture)
        self.assertEqual(camera.state, CameraState.STOPPED)
        self.assertTrue(camera.start())
        self.assertIsNotNone(camera.read(timeout=2.0))
        self.assertEqual(camera.state, CameraState.RUNNING)
        self.assertTrue(camera.stop(timeout=2.0))
        self.assertEqual((camera.state, camera.released), (CameraState.STOPPED, True))
        self.assertEqual((capture.release_calls, capture.violations), (1, 0))
        self.assertEqual(camera_threads(), [])

    def test_repeated_start_and_stop_leaves_nothing_behind(self):
        captures = [FakeCapture() for _ in range(15)]
        camera = camera_for(*captures)
        for capture in captures:
            self.assertTrue(camera.start())
            self.assertIsNotNone(camera.read(timeout=2.0))
            self.assertTrue(camera.stop(timeout=2.0))
            self.assertEqual((capture.release_calls, capture.violations), (1, 0))
            self.assertEqual(camera_threads(), [])
        self.assertEqual(camera.state, CameraState.STOPPED)

    def test_starting_twice_does_not_create_a_second_thread(self):
        camera = camera_for(FakeCapture())
        self.assertTrue(camera.start())
        self.assertFalse(camera.start())
        self.assertEqual(len(camera_threads()), 1)
        self.assertTrue(camera.stop(timeout=2.0))

    def test_stopping_a_stopped_camera_is_harmless(self):
        camera = camera_for()
        self.assertTrue(camera.stop())
        self.assertTrue(camera.close())

    def test_only_one_camera_session_can_exist_at_a_time(self):
        first, second = FakeCapture(), FakeCapture()
        a, b = camera_for(first), camera_for(second)
        self.assertTrue(a.start())
        self.assertFalse(b.start())
        self.assertEqual(b.state, CameraState.ERROR)
        self.assertTrue(a.stop(timeout=2.0))
        self.assertTrue(b.start())  # allowed again once the first one let go
        self.assertTrue(b.stop(timeout=2.0))


class FailureTests(unittest.TestCase):
    def tearDown(self):
        for thread in camera_threads():
            thread.join(2.0)

    def test_a_camera_that_cannot_be_opened_is_reported_and_can_be_retried(self):
        def broken_factory(config):
            raise CameraError("Cannot open camera 0.")

        camera = Camera(Config(), capture_factory=broken_factory)
        camera.start()
        self.assertTrue(wait_for(lambda: camera.state is CameraState.ERROR))
        self.assertEqual((camera.error_message, camera.released), ("Cannot open camera 0.", None))
        with self.assertRaises(CameraError):
            camera.read(timeout=0.1)
        good = FakeCapture()
        camera._factory = lambda config: good
        self.assertTrue(camera.start())
        self.assertIsNotNone(camera.read(timeout=2.0))
        self.assertTrue(camera.stop(timeout=2.0))

    def test_a_disconnected_camera_ends_in_error_and_is_released(self):
        capture = FakeCapture("no_frames")
        camera = camera_for(capture, camera_stall_s=0.1)
        camera.start()
        self.assertTrue(wait_for(lambda: camera.state is CameraState.ERROR))
        self.assertIn("stopped delivering", camera.error_message)
        self.assertEqual((capture.release_calls, camera.released), (1, True))

    def test_invalid_frames_end_in_error(self):
        camera = camera_for(FakeCapture("invalid"))
        camera.start()
        self.assertTrue(wait_for(lambda: camera.state is CameraState.ERROR))
        self.assertIn("invalid frames", camera.error_message)

    def test_an_exception_from_the_driver_is_reported_without_crashing_and_releases(self):
        capture = FakeCapture("raise")
        camera = camera_for(capture)
        camera.start()
        self.assertTrue(wait_for(lambda: camera.state is CameraState.ERROR))
        self.assertIn("RuntimeError", camera.error_message)
        self.assertEqual((capture.release_calls, camera.released), (1, True))

    def test_a_release_that_fails_is_reported_not_hidden(self):
        capture = FakeCapture(release_fails=True)
        camera = camera_for(capture)
        camera.start()
        camera.read(timeout=2.0)
        self.assertFalse(camera.stop(timeout=2.0))
        self.assertEqual((camera.state, camera.released), (CameraState.ERROR, False))
        self.assertIn("could not be released", camera.error_message)


class ShutdownRaceTests(unittest.TestCase):
    def tearDown(self):
        for thread in camera_threads():
            thread.join(3.0)

    def test_shutdown_during_start_up_releases_once_the_driver_returns(self):
        gate, capture = threading.Event(), FakeCapture()

        def slow_factory(config):
            gate.wait(5)
            return capture

        camera = Camera(Config(), capture_factory=slow_factory)
        camera.start()
        self.assertFalse(camera.stop(timeout=0.1))  # still opening: not stopped yet, and we say so
        self.assertEqual(camera.state, CameraState.STOPPING)
        self.assertFalse(camera.start())  # no second session while the first is still opening
        gate.set()
        self.assertTrue(wait_for(lambda: camera.state is CameraState.STOPPED))
        self.assertEqual((capture.release_calls, capture.violations, camera.released), (1, 0, True))

    def test_a_blocked_read_is_never_released_underneath(self):
        capture = FakeCapture("block")
        camera = camera_for(capture)
        camera.start()
        self.assertTrue(capture.read_started.wait(2))
        self.assertFalse(camera.stop(timeout=0.1))  # the driver call is stuck: reported as not released
        self.assertEqual((capture.release_calls, camera.state), (0, CameraState.STOPPING))
        self.assertIsNone(camera.released)
        capture.unblock.set()  # the driver finally returns
        self.assertTrue(wait_for(lambda: camera.state is CameraState.STOPPED))
        self.assertEqual((capture.release_calls, capture.violations, camera.released), (1, 0, True))

    def test_close_during_active_capture(self):
        capture = FakeCapture()
        camera = camera_for(capture)
        camera.start()
        camera.read(timeout=2.0)
        self.assertTrue(camera.close(timeout=2.0))
        self.assertEqual((capture.release_calls, capture.violations), (1, 0))


if __name__ == "__main__":
    unittest.main()
