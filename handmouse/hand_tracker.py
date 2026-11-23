# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Hand-tracking adapter built on MediaPipe (model files ship inside the package: offline).

Only the MediaPipe *Hands* model is used. No face, pose or body model is ever
loaded, and only hand landmarks leave this module.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Iterable, Protocol, Tuple

from .config import Config
from .domain import HandPose, Point
from .errors import TrackerError
from .model_locator import MODEL_NAME, ModelFile, find_model

logger = logging.getLogger(__name__)


class HandTracker(Protocol):
    """Anything that can find hands in a BGR frame (empty tuple if none)."""

    def detect(self, frame_bgr: Any) -> Tuple[HandPose, ...]: ...

    def close(self) -> None: ...


class LegacyMediaPipeHandTracker:
    """Tracks hands with the old `mediapipe.solutions` API (mediapipe up to 0.10.30, model inside the package)."""

    def __init__(self, config: Config) -> None:
        try:
            import cv2
            import mediapipe as mp
        except ImportError as exc:
            raise TrackerError(
                "MediaPipe/OpenCV are not installed. Run: pip install -r requirements.txt"
            ) from exc
        if not hasattr(mp, "solutions"):
            raise TrackerError("This MediaPipe version no longer has the old hand API.")
        self._cv2 = cv2
        self._hands = mp.solutions.hands.Hands(
            static_image_mode=False,
            max_num_hands=config.max_hands,
            model_complexity=config.model_complexity,
            min_detection_confidence=config.min_detection_confidence,
            min_tracking_confidence=config.min_tracking_confidence,
        )

    def detect(self, frame_bgr: Any) -> Tuple[HandPose, ...]:
        height, width = frame_bgr.shape[:2]
        rgb = self._cv2.cvtColor(frame_bgr, self._cv2.COLOR_BGR2RGB)
        rgb.flags.writeable = False  # lets MediaPipe avoid an internal copy
        result = self._hands.process(rgb)
        if not result.multi_hand_landmarks:
            return ()
        aspect = width / height
        return tuple(
            HandPose(tuple(Point(lm.x, lm.y) for lm in hand.landmark), aspect_ratio=aspect)
            for hand in result.multi_hand_landmarks
        )

    def close(self) -> None:
        self._hands.close()


def poses_from_landmarks(landmark_lists: Iterable[Any], aspect_ratio: float) -> Tuple[HandPose, ...]:
    """Turn the tracker's landmark lists (objects with .x and .y) into hand poses. Pure."""
    return tuple(
        HandPose(tuple(Point(lm.x, lm.y) for lm in landmarks), aspect_ratio=aspect_ratio)
        for landmarks in landmark_lists
    )


class MediaPipeTasksHandTracker:
    """Hand tracking with the maintained MediaPipe Tasks API and a local model file. Nothing is downloaded."""

    def __init__(self, config: Config, model: ModelFile) -> None:
        try:
            import cv2
            import mediapipe as mp
            from mediapipe.tasks.python import BaseOptions, vision
        except ImportError as exc:
            raise TrackerError(
                "MediaPipe/OpenCV are not installed. Run: pip install -r requirements.txt"
            ) from exc
        self._cv2, self._mp = cv2, mp
        options = vision.HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(model.path)),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=config.max_hands,
            min_hand_detection_confidence=config.min_detection_confidence,
            min_hand_presence_confidence=config.min_tracking_confidence,
            min_tracking_confidence=config.min_tracking_confidence,
        )
        try:
            self._landmarker = vision.HandLandmarker.create_from_options(options)
        except Exception as exc:  # a corrupt or incompatible model file
            raise TrackerError(f"The hand model could not be loaded ({type(exc).__name__}).") from exc
        self._last_timestamp_ms = 0

    def detect(self, frame_bgr: Any) -> Tuple[HandPose, ...]:
        height, width = frame_bgr.shape[:2]
        rgb = self._cv2.cvtColor(frame_bgr, self._cv2.COLOR_BGR2RGB)
        image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
        timestamp = max(self._last_timestamp_ms + 1, int(time.monotonic() * 1000))  # must strictly increase
        self._last_timestamp_ms = timestamp
        result = self._landmarker.detect_for_video(image, timestamp)
        return poses_from_landmarks(result.hand_landmarks, width / height)

    def close(self) -> None:
        self._landmarker.close()


def create_hand_tracker(config: Config) -> HandTracker:
    """The Tasks API with a local model if there is one; otherwise the old API if this MediaPipe still has it."""
    model = find_model(config)
    if model is not None:
        return MediaPipeTasksHandTracker(config, model)
    try:
        import mediapipe as mp
    except ImportError as exc:
        raise TrackerError("MediaPipe is not installed. Run: pip install -r requirements.txt") from exc
    if hasattr(mp, "solutions"):
        logger.warning("No %s found: using the old MediaPipe hand API (it was removed in mediapipe 0.10.31). "
                       "See docs/MODEL_INSTALL.md.", MODEL_NAME)
        return LegacyMediaPipeHandTracker(config)
    raise TrackerError(
        f"The hand model {MODEL_NAME} was not found. Put it in the 'models' folder next to the program "
        "(see docs/MODEL_INSTALL.md): it is not downloaded automatically, on purpose."
    )
