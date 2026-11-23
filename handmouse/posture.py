# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Hand postures: which fingers are stretched decides what the hand is doing.

  POINTING  default: the cursor follows the index finger, pinches click and drag
  SCROLL    index + middle finger stretched and together (ring, pinky curled)
  ZOOM      index + middle finger stretched and apart, like a "V"
  SWIPE     index + middle + ring finger stretched and side by side (pinky curled)

Postures are told apart by the fingers (not by the thumb), so they never clash
with the thumb-based pinch clicks. Everything has hysteresis and a short hold
time, so a passing finger position does not change the mode. Pure logic.
"""

from __future__ import annotations

from enum import Enum
from typing import Dict, Optional

from .config import Config
from .domain import HandPose, Landmark

_EPSILON = 1e-6
_FINGERS = {
    "index": (Landmark.INDEX_PIP, Landmark.INDEX_TIP),
    "middle": (Landmark.MIDDLE_PIP, Landmark.MIDDLE_TIP),
    "ring": (Landmark.RING_PIP, Landmark.RING_TIP),
    "pinky": (Landmark.PINKY_PIP, Landmark.PINKY_TIP),
}


class Posture(Enum):
    POINTING = "pointing"
    SCROLL = "scroll"
    ZOOM = "zoom"
    SWIPE = "swipe"


class FingerStates:
    """Is each finger stretched? Uses two thresholds so a half-bent finger keeps its last state."""

    def __init__(self, extended_ratio: float, curled_ratio: float) -> None:
        self._extended = extended_ratio
        self._curled = curled_ratio
        self._state: Dict[str, bool] = {name: False for name in _FINGERS}

    def update(self, pose: HandPose) -> Dict[str, bool]:
        for name, (pip, tip) in _FINGERS.items():
            reach_pip = pose.distance(Landmark.WRIST, pip)
            if reach_pip < _EPSILON:
                continue
            ratio = pose.distance(Landmark.WRIST, tip) / reach_pip  # >1: the tip is beyond the middle joint
            if ratio >= self._extended:
                self._state[name] = True
            elif ratio <= self._curled:
                self._state[name] = False
        return dict(self._state)

    def reset(self) -> None:
        self._state = {name: False for name in _FINGERS}


class PostureEngine:
    def __init__(self, config: Config) -> None:
        self._fingers = FingerStates(config.finger_extended_ratio, config.finger_curled_ratio)
        self._enter_s = config.posture_enter_s
        self._exit_s = config.posture_exit_s
        self._together = config.two_finger_together_max
        self._apart = config.two_finger_apart_min
        self._zoom_exit = config.zoom_exit_gap
        self._swipe_together = config.three_finger_together_max
        self._stable = Posture.POINTING
        self._pending: Optional[Posture] = None
        self._since = 0.0

    @property
    def stable(self) -> Posture:
        return self._stable

    def update(self, pose: HandPose, now: float, busy: bool) -> Posture:
        """The current posture. While `busy` (a click or drag is in progress) it cannot change."""
        candidate = self._classify(pose)
        if busy or candidate is self._stable:
            self._pending = None
            return self._stable
        if candidate is not self._pending:
            self._pending, self._since = candidate, now
        needed = self._exit_s if candidate is Posture.POINTING else self._enter_s
        if now - self._since >= needed:
            self._stable, self._pending = candidate, None
        return self._stable

    def reset(self) -> None:
        self._fingers.reset()
        self._stable, self._pending = Posture.POINTING, None

    def _classify(self, pose: HandPose) -> Posture:
        fingers = self._fingers.update(pose)
        palm = pose.palm_size
        if palm < _EPSILON or not (fingers["index"] and fingers["middle"]) or fingers["pinky"]:
            return Posture.POINTING
        gap_index_middle = pose.distance(Landmark.INDEX_TIP, Landmark.MIDDLE_TIP) / palm
        if fingers["ring"]:
            gap_middle_ring = pose.distance(Landmark.MIDDLE_TIP, Landmark.RING_TIP) / palm
            together = max(gap_index_middle, gap_middle_ring) <= self._swipe_together
            return Posture.SWIPE if together else Posture.POINTING
        return self._two_finger_posture(gap_index_middle)

    def _two_finger_posture(self, gap: float) -> Posture:
        if self._stable is Posture.ZOOM:  # while zooming, only nearly touching fingers end it
            return Posture.SCROLL if gap <= self._zoom_exit else Posture.ZOOM
        if gap <= self._together:
            return Posture.SCROLL
        if gap >= self._apart:
            return Posture.ZOOM
        return Posture.SCROLL if self._stable is Posture.SCROLL else Posture.POINTING  # in between: undecided
