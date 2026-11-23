# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Maps the index fingertip to a screen position, using a region that scales with hand size.

The farther the hand, the smaller it looks, and the less it moves in the image.
So the region of the image that covers the whole screen shrinks with the palm
size: you can control the entire screen from where you stand, near or far.
The region is centred on the spot where the hand was when it was locked.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

from .config import Config
from .distance import distance_factor
from .domain import HandPose, Landmark, Point
from .filters import DeadZone, PointFilter, ScalarSmoother


@dataclass(frozen=True)
class Region:
    """A rectangle in normalised image coordinates."""

    left: float
    top: float
    right: float
    bottom: float


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


class CursorMapper:
    def __init__(self, screen_width: int, screen_height: int, config: Config) -> None:
        self._steady_fraction = config.steady_radius
        self.set_screen_size(screen_width, screen_height)
        self._margin = config.active_margin
        self._reach = config.reach_palms
        self._edge_gain = config.edge_gain
        self._near, self._far = config.near_palm_size, config.far_palm_size
        self._cutoff_near = config.cursor_min_cutoff_near
        self._cutoff_far = config.cursor_min_cutoff_far
        self._min_palm = config.far_palm_size * 0.6  # keeps a far hand from over-amplifying
        self._palm = ScalarSmoother(config.palm_smoothing)
        self._filter = PointFilter(config.cursor_beta)
        self._dead_zone = DeadZone()
        self._steady_far_gain = config.steady_far_gain
        self._aspect = config.frame_width / config.frame_height  # image width / height
        self._anchor: Optional[Point] = None
        self._region: Optional[Region] = None

    def set_screen_size(self, screen_width: int, screen_height: int) -> None:
        """The screen resolution changed (or was just read)."""
        self._max_x = screen_width - 1
        self._max_y = screen_height - 1
        self._screen_aspect = screen_width / screen_height
        self._steady_radius = self._steady_fraction * screen_width  # pixels

    # ------------------------------------------------------------ anchor

    @property
    def has_anchor(self) -> bool:
        return self._anchor is not None

    def set_anchor(self, pose: HandPose) -> None:
        """Make the hand's current fingertip position the centre of the control region."""
        self._anchor = pose.point(Landmark.INDEX_TIP)
        self._aspect = pose.aspect_ratio

    def clear_anchor(self) -> None:
        self._anchor = None
        self._region = None

    @property
    def region(self) -> Optional[Region]:
        """The region currently covering the whole screen (for display), if known."""
        return self._region

    # ----------------------------------------------------------- mapping

    def update(self, pose: HandPose, now: float) -> Tuple[float, float]:
        """Screen position (pixels, fractional) the index finger points at. Call every frame."""
        if self._anchor is None:
            self.set_anchor(pose)
        self._aspect = pose.aspect_ratio
        palm = self._palm.apply(max(pose.palm_size, self._min_palm))
        region = self._region = self._compute_region(palm)

        tip = pose.point(Landmark.INDEX_TIP)
        u = self._with_edge_gain((tip.x - region.left) / (region.right - region.left))
        v = self._with_edge_gain((tip.y - region.top) / (region.bottom - region.top))
        far = distance_factor(palm, self._near, self._far)
        cutoff = self._cutoff_near + (self._cutoff_far - self._cutoff_near) * far
        fu, fv = self._filter.apply(u, v, now, cutoff)
        # A resting hand never nudges the cursor: it only moves once the finger leaves a small circle.
        radius = self._steady_radius * (1.0 + self._steady_far_gain * far)  # far hand: more tremor
        return self._dead_zone.apply(fu * self._max_x, fv * self._max_y, radius)

    def reset(self) -> None:
        """Forget smoothing state (the hand disappeared). The anchor is kept."""
        self._palm.reset()
        self._filter.reset()
        self._dead_zone.reset()

    def _with_edge_gain(self, value: float) -> float:
        return _clamp((value - 0.5) * self._edge_gain + 0.5, 0.0, 1.0)

    def _compute_region(self, palm: float) -> Region:
        assert self._anchor is not None
        m = self._margin
        width = self._reach * palm  # in image-height units
        width = min(width, (1 - 2 * m) * self._aspect, (1 - 2 * m) * self._screen_aspect)
        height = width / self._screen_aspect  # same shape as the screen: equal speed in x and y
        width_n = width / self._aspect  # as a fraction of the image width
        left = _clamp(self._anchor.x - width_n / 2, m, 1 - m - width_n)
        top = _clamp(self._anchor.y - height / 2, m, 1 - m - height)
        return Region(left, top, left + width_n, top + height)
