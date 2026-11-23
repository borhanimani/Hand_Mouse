# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Interface for the control panel (status lights and buttons), plus a do-nothing version."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional, Protocol

from .camera import CameraState
from .commands import UserCommand


class ControlState(Enum):
    CAMERA_OFF = "camera_off"
    CAMERA_ERROR = "camera_error"
    WAITING_FOR_PALM = "waiting_for_palm"  # camera on, nobody controls the mouse yet
    ACTIVE = "active"  # a hand controls the mouse
    PAUSED = "paused"
    EMERGENCY = "emergency"


@dataclass(frozen=True)
class StatusSnapshot:
    """Everything the user should always be able to see."""

    camera: CameraState
    camera_released: Optional[bool]  # True: the device was released. None: never opened
    hand_detected: bool
    control: ControlState
    message: str = ""


class ControlPanel(Protocol):
    def poll(self) -> UserCommand:
        """The next button press, or UserCommand.NONE."""

    def update(self, status: StatusSnapshot) -> None: ...

    def close(self) -> None: ...


class NullControlPanel:
    def poll(self) -> UserCommand:
        return UserCommand.NONE

    def update(self, status: StatusSnapshot) -> None:
        pass

    def close(self) -> None:
        pass
