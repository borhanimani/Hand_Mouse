# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Turns the finger's target position into the actual cursor position, without jumps.

cursor = target + offset

  FOLLOW  the offset fades away, so the cursor re-aligns smoothly with the finger
  FREEZE  the cursor stays put; the offset absorbs the finger's movement
  DRAG    the offset stays constant, so the cursor moves exactly like the hand

Because of the offset the cursor never jumps when a pinch starts or ends, and a
drag moves relative to where it began.
"""

from __future__ import annotations

import math
from typing import Optional, Tuple

from .domain import CursorMode


class CursorController:
    def __init__(self, screen_width: int, screen_height: int, decay_per_s: float) -> None:
        self._max_x = screen_width - 1
        self._max_y = screen_height - 1
        self._decay = decay_per_s
        self._cursor: Optional[Tuple[float, float]] = None
        self._offset = (0.0, 0.0)
        self._target = (0.0, 0.0)

    def set_screen_size(self, screen_width: int, screen_height: int) -> None:
        self._max_x = screen_width - 1
        self._max_y = screen_height - 1
        if self._cursor is not None:  # keep the cursor on the (new) screen
            self._cursor = (min(self._cursor[0], self._max_x), min(self._cursor[1], self._max_y))

    def update(self, target: Tuple[float, float], mode: CursorMode, dt: float) -> Tuple[int, int]:
        tx, ty = target
        if self._cursor is None:
            self._cursor, self._offset = (tx, ty), (0.0, 0.0)
        elif mode is CursorMode.FREEZE:
            self._offset = (self._cursor[0] - tx, self._cursor[1] - ty)
        else:
            if mode is CursorMode.FOLLOW:
                fade = math.exp(-self._decay * dt)
                self._offset = (self._offset[0] * fade, self._offset[1] * fade)
            cx = min(max(tx + self._offset[0], 0.0), self._max_x)
            cy = min(max(ty + self._offset[1], 0.0), self._max_y)
            self._cursor, self._offset = (cx, cy), (cx - tx, cy - ty)
        self._target = (tx, ty)
        return round(self._cursor[0]), round(self._cursor[1])

    def snap_to(self, x: int, y: int) -> None:
        """Force the cursor to a position (for example, the spot of the first click of a double click)."""
        self._cursor = (float(x), float(y))
        self._offset = (x - self._target[0], y - self._target[1])

    def reset(self) -> None:
        """Forget the cursor: the next update starts exactly at the finger."""
        self._cursor = None
        self._offset = (0.0, 0.0)
