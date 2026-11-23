# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Windows blocks simulated mouse input to programs running as administrator."""

from __future__ import annotations

import sys
from typing import Optional


def running_as_windows_admin() -> Optional[bool]:
    """True/False on Windows, None on other systems (where this does not apply)."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes

        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return None


ELEVATION_HINT = (
    "Windows ignores simulated mouse input for programs running as administrator "
    "(Task Manager, installers, some settings windows). To control them too, run HandMouse "
    "from a terminal opened with 'Run as administrator'."
)
