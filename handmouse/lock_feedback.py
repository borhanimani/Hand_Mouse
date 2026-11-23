# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Interface for the short on-screen messages about the hand lock, plus a do-nothing version.

The messages appear only while something is happening (confirming, locked,
released) and disappear by themselves. Nothing stays on screen permanently.
"""

from __future__ import annotations

from typing import Protocol

from .hand_lock import LockUpdate


class LockFeedback(Protocol):
    def update(self, update: LockUpdate, now: float) -> None: ...

    def close(self) -> None: ...


class NullLockFeedback:
    """Used with --no-overlay or when the on-screen graphics cannot be created."""

    def update(self, update: LockUpdate, now: float) -> None:
        pass

    def close(self) -> None:
        pass
