# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Optional preview window. It shows ONLY the tracked hands on a plain dark background.

The camera image is never displayed (nor even passed to this module), so a face
or body can never appear in the window, for example in a screenshot or screen
recording.
"""

from __future__ import annotations

from typing import Any, Optional, Protocol, Sequence

from .commands import UserCommand

from .cursor_mapper import Region
from .domain import HandPose, Landmark

_BACKGROUND = (28, 22, 18)  # BGR
_DIM, _CYAN, _GREEN, _BLUE, _MAGENTA, _WHITE, _YELLOW = (
    (110, 100, 90), (238, 211, 34), (0, 255, 0), (255, 128, 0), (255, 0, 255), (255, 255, 255), (0, 255, 255),
)
_HAND_BONES = (
    (0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (5, 9), (9, 10), (10, 11),
    (11, 12), (9, 13), (13, 14), (14, 15), (15, 16), (13, 17), (17, 18), (18, 19), (19, 20), (0, 17),
)


class Preview(Protocol):
    def show(self, hands: Sequence[HandPose], controlled: Optional[HandPose],
             region: Optional[Region], status: str) -> UserCommand:
        """Draw one frame. `region` is the part of the image that currently covers the screen."""

    def close(self) -> None: ...


class NullPreview:
    """Used with --no-preview: shows nothing and never issues commands."""

    def show(self, hands: Sequence[HandPose], controlled: Optional[HandPose],
             region: Optional[Region], status: str) -> UserCommand:
        return UserCommand.NONE

    def close(self) -> None:
        pass


class OpenCvPreview:
    """Small OpenCV window. Keys: Q/Esc quit, P/Space pause, C camera on/off, E emergency stop, R re-arm."""

    _QUIT_KEYS = frozenset({ord("q"), 27})
    _PAUSE_KEYS = frozenset({ord("p"), ord(" ")})
    _CAMERA_KEYS = frozenset({ord("c")})
    _EMERGENCY_KEYS = frozenset({ord("e")})
    _REARM_KEYS = frozenset({ord("r")})

    def __init__(self, title: str, width: int, aspect_ratio: float) -> None:
        import cv2
        import numpy

        self._cv2 = cv2
        self._np = numpy
        self._title = title
        self._width = width
        self._height = round(width / aspect_ratio)
        cv2.namedWindow(title, cv2.WINDOW_AUTOSIZE)

    def show(self, hands: Sequence[HandPose], controlled: Optional[HandPose],
             region: Optional[Region], status: str) -> UserCommand:
        cv2 = self._cv2
        canvas = self._np.full((self._height, self._width, 3), _BACKGROUND, dtype=self._np.uint8)
        if region is not None:
            self._draw_region(canvas, region)
        for hand in hands:
            if hand is controlled:
                self._draw_hand(canvas, hand, _CYAN, 2)
                self._draw_fingertips(canvas, hand)
            else:
                self._draw_hand(canvas, hand, _DIM, 1)
        cv2.putText(canvas, status, (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.55, _YELLOW, 1)
        cv2.imshow(self._title, canvas)
        key = cv2.waitKey(1) & 0xFF
        if key in self._QUIT_KEYS or cv2.getWindowProperty(self._title, cv2.WND_PROP_VISIBLE) < 1:
            return UserCommand.QUIT
        if key in self._PAUSE_KEYS:
            return UserCommand.TOGGLE_PAUSE
        if key in self._CAMERA_KEYS:
            return UserCommand.TOGGLE_CAMERA
        if key in self._EMERGENCY_KEYS:
            return UserCommand.EMERGENCY_STOP
        if key in self._REARM_KEYS:
            return UserCommand.REARM
        return UserCommand.NONE

    def close(self) -> None:
        self._cv2.destroyWindow(self._title)

    def _px(self, x: float, y: float):
        return int(x * self._width), int(y * self._height)

    def _draw_region(self, canvas: Any, region: Region) -> None:
        self._cv2.rectangle(canvas, self._px(region.left, region.top), self._px(region.right, region.bottom), _WHITE, 1)

    def _draw_hand(self, canvas: Any, hand: HandPose, color: Any, thickness: int) -> None:
        pts = [self._px(p.x, p.y) for p in hand.landmarks]
        for a, b in _HAND_BONES:
            self._cv2.line(canvas, pts[a], pts[b], color, thickness)
        for point in pts:
            self._cv2.circle(canvas, point, 2, color, -1)

    def _draw_fingertips(self, canvas: Any, hand: HandPose) -> None:
        def px(landmark: Landmark):
            p = hand.point(landmark)
            return self._px(p.x, p.y)

        thumb, index, pinky = px(Landmark.THUMB_TIP), px(Landmark.INDEX_TIP), px(Landmark.PINKY_TIP)
        self._cv2.line(canvas, thumb, index, _GREEN, 1)
        self._cv2.line(canvas, thumb, pinky, _MAGENTA, 1)
        self._cv2.circle(canvas, index, 6, _GREEN, -1)
        self._cv2.circle(canvas, thumb, 6, _BLUE, -1)
        self._cv2.circle(canvas, pinky, 6, _MAGENTA, -1)
