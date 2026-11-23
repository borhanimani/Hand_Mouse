# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Low-level input: the operating system backend, and the ledger of what we are holding down.

Everything that presses a mouse button or a keyboard key goes through the
`InputLedger`, so the application always knows which inputs it owns and can
release exactly those (and nothing else) at any time.
"""

from __future__ import annotations

import logging
import sys
from typing import Any, Callable, Protocol, Set, Tuple

from .errors import EmergencyStop, TrackerError

logger = logging.getLogger(__name__)

_WHEEL_UNIT = 120 if sys.platform == "win32" else 1  # one wheel notch, in the system's units
_RELEASE_ATTEMPTS = 2


class InputBackend(Protocol):
    def size(self) -> Tuple[int, int]: ...

    def position(self) -> Tuple[int, int]: ...

    def move_to(self, x: int, y: int) -> None: ...

    def mouse_down(self, button: str, force: bool = False) -> None: ...

    def mouse_up(self, button: str, force: bool = False) -> None:
        """`force` = emergency release: must work even if the fail-safe corner is active."""

    def key_down(self, key: str, force: bool = False) -> None: ...

    def key_up(self, key: str, force: bool = False) -> None: ...

    def wheel(self, vertical: int, horizontal: int) -> None: ...


class PyAutoGuiBackend:
    """PyAutoGUI-backed input with its fail-safe kept ON.

    Fail-safe: pushing the real mouse into the top-left corner makes PyAutoGUI raise,
    which becomes EmergencyStop. Releases are the exception: when we are letting go of
    something we hold, the fail-safe is switched off for that one call, so an emergency
    can never leave a button or key stuck down.
    """

    def __init__(self) -> None:
        try:
            import pyautogui
        except ImportError as exc:
            raise TrackerError("PyAutoGUI is not installed. Run: pip install -r requirements.txt") from exc
        pyautogui.FAILSAFE = True
        pyautogui.PAUSE = 0
        pyautogui.MINIMUM_DURATION = 0
        self._pg = pyautogui

    def size(self) -> Tuple[int, int]:
        size = self._pg.size()
        return int(size.width), int(size.height)

    def position(self) -> Tuple[int, int]:
        pos = self._pg.position()
        return int(pos.x), int(pos.y)

    def move_to(self, x: int, y: int) -> None:
        self._call(lambda: self._pg.moveTo(x, y, duration=0, _pause=False))

    def mouse_down(self, button: str, force: bool = False) -> None:
        self._call(lambda: self._pg.mouseDown(button=button, _pause=False), force)

    def mouse_up(self, button: str, force: bool = False) -> None:
        self._call(lambda: self._pg.mouseUp(button=button, _pause=False), force)

    def key_down(self, key: str, force: bool = False) -> None:
        self._call(lambda: self._pg.keyDown(key, _pause=False), force)

    def key_up(self, key: str, force: bool = False) -> None:
        self._call(lambda: self._pg.keyUp(key, _pause=False), force)

    def wheel(self, vertical: int, horizontal: int) -> None:
        if vertical:
            self._call(lambda: self._pg.scroll(vertical * _WHEEL_UNIT, _pause=False))
        if horizontal:
            self._call(lambda: self._pg.hscroll(horizontal * _WHEEL_UNIT, _pause=False))

    def _call(self, action: Callable[[], Any], force: bool = False) -> None:
        if force:
            failsafe, self._pg.FAILSAFE = self._pg.FAILSAFE, False
            try:
                action()
            finally:
                self._pg.FAILSAFE = failsafe
            return
        try:
            action()
        except self._pg.FailSafeException as exc:
            raise EmergencyStop("Fail-safe triggered (mouse in the top-left corner).") from exc


class InputLedger:
    """Remembers every button and key this application holds down.

    It refuses a second "down" for something already held (no duplicate presses) and an "up"
    for something it does not hold (no unmatched releases), so it never touches inputs that
    belong to the user or to other programs.
    """

    def __init__(self, backend: InputBackend) -> None:
        self._backend = backend
        self._buttons: Set[str] = set()
        self._keys: Set[str] = set()

    @property
    def held_buttons(self) -> Tuple[str, ...]:
        return tuple(sorted(self._buttons))

    @property
    def held_keys(self) -> Tuple[str, ...]:
        return tuple(sorted(self._keys))

    @property
    def is_clean(self) -> bool:
        return not self._buttons and not self._keys

    def button_down(self, button: str) -> bool:
        if button in self._buttons:
            return False
        self._backend.mouse_down(button)
        self._buttons.add(button)
        return True

    def button_up(self, button: str) -> bool:
        if button not in self._buttons:
            return False
        self._backend.mouse_up(button, force=True)  # an up must never be blocked by the fail-safe
        self._buttons.discard(button)
        return True

    def key_down(self, key: str) -> bool:
        if key in self._keys:
            return False
        self._backend.key_down(key)
        self._keys.add(key)
        return True

    def key_up(self, key: str) -> bool:
        if key not in self._keys:
            return False
        self._backend.key_up(key, force=True)
        self._keys.discard(key)
        return True

    def release_all(self) -> bool:
        """Let go of everything we hold. Each item is tried on its own, so one failure cannot
        stop the others. Returns True if nothing is left held."""
        for name in list(self._buttons):
            self._release(name, self._backend.mouse_up, self._buttons)
        for name in list(self._keys):
            self._release(name, self._backend.key_up, self._keys)
        return self.is_clean

    @staticmethod
    def _release(name: str, release: Callable[..., None], held: Set[str]) -> None:
        for attempt in range(_RELEASE_ATTEMPTS):
            try:
                release(name, force=True)
            except Exception:  # keep trying the others; the failure is reported through is_clean
                logger.error("Could not release %s (attempt %d)", name, attempt + 1)
                continue
            held.discard(name)
            return
