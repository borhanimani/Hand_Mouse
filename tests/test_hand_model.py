# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""The hand-model adapter: conversion, locating and checking the model file, and the real MediaPipe import."""

import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from handmouse.config import Config
from handmouse.errors import TrackerError
from handmouse.hand_tracker import (LegacyMediaPipeHandTracker, create_hand_tracker, poses_from_landmarks)
from handmouse.model_locator import CHECKSUM_NAME, ENV_VARIABLE, MODEL_NAME, find_model, sha256_of

try:
    import mediapipe
    HAS_MEDIAPIPE = True
    HAS_LEGACY_API = hasattr(mediapipe, "solutions")
except Exception:  # not installed
    HAS_MEDIAPIPE = HAS_LEGACY_API = False


def landmarks(count=21, x=0.5, y=0.5):
    return [SimpleNamespace(x=x + i * 0.001, y=y, z=0.0) for i in range(count)]


class ConversionTests(unittest.TestCase):
    def test_landmark_lists_become_hand_poses_with_the_image_aspect(self):
        poses = poses_from_landmarks([landmarks(), landmarks(x=0.1)], 16 / 9)
        self.assertEqual(len(poses), 2)
        self.assertAlmostEqual(poses[0].aspect_ratio, 16 / 9)
        self.assertAlmostEqual(poses[1].landmarks[0].x, 0.1)

    def test_no_hands_gives_an_empty_tuple(self):
        self.assertEqual(poses_from_landmarks([], 1.0), ())


class ModelLocatorTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.model = Path(self.dir.name) / MODEL_NAME
        self.model.write_bytes(b"not a real model, just bytes for the checksum")
        os.environ.pop(ENV_VARIABLE, None)

    def tearDown(self):
        os.environ.pop(ENV_VARIABLE, None)

    def test_an_explicit_path_is_used_and_hashed(self):
        found = find_model(Config(hand_model_path=str(self.model)))
        self.assertEqual((found.path, found.checksum_verified), (self.model, False))
        self.assertEqual(found.sha256, hashlib.sha256(self.model.read_bytes()).hexdigest())
        self.assertEqual(found.sha256, sha256_of(self.model))

    def test_a_matching_checksum_file_verifies_the_model(self):
        self.model.with_name(CHECKSUM_NAME).write_text(sha256_of(self.model) + "  " + MODEL_NAME)
        self.assertTrue(find_model(Config(hand_model_path=str(self.model))).checksum_verified)

    def test_a_wrong_checksum_is_refused(self):
        self.model.with_name(CHECKSUM_NAME).write_text("0" * 64)
        with self.assertRaises(TrackerError):
            find_model(Config(hand_model_path=str(self.model)))

    def test_a_missing_explicit_file_is_an_error_not_a_silent_fallback(self):
        with self.assertRaises(TrackerError):
            find_model(Config(hand_model_path=str(self.model) + ".missing"))

    def test_the_environment_variable_works_too(self):
        os.environ[ENV_VARIABLE] = str(self.model)
        self.assertEqual(find_model(Config()).path, self.model)


@unittest.skipUnless(HAS_MEDIAPIPE and not HAS_LEGACY_API, "needs a modern MediaPipe (no old solutions API)")
class RealModernMediaPipeTests(unittest.TestCase):
    """Runs the real installed MediaPipe. There is no model file here, so detection itself is not tested."""

    def setUp(self):
        os.environ.pop(ENV_VARIABLE, None)
        self.empty = tempfile.TemporaryDirectory()
        self.addCleanup(self.empty.cleanup)
        self.cwd = os.getcwd()
        os.chdir(self.empty.name)  # so no models/ folder is found
        self.addCleanup(os.chdir, self.cwd)

    def test_without_a_model_file_the_error_says_what_to_do_and_nothing_is_downloaded(self):
        import handmouse.model_locator as locator
        original = locator._search_locations
        locator._search_locations = lambda config: []
        self.addCleanup(setattr, locator, "_search_locations", original)
        with self.assertRaises(TrackerError) as raised:
            create_hand_tracker(Config())
        self.assertIn(MODEL_NAME, str(raised.exception))

    def test_a_corrupt_model_file_is_rejected_with_a_clear_error(self):
        bad = Path(self.empty.name) / MODEL_NAME
        bad.write_bytes(b"this is not a tflite model")
        with self.assertRaises(TrackerError) as raised:
            create_hand_tracker(Config(hand_model_path=str(bad)))
        self.assertIn("could not be loaded", str(raised.exception))

    def test_the_old_api_adapter_refuses_clearly_when_this_mediapipe_no_longer_has_it(self):
        with self.assertRaises(TrackerError):
            LegacyMediaPipeHandTracker(Config())


if __name__ == "__main__":
    unittest.main()
