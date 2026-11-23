# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Small signal filters. Pure maths, no dependencies."""

from __future__ import annotations

import math
from typing import Optional, Tuple


class ScalarSmoother:
    """Exponential moving average of a single number."""

    def __init__(self, alpha: float) -> None:
        self._alpha = alpha
        self._value: Optional[float] = None

    def apply(self, value: float) -> float:
        if self._value is None:
            self._value = value
        else:
            self._value += self._alpha * (value - self._value)
        return self._value

    def reset(self) -> None:
        self._value = None


def _alpha(dt: float, cutoff: float) -> float:
    tau = 1.0 / (2.0 * math.pi * cutoff)
    return 1.0 / (1.0 + tau / dt)


class OneEuroFilter:
    """Smooths hard when the signal moves slowly, and hardly at all when it moves fast.

    That removes hand tremor without making fast movements feel laggy.
    (Casiez, Roussel, Vogel: "1 Euro Filter", CHI 2012.)
    """

    def __init__(self, beta: float, derivative_cutoff: float = 1.0) -> None:
        self._beta = beta
        self._derivative_cutoff = derivative_cutoff
        self._time: Optional[float] = None
        self._value = 0.0
        self._speed = 0.0

    def apply(self, value: float, now: float, min_cutoff: float) -> float:
        if self._time is None:
            self._time, self._value, self._speed = now, value, 0.0
            return value
        dt = max(now - self._time, 1e-3)
        self._time = now
        speed = (value - self._value) / dt
        self._speed += _alpha(dt, self._derivative_cutoff) * (speed - self._speed)
        cutoff = min_cutoff + self._beta * abs(self._speed)
        self._value += _alpha(dt, cutoff) * (value - self._value)
        return self._value

    def reset(self) -> None:
        self._time = None


class PointFilter:
    """One Euro filter for a 2-D point."""

    def __init__(self, beta: float) -> None:
        self._x = OneEuroFilter(beta)
        self._y = OneEuroFilter(beta)

    def apply(self, x: float, y: float, now: float, min_cutoff: float) -> Tuple[float, float]:
        return self._x.apply(x, now, min_cutoff), self._y.apply(y, now, min_cutoff)

    def reset(self) -> None:
        self._x.reset()
        self._y.reset()


class DeadZone:
    """Holds a point perfectly still until the input leaves a small circle, then follows it.

    While the input stays inside the circle (the hand is resting), the output does
    not move at all. When the input leaves the circle, the output follows it at the
    circle's edge, so it is never farther than `radius` from the input.
    """

    def __init__(self) -> None:
        self._held: Optional[Tuple[float, float]] = None

    def apply(self, x: float, y: float, radius: float) -> Tuple[float, float]:
        if self._held is None:
            self._held = (x, y)
            return self._held
        held_x, held_y = self._held
        dx, dy = x - held_x, y - held_y
        distance = math.hypot(dx, dy)
        if distance > radius:
            follow = (distance - radius) / distance
            self._held = (held_x + dx * follow, held_y + dy * follow)
        return self._held

    def reset(self) -> None:
        self._held = None
