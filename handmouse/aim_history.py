# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Where was the cursor aimed before the pinch began? Pure logic.

When you pinch, your index finger moves toward your thumb, which drags the
cursor with it. The click must land where you were pointing BEFORE that, so we
remember the cursor's recent positions together with how far apart the fingers
were, and look back to the moment the fingers started to close.
"""

from __future__ import annotations

from collections import deque
from typing import Deque, Optional, Tuple

Position = Tuple[int, int]


class AimHistory:
    def __init__(self, max_age_s: float) -> None:
        self._max_age_s = max_age_s
        self._items: Deque[Tuple[float, float, Position]] = deque()  # (time, closeness, position)

    def add(self, now: float, closeness: float, position: Position) -> None:
        self._items.append((now, closeness, position))
        while now - self._items[0][0] > self._max_age_s:
            self._items.popleft()

    def aim(self, apart_closeness: float) -> Optional[Position]:
        """The cursor position the last time the fingers were (nearly) as far apart as they got.

        A hand with relaxed fingers never gets "clearly apart", so the threshold is also capped
        by the widest opening seen recently: the click aims where the closing started.
        """
        if not self._items:
            return None
        widest = max(closeness for _, closeness, _ in self._items)
        threshold = min(apart_closeness, widest * 0.95)
        for _, closeness, position in reversed(self._items):
            if closeness >= threshold:
                return position
        return None

    def clear(self) -> None:
        self._items.clear()
