# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Hand lock: only one deliberately "matched" hand may control the mouse.

Flow:
  SEARCHING  - nobody controls the mouse. Hold an open palm still to start.
  CONFIRMING - an open palm is being held; progress goes from 0 to 1.
  LOCKED     - that hand controls the mouse. Other hands are ignored.
               If the hand is gone for `lock_release_s`, the lock is released
               and anyone can match a hand again.

The hold is forgiving: a slowly drifting hand is fine (the "still" reference
follows slow drift), the hand may wander about half a palm, and a short
dropout of the palm recognition (about a third of a second) does not restart
the timer. Only a clear movement or a real change of posture does.

Only the hand's landmarks are used: where the wrist is, how big the palm
looks, and which fingers are extended. There is no face or body analysis, and
no identity: "the same hand" just means "a hand in nearly the same place and
size as a moment ago". Pure logic; no I/O.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional, Sequence

from .config import Config
from .domain import HandPose, Landmark, Point

_EPSILON = 1e-6
_THUMB_OPEN_RATIO = 0.5  # thumb tip must be this far (in palm sizes) from the index knuckle
_SAME_HAND_SIZE_RANGE = (0.5, 2.0)  # allowed palm-size change between frames
_FINGERS = (
    (Landmark.INDEX_PIP, Landmark.INDEX_TIP),
    (Landmark.MIDDLE_PIP, Landmark.MIDDLE_TIP),
    (Landmark.RING_PIP, Landmark.RING_TIP),
    (Landmark.PINKY_PIP, Landmark.PINKY_TIP),
)


class LockState(Enum):
    SEARCHING = "searching"
    CONFIRMING = "confirming"
    LOCKED = "locked"


class LockEvent(Enum):
    """One-frame notifications, used to show short on-screen messages."""

    LOCKED = "locked"
    RELEASED = "released"


@dataclass(frozen=True)
class LockUpdate:
    hand: Optional[HandPose]  # the hand allowed to control the mouse right now, if any
    state: LockState
    progress: float = 0.0  # 0..1, meaningful while CONFIRMING
    event: Optional[LockEvent] = None


def is_open_palm(pose: HandPose, extension_ratio: float) -> bool:
    """True if all four fingers are stretched out and the thumb is away from the palm."""
    palm = pose.palm_size
    if palm < _EPSILON:
        return False
    for pip, tip in _FINGERS:
        reach_pip = pose.distance(Landmark.WRIST, pip)
        if reach_pip < _EPSILON or pose.distance(Landmark.WRIST, tip) < extension_ratio * reach_pip:
            return False
    return pose.distance(Landmark.THUMB_TIP, Landmark.INDEX_MCP) >= _THUMB_OPEN_RATIO * palm


class HandLock:
    def __init__(self, config: Config) -> None:
        self._required = config.require_hand_lock
        self._hold_s = config.lock_hold_s
        self._tolerance = config.lock_still_tolerance_palms
        self._follow = config.lock_anchor_follow
        self._grace_s = config.lock_grace_s
        self._release_s = config.lock_release_s
        self._max_jump = config.lock_max_jump
        self._extension_ratio = config.open_palm_extension_ratio
        self._locked: Optional[HandPose] = None  # last known pose of the locked hand
        self._last_seen = 0.0
        self._anchor: Optional[Point] = None  # the "still" reference for the palm hold
        self._hold_started = 0.0
        self._last_palm_at = 0.0

    def update(self, hands: Sequence[HandPose], now: float) -> LockUpdate:
        """Process all hands found in one frame."""
        if self._locked is not None:
            return self._update_locked(hands, now)
        return self._update_searching(hands, now)

    def reset(self) -> None:
        """Drop the lock and any activation in progress (for example when pausing)."""
        self._locked = None
        self._anchor = None

    # ------------------------------------------------------------ searching

    def _update_searching(self, hands: Sequence[HandPose], now: float) -> LockUpdate:
        if not self._required:  # convenience mode: no activation gesture
            if not hands:
                return LockUpdate(None, LockState.SEARCHING)
            best = max(hands, key=lambda h: h.palm_size)
            self._lock_onto(best, now)
            return LockUpdate(best, LockState.LOCKED, 1.0)

        palms = [h for h in hands if is_open_palm(h, self._extension_ratio)]
        if not palms:
            return self._palm_missing(now)

        best = max(palms, key=lambda h: h.palm_size)  # the closest open palm
        self._last_palm_at = now
        wrist = best.point(Landmark.WRIST)
        if self._anchor is None or best.distance_to(Landmark.WRIST, self._anchor) / best.palm_size > self._tolerance:
            self._anchor, self._hold_started = wrist, now  # first frame, or a clear movement: (re)start
        else:  # the reference follows slow drift, so only a quick movement can restart the hold
            self._anchor = Point(
                self._anchor.x + self._follow * (wrist.x - self._anchor.x),
                self._anchor.y + self._follow * (wrist.y - self._anchor.y),
            )
        progress = self._progress(now)
        if progress >= 1.0:
            self._lock_onto(best, now)
            return LockUpdate(best, LockState.LOCKED, 1.0, LockEvent.LOCKED)
        return LockUpdate(None, LockState.CONFIRMING, progress)

    def _palm_missing(self, now: float) -> LockUpdate:
        if self._anchor is not None and now - self._last_palm_at <= self._grace_s:
            return LockUpdate(None, LockState.CONFIRMING, self._progress(now))  # a short dropout: keep going
        self._anchor = None
        return LockUpdate(None, LockState.SEARCHING)

    def _progress(self, now: float) -> float:
        return min(1.0, (now - self._hold_started) / self._hold_s)

    def _lock_onto(self, hand: HandPose, now: float) -> None:
        self._locked = hand
        self._last_seen = now
        self._anchor = None

    # --------------------------------------------------------------- locked

    def _update_locked(self, hands: Sequence[HandPose], now: float) -> LockUpdate:
        match = self._find_same_hand(hands)
        if match is not None:
            self._locked, self._last_seen = match, now
            return LockUpdate(match, LockState.LOCKED, 1.0)
        if now - self._last_seen >= self._release_s:
            self.reset()
            return LockUpdate(None, LockState.SEARCHING, 0.0, LockEvent.RELEASED)
        return LockUpdate(None, LockState.LOCKED, 1.0)  # briefly missing: still locked, no control

    def _find_same_hand(self, hands: Sequence[HandPose]) -> Optional[HandPose]:
        """The detected hand closest to where the locked hand was, if close enough."""
        assert self._locked is not None
        last_wrist = self._locked.point(Landmark.WRIST)
        last_size = self._locked.palm_size
        best, best_jump = None, self._max_jump
        for hand in hands:
            jump = hand.distance_to(Landmark.WRIST, last_wrist)
            if jump > best_jump:
                continue
            if last_size > _EPSILON:
                ratio = hand.palm_size / last_size
                if not _SAME_HAND_SIZE_RANGE[0] <= ratio <= _SAME_HAND_SIZE_RANGE[1]:
                    continue
            best, best_jump = hand, jump
        return best
