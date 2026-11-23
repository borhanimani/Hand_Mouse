# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Mouse adapter. The only module that moves the operating system's pointer."""

from __future__ import annotations

import sys
from typing import Protocol, Tuple

from .domain import ClickButton
from .input_backend import InputBackend, InputLedger

_ZOOM_KEY = "command" if sys.platform == "darwin" else "ctrl"


class MouseController(Protocol):
    """Anything that can move a cursor and press buttons."""

    @property
    def screen_size(self) -> Tuple[int, int]: ...

    def position(self) -> Tuple[int, int]:
        """Where the operating system's cursor really is."""

    def move_to(self, x: int, y: int) -> None: ...

    def press(self, button: ClickButton) -> None: ...

    def release(self, button: ClickButton) -> None: ...

    def click(self, button: ClickButton) -> None: ...

    def double_click(self) -> None: ...

    def scroll(self, vertical: int, horizontal: int) -> None:
        """Turn the wheel: vertical > 0 scrolls up, horizontal > 0 scrolls right (in notches)."""

    def zoom(self, steps: int) -> None:
        """Zoom with Ctrl + wheel: steps > 0 zooms in."""

    def release_all(self) -> bool:
        """Release every button and key this application holds. True if nothing is left held."""


class SystemMouse:
    """Mouse built on an input backend. Every press goes through the ledger."""

    def __init__(self, backend: InputBackend, ledger: InputLedger) -> None:
        self._backend = backend
        self._ledger = ledger

    @property
    def screen_size(self) -> Tuple[int, int]:
        return self._backend.size()  # read every time: the resolution can change while we run

    def position(self) -> Tuple[int, int]:
        return self._backend.position()

    def move_to(self, x: int, y: int) -> None:
        """Move inside the screen, one pixel away from the edge (the top-left corner is the fail-safe)."""
        width, height = self._backend.size()
        self._backend.move_to(min(max(x, 1), width - 2), min(max(y, 1), height - 2))

    def press(self, button: ClickButton) -> None:
        self._ledger.button_down(button.value)

    def release(self, button: ClickButton) -> None:
        self._ledger.button_up(button.value)

    def click(self, button: ClickButton) -> None:
        if not self._ledger.button_down(button.value):
            return  # already held down: a click now would be a duplicate press
        self._ledger.button_up(button.value)

    def double_click(self) -> None:
        self.click(ClickButton.LEFT)
        self.click(ClickButton.LEFT)

    def scroll(self, vertical: int, horizontal: int) -> None:
        self._backend.wheel(vertical, horizontal)

    def zoom(self, steps: int) -> None:
        if not self._ledger.key_down(_ZOOM_KEY):
            return
        try:
            self._backend.wheel(steps, 0)
        finally:  # the modifier key must never stay pressed
            self._ledger.key_up(_ZOOM_KEY)

    def release_all(self) -> bool:
        return self._ledger.release_all()
