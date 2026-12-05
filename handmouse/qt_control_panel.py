# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Modern Qt control panel with the hand-only preview embedded in the same window."""

from __future__ import annotations

from collections import deque
from pathlib import Path
import sys
from typing import Deque, Optional, Sequence

from PySide6 import QtCore, QtGui, QtWidgets

from .camera import CameraState
from .commands import UserCommand
from .control_panel import ControlState, StatusSnapshot
from .cursor_mapper import Region
from .domain import HandPose, Landmark
from .qt_support import get_qt_app

_GREEN, _AMBER, _RED, _GREY = "#34d399", "#fbbf24", "#fb7185", "#94a3b8"
_HAND_BONES = (
    (0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (5, 9), (9, 10), (10, 11),
    (11, 12), (9, 13), (13, 14), (14, 15), (15, 16), (13, 17), (17, 18), (18, 19), (19, 20), (0, 17),
)


def _application_icon() -> QtGui.QIcon:
    bundle_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    icon_path = bundle_root / "assets" / "HandMouse.ico"
    if not icon_path.is_file():
        raise FileNotFoundError(f"Application icon is missing: {icon_path}")
    return QtGui.QIcon(str(icon_path))


class _Light(QtWidgets.QLabel):
    def set_state(self, text: str, color: str) -> None:
        self.setText(f'<span style="color:{color}; font-size:15px;">&#9679;</span>&nbsp;{text}')


class _HandPreview(QtWidgets.QWidget):
    """Draws only hand landmarks; camera frames are never passed into the UI."""

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumSize(360, 210)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
        self._hands: Sequence[HandPose] = ()
        self._controlled: Optional[HandPose] = None
        self._region: Optional[Region] = None
        self._status = "Camera is off"

    def set_frame(
        self, hands: Sequence[HandPose], controlled: Optional[HandPose],
        region: Optional[Region], status: str,
    ) -> None:
        self._hands, self._controlled, self._region, self._status = hands, controlled, region, status
        self.update()

    def paintEvent(self, _event: QtGui.QPaintEvent) -> None:  # noqa: N802 (Qt naming)
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), QtGui.QColor("#0b1220"))
        bounds = self.rect().adjusted(12, 12, -12, -40)

        if self._region is not None:
            pen = QtGui.QPen(QtGui.QColor("#334155"), 1.0, QtCore.Qt.PenStyle.DashLine)
            painter.setPen(pen)
            left = bounds.left() + self._region.left * bounds.width()
            top = bounds.top() + self._region.top * bounds.height()
            right = bounds.left() + self._region.right * bounds.width()
            bottom = bounds.top() + self._region.bottom * bounds.height()
            painter.drawRect(QtCore.QRectF(left, top, right - left, bottom - top))

        for hand in self._hands:
            controlled = hand is self._controlled
            color = QtGui.QColor("#22d3ee" if controlled else "#64748b")
            painter.setPen(QtGui.QPen(color, 2.0 if controlled else 1.2, QtCore.Qt.PenStyle.SolidLine,
                                      QtCore.Qt.PenCapStyle.RoundCap, QtCore.Qt.PenJoinStyle.RoundJoin))
            points = [QtCore.QPointF(bounds.left() + p.x * bounds.width(),
                                     bounds.top() + p.y * bounds.height()) for p in hand.landmarks]
            for start, end in _HAND_BONES:
                painter.drawLine(points[start], points[end])
            painter.setBrush(color)
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
            for point in points:
                painter.drawEllipse(point, 2.2, 2.2)
            if controlled:
                for landmark, tint in ((Landmark.THUMB_TIP, "#fbbf24"), (Landmark.INDEX_TIP, "#34d399")):
                    painter.setBrush(QtGui.QColor(tint))
                    painter.drawEllipse(points[landmark], 4.0, 4.0)

        painter.setPen(QtGui.QColor("#cbd5e1"))
        painter.setFont(QtGui.QFont("Segoe UI", 9))
        painter.drawText(QtCore.QRectF(12, self.height() - 30, self.width() - 24, 20),
                         QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter, self._status)
        painter.end()


class QtPanelPreview:
    """Preview adapter that renders into the control panel instead of opening another window."""

    def __init__(self, widget: _HandPreview) -> None:
        self._widget = widget

    def show(
        self, hands: Sequence[HandPose], controlled: Optional[HandPose],
        region: Optional[Region], status: str,
    ) -> UserCommand:
        self._widget.set_frame(hands, controlled, region, status)
        return UserCommand.NONE

    def close(self) -> None:
        pass


