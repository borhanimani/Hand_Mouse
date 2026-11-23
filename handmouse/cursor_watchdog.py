# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Notices when the operating system ignores our cursor moves (for example for admin windows)."""

from __future__ import annotations

import math
from typing import Optional, Tuple


class CursorWatchdog:
    def __init__(self, tolerance_px: float = 40.0, blocked_after_s: float = 1.0) -> None:
        self._tolerance = tolerance_px
        self._after = blocked_after_s
        self._since: Optional[float] = None

    def update(self, commanded: Tuple[int, int], actual: Tuple[int, int], now: float) -> bool:
        """Call after each cursor move. True once the cursor has refused to follow for a while."""
        gap = math.hypot(commanded[0] - actual[0], commanded[1] - actual[1])
        if gap <= self._tolerance:
            self._since = None
            return False
        if self._since is None:
            self._since = now
        return now - self._since >= self._after

    def reset(self) -> None:
        self._since = None
