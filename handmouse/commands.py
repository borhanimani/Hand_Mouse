# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""What the user can ask for, from the preview window or the control panel."""

from __future__ import annotations

from enum import Enum


class UserCommand(Enum):
    NONE = "none"
    QUIT = "quit"
    TOGGLE_PAUSE = "toggle_pause"
    TOGGLE_CAMERA = "toggle_camera"  # start the camera if it is off, stop it if it is on
    EMERGENCY_STOP = "emergency_stop"
    REARM = "rearm"  # leave the emergency state (a deliberate, separate action)
