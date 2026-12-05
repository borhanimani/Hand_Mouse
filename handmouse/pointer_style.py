# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Decides how the on-screen pointer looks (size and colour) from the hand's distance.

Pure logic: no drawing, no third-party imports.

The farther the hand is from the camera, the smaller the palm appears in the
image. So the palm size is a simple, camera-independent measure of distance.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence

from .config import Color, Config
from .distance import distance_factor
from .domain import HandPose


@dataclass(frozen=True)
class PointerStyle:
    diameter: int  # pixels
    color: Color  # RGB
    distance: float  # 0.0 = hand close to the camera, 1.0 = far away


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def lerp_color(a: Color, b: Color, t: float) -> Color:
    """Blend two RGB colours; t=0 gives a, t=1 gives b."""
    return (
        round(a[0] + (b[0] - a[0]) * t),
        round(a[1] + (b[1] - a[1]) * t),
        round(a[2] + (b[2] - a[2]) * t),
    )


def gradient_color(stops: Sequence[Color], t: float) -> Color:
    """Colour at position t (0..1) along evenly spaced colour stops."""
    scaled = _clamp01(t) * (len(stops) - 1)
    index = min(int(scaled), len(stops) - 2)
    return lerp_color(stops[index], stops[index + 1], scaled - index)


class PointerStyler:
    """Maps hand distance to pointer diameter and colour, with smoothing."""

    def __init__(self, config: Config) -> None:
        self._near = config.near_palm_size
        self._far = config.far_palm_size
        self._min_d = config.pointer_min_diameter
        self._max_d = config.pointer_max_diameter
        self._alpha = config.pointer_style_smoothing
        self._colors = config.pointer_colors
        self._distance: Optional[float] = None

    def style_for(self, pose: HandPose) -> PointerStyle:
        raw = distance_factor(pose.palm_size, self._near, self._far)
        if self._distance is None:
            self._distance = raw
        else:
            self._distance += self._alpha * (raw - self._distance)
        t = self._distance
        size_t = min(t, 0.5) * 2.0
        return PointerStyle(
            diameter=round(self._min_d + (self._max_d - self._min_d) * size_t),
            color=gradient_color(self._colors, t),
            distance=t,
        )

    def reset(self) -> None:
        self._distance = None
