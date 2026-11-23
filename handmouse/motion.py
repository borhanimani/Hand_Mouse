# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Scroll, swipe and zoom: turning hand movement in a posture into actions. Pure logic.

Nobody can move a hand through the air in a perfectly straight line, so every
gesture here tolerates sloppy movement:

  - small tremor is ignored (dead zone),
  - scrolling picks ONE direction (vertical or horizontal) from the first part
    of the movement and ignores the other until you pause,
  - a swipe must be clearly mostly horizontal or mostly vertical, and the way
    back after a swipe is ignored until the hand pauses.

All distances are in palm sizes, so they do not depend on how far you stand.
"""

from __future__ import annotations

import math
from collections import deque
from typing import Deque, Optional, Sequence, Tuple

from .config import Config
from .domain import HandPose, Landmark, MotionResult, Swipe
from .filters import DeadZone, ScalarSmoother
from .posture import Posture

_EPSILON = 1e-9
_OPPOSITE = {Swipe.LEFT: Swipe.RIGHT, Swipe.RIGHT: Swipe.LEFT, Swipe.UP: Swipe.DOWN, Swipe.DOWN: Swipe.UP}


def _centre(pose: HandPose, landmarks: Sequence[Landmark]) -> Tuple[float, float]:
    """Average position of some landmarks, in image-height units."""
    xs = [pose.point(lm).x * pose.aspect_ratio for lm in landmarks]
    ys = [pose.point(lm).y for lm in landmarks]
    return sum(xs) / len(xs), sum(ys) / len(ys)


class AxisLock:
    """Decides whether a movement is vertical or horizontal, then ignores the other direction."""

    def __init__(self, lock_distance: float, dominance: float, idle_reset_s: float) -> None:
        self._lock_distance = lock_distance
        self._dominance = dominance
        self._idle_reset_s = idle_reset_s
        self.reset()

    def reset(self) -> None:
        self._axis: Optional[str] = None
        self._sum = {"x": 0.0, "y": 0.0}  # distance travelled per direction
        self._net = {"x": 0.0, "y": 0.0}  # signed movement per direction
        self._last_move_at = -math.inf

    def apply(self, dx: float, dy: float, now: float) -> Tuple[float, float]:
        """Filter one frame of movement. Before a direction is chosen, nothing passes."""
        if abs(dx) + abs(dy) > _EPSILON:
            self._last_move_at = now
        elif now - self._last_move_at > self._idle_reset_s:
            self.reset()  # a pause: the next movement may go in a new direction
            return 0.0, 0.0
        if self._axis is None:
            self._sum["x"] += abs(dx)
            self._sum["y"] += abs(dy)
            self._net["x"] += dx
            self._net["y"] += dy
            self._axis = self._decide()
            if self._axis is None:
                return 0.0, 0.0
            dx, dy = self._net["x"], self._net["y"]  # pay out what was held back
        return (dx, 0.0) if self._axis == "x" else (0.0, dy)

    def _decide(self) -> Optional[str]:
        major_axis = "x" if self._sum["x"] >= self._sum["y"] else "y"
        major, minor = self._sum[major_axis], self._sum["y" if major_axis == "x" else "x"]
        if major < self._lock_distance:
            return None
        clear_winner = major >= self._dominance * minor
        diagonal_but_enough_travel = major >= 2 * self._lock_distance  # do not wait forever
        return major_axis if clear_winner or diagonal_but_enough_travel else None


class ScrollTracker:
    """Two fingers moving = scrolling, in one direction at a time."""

    def __init__(self, config: Config) -> None:
        self._dead_zone = DeadZone()
        self._axis = AxisLock(config.scroll_axis_lock_palms, config.axis_dominance, config.axis_idle_reset_s)
        self._deadband = config.scroll_deadband_palms
        self._notches_per_palm = config.scroll_notches_per_palm
        self._natural = config.natural_scrolling
        self._max = config.max_scroll_notches_per_frame
        self._previous: Optional[Tuple[float, float]] = None
        self._carry = {"x": 0.0, "y": 0.0}  # fractions of a notch not yet sent

    def reset(self) -> None:
        self._dead_zone.reset()
        self._axis.reset()
        self._previous = None
        self._carry = {"x": 0.0, "y": 0.0}

    def update(self, pose: HandPose, now: float) -> Tuple[int, int]:
        """Returns (horizontal, vertical) wheel notches for this frame."""
        palm = pose.palm_size
        if palm < _EPSILON:
            return 0, 0
        x, y = _centre(pose, (Landmark.INDEX_TIP, Landmark.MIDDLE_TIP))
        held_x, held_y = self._dead_zone.apply(x, y, self._deadband * palm)
        if self._previous is None:
            self._previous = (held_x, held_y)
            return 0, 0
        dx, dy = (held_x - self._previous[0]) / palm, (held_y - self._previous[1]) / palm
        self._previous = (held_x, held_y)
        dx, dy = self._axis.apply(dx, dy, now)
        # Hand down (dy > 0) scrolls down = wheel negative; hand right scrolls right. "Natural" flips both.
        flip = -1.0 if self._natural else 1.0
        return (self._notches("x", dx * self._notches_per_palm * flip),
                self._notches("y", -dy * self._notches_per_palm * flip))

    def _notches(self, axis: str, amount: float) -> int:
        self._carry[axis] += amount
        whole = max(-self._max, min(self._max, int(self._carry[axis])))
        self._carry[axis] -= whole
        return whole


class SwipeDetector:
    """A quick, mostly straight movement of three fingers = one swipe."""

    def __init__(self, config: Config) -> None:
        self._distance = config.swipe_distance_palms
        self._window_s = config.swipe_window_s
        self._cooldown_s = config.swipe_cooldown_s
        self._rearm_s = config.swipe_rearm_still_s
        self._still = config.swipe_still_palms
        self._dominance = config.axis_dominance
        self.reset()

    def reset(self) -> None:
        self._history: Deque[Tuple[float, float, float]] = deque()  # (time, x, y)
        self._cooldown_until = -math.inf
        self._blocked: Optional[Swipe] = None  # the "way back" direction, ignored until the hand pauses

    def update(self, pose: HandPose, now: float) -> Optional[Swipe]:
        palm = pose.palm_size
        if palm < _EPSILON:
            return None
        x, y = _centre(pose, (Landmark.INDEX_TIP, Landmark.MIDDLE_TIP, Landmark.RING_TIP))
        self._history.append((now, x, y))
        while now - self._history[0][0] > self._window_s:
            self._history.popleft()
        self._rearm_if_paused(now, x, y, palm)
        if now < self._cooldown_until or len(self._history) < 2:
            return None
        _, x0, y0 = self._history[0]
        dx, dy = (x - x0) / palm, (y - y0) / palm
        if math.hypot(dx, dy) < self._distance:
            return None
        swipe = self._direction(dx, dy)
        if swipe is None or swipe is self._blocked:
            return None  # sloppy diagonal, or the hand coming back after the last swipe
        self._history.clear()
        self._cooldown_until = now + self._cooldown_s
        self._blocked = _OPPOSITE[swipe]
        return swipe

    def _direction(self, dx: float, dy: float) -> Optional[Swipe]:
        if abs(dx) >= self._dominance * abs(dy):
            return Swipe.RIGHT if dx > 0 else Swipe.LEFT
        if abs(dy) >= self._dominance * abs(dx):
            return Swipe.DOWN if dy > 0 else Swipe.UP
        return None

    def _rearm_if_paused(self, now: float, x: float, y: float, palm: float) -> None:
        if self._blocked is None:
            return
        recent = [(t, hx, hy) for t, hx, hy in self._history if now - t <= self._rearm_s]
        if not recent or now - recent[0][0] < self._rearm_s * 0.8:
            return  # not enough history yet
        if all(math.hypot(hx - x, hy - y) <= self._still * palm for _, hx, hy in recent):
            self._blocked = None


class ZoomTracker:
    """Spreading the two fingers zooms in, bringing them together zooms out."""

    def __init__(self, config: Config) -> None:
        self._step = config.zoom_step_palms
        self._max = config.max_zoom_steps_per_frame
        self._gap = ScalarSmoother(0.5)
        self._baseline: Optional[float] = None

    def reset(self) -> None:
        self._gap.reset()
        self._baseline = None

    def update(self, pose: HandPose) -> int:
        """Returns zoom steps for this frame (positive = zoom in)."""
        palm = pose.palm_size
        if palm < _EPSILON:
            return 0
        gap = self._gap.apply(pose.distance(Landmark.INDEX_TIP, Landmark.MIDDLE_TIP) / palm)
        if self._baseline is None:
            self._baseline = gap  # the opening you started with is the neutral point
            return 0
        steps = max(-self._max, min(self._max, int((gap - self._baseline) / self._step)))
        self._baseline += steps * self._step
        return steps


class MotionGestures:
    """Runs the tracker that belongs to the current posture."""

    def __init__(self, config: Config) -> None:
        self._scroll = ScrollTracker(config)
        self._swipe = SwipeDetector(config)
        self._zoom = ZoomTracker(config)
        self._posture = Posture.POINTING

    def update(self, pose: HandPose, posture: Posture, now: float) -> MotionResult:
        if posture is not self._posture:  # a new posture starts from a clean slate
            self.reset()
            self._posture = posture
        if posture is Posture.SCROLL:
            scroll_x, scroll_y = self._scroll.update(pose, now)
            return MotionResult(scroll_x=scroll_x, scroll_y=scroll_y)
        if posture is Posture.SWIPE:
            return MotionResult(swipe=self._swipe.update(pose, now))
        if posture is Posture.ZOOM:
            return MotionResult(zoom=self._zoom.update(pose))
        return MotionResult()

    def reset(self) -> None:
        self._scroll.reset()
        self._swipe.reset()
        self._zoom.reset()
        self._posture = Posture.POINTING
