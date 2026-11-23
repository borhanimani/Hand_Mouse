# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Pure data types shared by all layers. No I/O and no third-party imports.

Privacy rule of this project: the only part of a person the program ever
represents is the hand (wrist and fingers). There is no type for a face or body.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum, IntEnum
from typing import Optional, Tuple

LANDMARK_COUNT = 21  # the hand model always reports 21 landmarks


class Landmark(IntEnum):
    """The landmark indices this application uses (hand model numbering)."""

    WRIST = 0
    THUMB_TIP = 4
    INDEX_MCP = 5  # knuckle of the index finger
    INDEX_PIP = 6  # middle joint of the index finger
    INDEX_TIP = 8
    MIDDLE_MCP = 9
    MIDDLE_PIP = 10
    MIDDLE_TIP = 12
    RING_PIP = 14
    RING_TIP = 16
    PINKY_PIP = 18
    PINKY_TIP = 20


@dataclass(frozen=True)
class Point:
    """A position in normalised image coordinates: (0, 0) top-left, (1, 1) bottom-right."""

    x: float
    y: float


@dataclass(frozen=True)
class HandPose:
    """The 21 landmarks of one hand plus the image aspect ratio (width / height).

    The aspect ratio makes distances geometrically correct on non-square frames.
    """

    landmarks: Tuple[Point, ...]
    aspect_ratio: float = 1.0

    def __post_init__(self) -> None:
        if len(self.landmarks) != LANDMARK_COUNT:
            raise ValueError(f"expected {LANDMARK_COUNT} landmarks, got {len(self.landmarks)}")
        if self.aspect_ratio <= 0:
            raise ValueError("aspect_ratio must be positive")

    def point(self, landmark: Landmark) -> Point:
        return self.landmarks[landmark]

    def distance(self, a: Landmark, b: Landmark) -> float:
        """Distance between two landmarks, in units of image height."""
        pa, pb = self.point(a), self.point(b)
        return math.hypot((pa.x - pb.x) * self.aspect_ratio, pa.y - pb.y)

    def distance_to(self, landmark: Landmark, point: Point) -> float:
        """Distance from one of this hand's landmarks to a point, in units of image height."""
        p = self.point(landmark)
        return math.hypot((p.x - point.x) * self.aspect_ratio, p.y - point.y)

    @property
    def palm_size(self) -> float:
        """Reference length used to make distances independent of camera distance."""
        return self.distance(Landmark.WRIST, Landmark.MIDDLE_MCP)


class ClickButton(Enum):
    LEFT = "left"
    RIGHT = "right"


class MouseAction(Enum):
    """What the gesture recognizer asks the mouse to do."""

    LEFT_DOWN = "left_down"  # pinch closed: press and hold (a click, or the start of a drag)
    LEFT_UP = "left_up"  # pinch opened: release
    LEFT_DOUBLE_CLICK = "left_double_click"  # two quick pinches at the same spot
    RIGHT_CLICK = "right_click"


class CursorMode(Enum):
    FOLLOW = "follow"  # the cursor goes where the index finger points
    FREEZE = "freeze"  # keep the cursor still (a pinch is in progress)
    DRAG = "drag"  # button held: the cursor moves with the hand, relative to where it was


@dataclass(frozen=True)
class GestureResult:
    """What the recognizer concluded from one frame."""

    pointer: Point  # where the index fingertip is
    actions: Tuple[MouseAction, ...]  # mouse actions to perform now, in order
    cursor_mode: CursorMode
    pressed: bool  # the left button is currently held down
    pinching: bool = False  # a pinch is closed or in progress (clicks must not be interrupted)
    closeness: float = 1.0  # the closest fingertip pair (thumb-index or thumb-pinky), in palm sizes
    aim_closeness: float = 0.9  # at or above this, the fingers are "apart": the cursor aimed there


class Swipe(Enum):
    LEFT = "left"
    RIGHT = "right"
    UP = "up"
    DOWN = "down"


@dataclass(frozen=True)
class MotionResult:
    """What a scroll, swipe or zoom hand posture asks for on this frame."""

    scroll_x: int = 0  # horizontal wheel notches (positive = right)
    scroll_y: int = 0  # vertical wheel notches (positive = up, like a mouse wheel)
    zoom: int = 0  # zoom steps (positive = zoom in)
    swipe: Optional[Swipe] = None
