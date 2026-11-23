# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Interface for the on-screen pointer overlay, plus a do-nothing implementation.

The overlay is a transparent, click-through window drawn above everything else.
It never changes the operating system's real cursor or any system setting, so
there is nothing to restore when the app closes.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Protocol, Tuple

from .domain import ClickButton
from .pointer_style import PointerStyle


@dataclass(frozen=True)
class PointerFrame:
    """Everything the overlay needs to draw one frame."""

    x: int  # cursor position in screen pixels
    y: int
    style: PointerStyle
    pressed: bool  # a pinch is in progress
    click: Optional[ClickButton]  # a click happened on this frame


class PointerOverlay(Protocol):
    def update(self, frame: Optional[PointerFrame]) -> None:
        """Draw the pointer for this frame, or hide it when frame is None."""

    def close(self) -> None: ...


class NullPointerOverlay:
    """Used with --no-overlay or when the overlay cannot be created."""

    def update(self, frame: Optional[PointerFrame]) -> None:
        pass

    def close(self) -> None:
        pass


def to_logical_coords(x: float, y: float, device_pixel_ratio: float, platform: str) -> Tuple[float, float]:
    """Convert PyAutoGUI screen pixels into the coordinates GUI toolkits position windows in.

    On Windows and Linux the toolkit may scale by the display scaling factor, so
    physical pixels are divided by it. macOS already uses points for both.
    """
    if platform == "darwin" or device_pixel_ratio <= 0:
        return x, y
    return x / device_pixel_ratio, y / device_pixel_ratio
