# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Keyboard shortcuts for window switching and the desktop (three-finger swipes)."""

from __future__ import annotations

import sys
from typing import Dict, List, Protocol, Tuple

from .input_backend import InputLedger

Keys = Tuple[str, ...]

# What each action presses on each operating system. Windows is the primary target.
_KEYS: Dict[str, Dict[str, Keys]] = {
    "win32": {
        "next_window": ("alt", "tab"),
        "previous_window": ("alt", "shift", "tab"),
        "task_view": ("win", "tab"),  # show all windows
        "show_desktop": ("win", "d"),  # minimise everything; pressed again, restores it
    },
    "darwin": {
        "next_window": ("command", "tab"),
        "previous_window": ("command", "shift", "tab"),
        "task_view": ("ctrl", "up"),  # Mission Control
        "show_desktop": ("f11",),
    },
    "linux": {
        "next_window": ("alt", "tab"),
        "previous_window": ("alt", "shift", "tab"),
        "task_view": ("win",),  # the Super key opens the overview on most desktops
        "show_desktop": ("win", "d"),
    },
}


class SystemShortcuts(Protocol):
    def next_window(self) -> None: ...

    def previous_window(self) -> None: ...

    def task_view(self) -> None:
        """Show all windows."""

    def show_desktop(self) -> None:
        """Minimise everything; calling it again restores the windows."""


class KeyboardShortcuts:
    """Presses a chord of keys through the ledger and always lets them go again."""

    def __init__(self, ledger: InputLedger) -> None:
        self._ledger = ledger
        platform = "win32" if sys.platform == "win32" else "darwin" if sys.platform == "darwin" else "linux"
        self._keys = _KEYS[platform]

    def next_window(self) -> None:
        self._press("next_window")

    def previous_window(self) -> None:
        self._press("previous_window")

    def task_view(self) -> None:
        self._press("task_view")

    def show_desktop(self) -> None:
        self._press("show_desktop")

    def _press(self, action: str) -> None:
        pressed: List[str] = []
        try:
            for key in self._keys[action]:
                if self._ledger.key_down(key):
                    pressed.append(key)
        finally:  # even if a key press failed half way, release what we pressed, in reverse order
            for key in reversed(pressed):
                self._ledger.key_up(key)