class _PanelWindow(QtWidgets.QWidget):
    def __init__(self, title: str, commands: Deque[UserCommand], show_preview: bool) -> None:
        super().__init__()
        self._commands = commands
        self.setWindowTitle(title)
        self.setWindowIcon(_application_icon())
        self.setMinimumWidth(440)
        self.setStyleSheet("""
            QWidget { background: #111827; color: #e2e8f0; font-family: "Segoe UI"; font-size: 10pt; }
            QLabel#heading { color: #f8fafc; font-size: 20pt; font-weight: 700; }
            QLabel#subheading { color: #94a3b8; font-size: 9pt; }
            QLabel#status { background: #1e293b; border: 1px solid #334155; border-radius: 9px;
                            padding: 8px 10px; }
            QPushButton { background: #263449; border: 1px solid #3b4b63; border-radius: 8px;
                          padding: 10px 12px; font-weight: 600; }
            QPushButton:hover { background: #33465f; }
            QPushButton#emergency { background: #be123c; border: none; color: white; font-size: 11pt; }
            QPushButton#emergency:hover { background: #e11d48; }
        """)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 18)
        layout.setSpacing(10)

        heading = QtWidgets.QLabel("HandMouse")
        heading.setObjectName("heading")
        subtitle = QtWidgets.QLabel("Offline hand control")
        subtitle.setObjectName("subheading")
        layout.addWidget(heading)
        layout.addWidget(subtitle)

        self.preview = _HandPreview()
        self.preview.setVisible(show_preview)
        layout.addWidget(self.preview)

        self.camera_light, self.hand_light, self.control_light = _Light(), _Light(), _Light()
        for widget in (self.camera_light, self.hand_light, self.control_light):
            widget.setObjectName("status")
            layout.addWidget(widget)

        self.released_label = QtWidgets.QLabel("")
        self.message_label = QtWidgets.QLabel("")
        self.message_label.setWordWrap(True)
        layout.addWidget(self.released_label)
        layout.addWidget(self.message_label)

        actions = QtWidgets.QHBoxLayout()
        self.camera_button = QtWidgets.QPushButton("Start camera")
        self.pause_button = QtWidgets.QPushButton("Pause")
        actions.addWidget(self.camera_button)
        actions.addWidget(self.pause_button)
        layout.addLayout(actions)

        self.emergency_button = QtWidgets.QPushButton("EMERGENCY STOP")
        self.emergency_button.setObjectName("emergency")
        self.emergency_button.setMinimumHeight(48)
        self.rearm_button = QtWidgets.QPushButton("Re-arm after emergency stop")
        self.rearm_button.setVisible(False)
        layout.addWidget(self.emergency_button)
        layout.addWidget(self.rearm_button)
        for button, command in ((self.camera_button, UserCommand.TOGGLE_CAMERA),
                                (self.pause_button, UserCommand.TOGGLE_PAUSE),
                                (self.emergency_button, UserCommand.EMERGENCY_STOP),
                                (self.rearm_button, UserCommand.REARM)):
            button.clicked.connect(lambda _checked=False, c=command: self._commands.append(c))

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:  # noqa: N802 (Qt naming)
        self._commands.append(UserCommand.QUIT)
        event.accept()

    def keyPressEvent(self, event: QtGui.QKeyEvent) -> None:  # noqa: N802 (Qt naming)
        commands = {
            QtCore.Qt.Key.Key_Q: UserCommand.QUIT,
            QtCore.Qt.Key.Key_Escape: UserCommand.QUIT,
            QtCore.Qt.Key.Key_P: UserCommand.TOGGLE_PAUSE,
            QtCore.Qt.Key.Key_Space: UserCommand.TOGGLE_PAUSE,
            QtCore.Qt.Key.Key_C: UserCommand.TOGGLE_CAMERA,
            QtCore.Qt.Key.Key_E: UserCommand.EMERGENCY_STOP,
            QtCore.Qt.Key.Key_R: UserCommand.REARM,
        }
        command = commands.get(event.key())
        if command is None:
            super().keyPressEvent(event)
            return
        self._commands.append(command)
        event.accept()


class QtControlPanel:
    def __init__(self, title: str = "HandMouse", show_preview: bool = True) -> None:
        self._app = get_qt_app()
        self._app.setWindowIcon(_application_icon())
        self._commands: Deque[UserCommand] = deque(maxlen=16)
        self._window = _PanelWindow(title, self._commands, show_preview)
        self._window.show()

    def create_preview(self) -> QtPanelPreview:
        return QtPanelPreview(self._window.preview)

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
