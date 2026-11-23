# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Gesture recognition: turns a HandPose into mouse actions. Pure logic, fully unit-testable.

  index + thumb pinch   press the left button; release it when the pinch opens
                        (quick pinch = click, pinch + move = drag)
  two quick pinches     double click (at the spot of the first one)
  thumb + pinky pinch   right click

Distances are divided by the palm size, and the thresholds grow a little for a
far hand, because a far hand has fewer pixels and noisier fingertips.
"""

from __future__ import annotations

import math
from enum import Enum
from typing import List, Optional, Tuple

from .config import Config
from .distance import distance_factor
from .domain import CursorMode, GestureResult, HandPose, Landmark, MouseAction, Point

_EPSILON = 1e-6
_FIRM_FACTOR = 1.15  # while dragging, the pinch counts as "firm" up to this x close ratio
_DOUBLE_CLICK_RADIUS_PALMS = 0.7  # 2nd pinch must be this close to the 1st (in palm sizes)


class PinchEdge(Enum):
    NONE = "none"
    CLOSED = "closed"
    OPENED = "opened"


class PinchLatch:
    """Detects when a pinch closes and opens, with hysteresis to stop flicker.

    It closes when the ratio falls to the close threshold and only re-opens when
    it rises to the open threshold. Values in between keep the previous state.
    """

    def __init__(self) -> None:
        self._closed = False
        self._blocked = False  # after a forced release, wait for the pinch to open first

    def update(self, ratio: float, close: float, open_: float) -> PinchEdge:
        if self._closed:
            if ratio >= open_:
                self._closed = False
                return PinchEdge.OPENED
            return PinchEdge.NONE
        if self._blocked:
            if ratio >= open_:
                self._blocked = False
            return PinchEdge.NONE
        if ratio <= close:
            self._closed = True
            return PinchEdge.CLOSED
        return PinchEdge.NONE

    @property
    def is_closed(self) -> bool:
        return self._closed

    def force_open(self) -> None:
        self._closed = False
        self._blocked = True


class GestureRecognizer:
    def __init__(self, config: Config) -> None:
        self._close = config.pinch_close_ratio
        self._open = config.pinch_open_ratio
        self._hold = config.cursor_hold_ratio
        self._far_gain = config.pinch_far_gain
        self._near, self._far = config.near_palm_size, config.far_palm_size
        self._ratio_alpha = config.ratio_smoothing
        self._cooldown = config.click_cooldown_s
        self._double_window = config.double_click_window_s
        self._drag_threshold = config.drag_threshold_palms
        self._max_press = config.max_press_s
        self._aim = config.aim_ratio
        self._closing_speed = config.closing_speed_palms
        self._closing_freeze_s = config.closing_freeze_s
        self._clear_state()

    # ---------------------------------------------------------------- state

    def reset(self) -> Tuple[MouseAction, ...]:
        """Forget all state (the hand disappeared or changed posture). Returns actions still owed.

        Afterwards a pinch that is already closed does not count: it must open first.
        """
        pending = (MouseAction.LEFT_UP,) if self._pressed else ()
        self._clear_state()
        self._left.force_open()
        self._right.force_open()
        return pending

    def _clear_state(self) -> None:
        self._left = PinchLatch()
        self._right = PinchLatch()
        self._left_ratio: Optional[float] = None
        self._right_ratio: Optional[float] = None
        self._pressed = False
        self._dragging = False
        self._press_at = -math.inf
        self._press_tip: Optional[Point] = None
        self._last_press_at = -math.inf
        self._last_press_tip: Optional[Point] = None
        self._last_event_at = -math.inf
        self._previous_closeness: Optional[float] = None
        self._closing_until = -math.inf

    # --------------------------------------------------------------- update

    def update(self, pose: HandPose, now: float) -> GestureResult:
        """Analyse one frame. `now` is a monotonic time in seconds (injected for testing)."""
        pointer = pose.point(Landmark.INDEX_TIP)
        palm = pose.palm_size
        if palm < _EPSILON:  # degenerate detection: do nothing, keep the cursor still
            return GestureResult(pointer, self.reset(), CursorMode.FREEZE, False)

        scale = 1.0 + self._far_gain * distance_factor(palm, self._near, self._far)
        close, open_, hold = self._close * scale, self._open * scale, self._hold * scale
        self._left_ratio = left = self._smooth(self._left_ratio, pose.distance(Landmark.THUMB_TIP, Landmark.INDEX_TIP) / palm)
        self._right_ratio = right = self._smooth(self._right_ratio, pose.distance(Landmark.THUMB_TIP, Landmark.PINKY_TIP) / palm)

        closeness = min(left, right)
        closing = self._is_closing(closeness, self._aim * scale, now)

        actions: List[MouseAction] = []
        self._release_if_stuck(now, actions)
        left_edge = self._left.update(left, close, open_)
        right_edge = self._right.update(right, close, open_)
        left_edge, right_edge = self._resolve_conflict(left_edge, right_edge, left, right)

        self._handle_left(left_edge, pose, pointer, palm, now, actions)
        if right_edge is PinchEdge.CLOSED and now - self._last_event_at >= self._cooldown:
            self._last_event_at = now
            actions.append(MouseAction.RIGHT_CLICK)
        self._detect_drag(pose, palm)

        pinching = self._pressed or self._left.is_closed or self._right.is_closed
        mode = self._cursor_mode(left, right, close, hold, closing)
        return GestureResult(pointer, tuple(actions), mode, self._pressed, pinching, closeness, self._aim * scale)

    # ------------------------------------------------------------- internals

    def _smooth(self, previous: Optional[float], raw: float) -> float:
        return raw if previous is None else previous + self._ratio_alpha * (raw - previous)

    def _resolve_conflict(self, left_edge: PinchEdge, right_edge: PinchEdge, left: float, right: float):
        """Only one button at a time: the closer pinch wins; no right click while the left is held."""
        if right_edge is PinchEdge.CLOSED and (self._pressed or left_edge is PinchEdge.CLOSED and left <= right):
            self._right.force_open()
            right_edge = PinchEdge.NONE
        elif left_edge is PinchEdge.CLOSED and right_edge is PinchEdge.CLOSED:
            self._left.force_open()
            left_edge = PinchEdge.NONE
        return left_edge, right_edge

    def _handle_left(self, edge: PinchEdge, pose: HandPose, pointer: Point, palm: float,
                     now: float, actions: List[MouseAction]) -> None:
        if edge is PinchEdge.CLOSED:
            if now - self._last_event_at < self._cooldown:
                return  # too soon after the previous pinch: ignore it (flicker protection)
            self._last_event_at = now
            if self._is_double_click(pose, palm, now):
                actions.append(MouseAction.LEFT_DOUBLE_CLICK)
                self._last_press_at = -math.inf  # a third pinch starts fresh
                return
            actions.append(MouseAction.LEFT_DOWN)
            self._pressed, self._dragging = True, False
            self._press_at, self._press_tip = now, pointer
            self._last_press_at, self._last_press_tip = now, pointer
        elif edge is PinchEdge.OPENED and self._pressed:
            actions.append(MouseAction.LEFT_UP)
            self._pressed = self._dragging = False

    def _is_double_click(self, pose: HandPose, palm: float, now: float) -> bool:
        if self._last_press_tip is None or now - self._last_press_at > self._double_window:
            return False
        moved = pose.distance_to(Landmark.INDEX_TIP, self._last_press_tip) / palm
        return moved <= _DOUBLE_CLICK_RADIUS_PALMS

    def _detect_drag(self, pose: HandPose, palm: float) -> None:
        if self._pressed and not self._dragging and self._press_tip is not None:
            if pose.distance_to(Landmark.INDEX_TIP, self._press_tip) / palm > self._drag_threshold:
                self._dragging = True
                self._last_press_at = -math.inf  # a drag is never half of a double click

    def _release_if_stuck(self, now: float, actions: List[MouseAction]) -> None:
        """Safety net: never keep the button down for longer than max_press_s."""
        if self._pressed and now - self._press_at > self._max_press:
            actions.append(MouseAction.LEFT_UP)
            self._pressed = self._dragging = False
            self._left.force_open()

    def _is_closing(self, closeness: float, aim: float, now: float) -> bool:
        """True for a moment after the fingers start coming together fast (a pinch is starting)."""
        previous, self._previous_closeness = self._previous_closeness, closeness
        if previous is not None and previous - closeness >= self._closing_speed and closeness < aim:
            self._closing_until = now + self._closing_freeze_s
        return now < self._closing_until

    def _cursor_mode(self, left: float, right: float, close: float, hold: float, closing: bool) -> CursorMode:
        if self._pressed and self._dragging:
            return CursorMode.DRAG if left <= close * _FIRM_FACTOR else CursorMode.FREEZE  # loosening: stop
        if self._pressed or closing or min(left, right) < hold:
            return CursorMode.FREEZE
        return CursorMode.FOLLOW
