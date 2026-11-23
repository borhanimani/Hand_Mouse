# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Qt control panel: status lights, Start/Stop camera, Pause, and a big EMERGENCY STOP.

Imported only by factory.py. Raises ImportError if PySide6 is not installed.
All calls are made from the main thread, in the application loop.
"""

from __future__ import annotations

from collections import deque
from typing import Deque

from PySide6 import QtCore, QtGui, QtWidgets

from .camera import CameraState
from .commands import UserCommand
from .control_panel import ControlState, StatusSnapshot
from .qt_support import get_qt_app

_GREEN, _AMBER, _RED, _GREY = "#16a34a", "#d97706", "#dc2626", "#6b7280"


class _Light(QtWidgets.QLabel):
    """A coloured dot with a text next to it."""

    def set_state(self, text: str, color: str) -> None:
        self.setText(f'<span style="color:{color}; font-size:16px;">&#9679;</span>&nbsp;{text}')


class _PanelWindow(QtWidgets.QWidget):
    def __init__(self, title: str, commands: Deque[UserCommand]) -> None:
        super().__init__()
        self._commands = commands
        self.setWindowTitle(title)
        self.setWindowFlag(QtCore.Qt.WindowType.WindowStaysOnTopHint, True)
        layout = QtWidgets.QVBoxLayout(self)
        self.camera_light, self.hand_light, self.control_light = _Light(), _Light(), _Light()
        self.released_label = QtWidgets.QLabel("")
        self.message_label = QtWidgets.QLabel("")
        self.message_label.setWordWrap(True)
        for widget in (self.camera_light, self.hand_light, self.control_light, self.released_label, self.message_label):
            layout.addWidget(widget)

        self.camera_button = QtWidgets.QPushButton("Start camera")
        self.pause_button = QtWidgets.QPushButton("Pause")
        self.emergency_button = QtWidgets.QPushButton("EMERGENCY STOP")
        self.emergency_button.setMinimumHeight(56)
        self.emergency_button.setStyleSheet(f"background:{_RED}; color:white; font-weight:bold; font-size:16px;")
        self.rearm_button = QtWidgets.QPushButton("Re-arm after emergency stop")
        self.rearm_button.setVisible(False)
        for button, command in ((self.camera_button, UserCommand.TOGGLE_CAMERA),
                                (self.pause_button, UserCommand.TOGGLE_PAUSE),
                                (self.emergency_button, UserCommand.EMERGENCY_STOP),
                                (self.rearm_button, UserCommand.REARM)):
            button.clicked.connect(lambda _checked=False, c=command: self._commands.append(c))
            layout.addWidget(button)
        self.setMinimumWidth(320)

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:  # noqa: N802 (Qt naming)
        self._commands.append(UserCommand.QUIT)
        event.accept()


class QtControlPanel:
    def __init__(self, title: str = "HandMouse") -> None:
        self._app = get_qt_app()
        self._commands: Deque[UserCommand] = deque(maxlen=16)  # bounded
        self._window = _PanelWindow(title, self._commands)
        self._window.show()

    def poll(self) -> UserCommand:
        self._app.processEvents()
        return self._commands.popleft() if self._commands else UserCommand.NONE

    def update(self, status: StatusSnapshot) -> None:
        w = self._window
        camera_text = {
            CameraState.RUNNING: ("Camera: ON", _GREEN), CameraState.STARTING: ("Camera: starting...", _AMBER),
            CameraState.STOPPING: ("Camera: stopping...", _AMBER), CameraState.ERROR: ("Camera: ERROR", _RED),
            CameraState.STOPPED: ("Camera: off", _GREY),
        }[status.camera]
        w.camera_light.set_state(*camera_text)
        w.hand_light.set_state("Hand: detected" if status.hand_detected else "Hand: not detected",
                               _GREEN if status.hand_detected else _GREY)
        control_text = {
            ControlState.ACTIVE: ("Mouse control: ACTIVE", _GREEN),
            ControlState.WAITING_FOR_PALM: ("Mouse control: show an open palm", _AMBER),
            ControlState.PAUSED: ("Mouse control: paused", _AMBER),
            ControlState.EMERGENCY: ("Mouse control: EMERGENCY STOP", _RED),
            ControlState.CAMERA_OFF: ("Mouse control: off (camera off)", _GREY),
            ControlState.CAMERA_ERROR: ("Mouse control: off (camera error)", _RED),
        }[status.control]
        w.control_light.set_state(*control_text)
        w.released_label.setText({True: "Camera released: yes", False: "Camera released: NO",
                                  None: ""}[status.camera_released])
        w.message_label.setText(status.message)
        camera_on = status.camera in (CameraState.RUNNING, CameraState.STARTING)
        w.camera_button.setText("Stop camera" if camera_on else "Start camera")
        w.pause_button.setText("Resume" if status.control is ControlState.PAUSED else "Pause")
        w.rearm_button.setVisible(status.control is ControlState.EMERGENCY)

    def close(self) -> None:
        self._window.close()
        self._app.processEvents()
