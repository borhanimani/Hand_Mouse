# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Qt implementation of the lock feedback: a small modern message at the top of the screen.

Shown only while something happens, then hidden:
  - confirming: progress ring + percentage ("hold your open palm still")
  - locked:     green frame with a check mark, for `lock_flash_s` seconds
  - released:   amber frame, for `lock_flash_s` seconds
Imported only by factory.py. Raises ImportError if PySide6 is not installed.
"""

from __future__ import annotations

from typing import Optional, Tuple

from PySide6 import QtCore, QtGui, QtWidgets

from .errors import OverlayError
from .hand_lock import LockEvent, LockState, LockUpdate
from .qt_support import get_qt_app, make_click_through

Color = Tuple[int, int, int]

_CYAN: Color = (34, 211, 238)
_GREEN: Color = (74, 222, 128)
_AMBER: Color = (251, 191, 36)
_WIDTH, _HEIGHT = 390, 104
_TOP_OFFSET = 48  # pixels from the top edge of the screen


class _ToastWidget(QtWidgets.QWidget):
    """Transparent, click-through message panel."""

    def __init__(self) -> None:
        super().__init__()
        make_click_through(self)
        self.resize(_WIDTH, _HEIGHT)
        self._accent: Color = _CYAN
        self._title = ""
        self._subtitle = ""
        self._center_text = ""
        self._progress = 0.0
        self._done = False

    def set_content(self, accent: Color, title: str, subtitle: str,
                    center_text: str, progress: float, done: bool) -> None:
        self._accent, self._title, self._subtitle = accent, title, subtitle
        self._center_text, self._progress, self._done = center_text, progress, done

    def paintEvent(self, _event: QtGui.QPaintEvent) -> None:  # noqa: N802 (Qt naming)
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        accent = QtGui.QColor(*self._accent)

        panel = QtCore.QRectF(6, 6, _WIDTH - 12, _HEIGHT - 12)  # dark glass panel with a coloured frame
        painter.setPen(QtGui.QPen(accent, 3.0))
        painter.setBrush(QtGui.QColor(15, 23, 42, 225))
        painter.drawRoundedRect(panel, 22, 22)

        ring = QtCore.QRectF(26, _HEIGHT / 2 - 27, 54, 54)
        self._paint_ring(painter, ring, accent)
        self._paint_texts(painter)
        painter.end()

    def _paint_ring(self, painter: QtGui.QPainter, ring: QtCore.QRectF, accent: QtGui.QColor) -> None:
        painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        painter.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 45), 6))
        painter.drawEllipse(ring)
        pen = QtGui.QPen(accent, 6)
        pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawArc(ring, 90 * 16, -round(360 * 16 * self._progress))  # clockwise from the top
        if self._done:
            self._paint_check(painter, ring, pen)
        else:
            font = QtGui.QFont()
            font.setPointSizeF(11)
            font.setBold(True)
            painter.setFont(font)
            painter.setPen(QtGui.QColor(255, 255, 255))
            painter.drawText(ring, QtCore.Qt.AlignmentFlag.AlignCenter, self._center_text)

    @staticmethod
    def _paint_check(painter: QtGui.QPainter, ring: QtCore.QRectF, pen: QtGui.QPen) -> None:
        pen.setWidthF(5)
        pen.setJoinStyle(QtCore.Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        x, y = ring.x(), ring.y()
        path = QtGui.QPainterPath(QtCore.QPointF(x + 15, y + 28))
        path.lineTo(x + 24, y + 37)
        path.lineTo(x + 40, y + 18)
        painter.drawPath(path)

    def _paint_texts(self, painter: QtGui.QPainter) -> None:
        title_font = QtGui.QFont()
        title_font.setPointSizeF(13)
        title_font.setBold(True)
        painter.setFont(title_font)
        painter.setPen(QtGui.QColor(255, 255, 255))
        left = QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter
        painter.drawText(QtCore.QRectF(98, 22, _WIDTH - 116, 32), left, self._title)
        sub_font = QtGui.QFont()
        sub_font.setPointSizeF(10)
        painter.setFont(sub_font)
        painter.setPen(QtGui.QColor(203, 213, 225))
        painter.drawText(QtCore.QRectF(98, 54, _WIDTH - 116, 28), left, self._subtitle)


class QtLockFeedback:
    """Shows the lock progress and results; hides itself when nothing is happening."""

    def __init__(self, flash_seconds: float) -> None:
        self._app = get_qt_app()
        screen = QtGui.QGuiApplication.primaryScreen()
        if screen is None:
            raise OverlayError("No screen is available for the lock feedback.")
        self._toast = _ToastWidget()
        area = screen.geometry()
        self._toast.move(area.x() + (area.width() - _WIDTH) // 2, area.y() + _TOP_OFFSET)
        self._flash_seconds = flash_seconds
        self._flash: Optional[Tuple[LockEvent, float]] = None  # (what happened, show until)

    def update(self, update: LockUpdate, now: float) -> None:
        if update.event is not None:
            self._flash = (update.event, now + self._flash_seconds)
        if update.state is LockState.CONFIRMING:
            self._flash = None  # a new attempt replaces an old message
            progress = update.progress
            self._show(_CYAN, "Hold your open palm still", "Matching your hand...",
                       f"{round(progress * 100)}%", progress, done=False)
        elif self._flash is not None and now < self._flash[1]:
            if self._flash[0] is LockEvent.LOCKED:
                self._show(_GREEN, "Hand locked", "You are in control", "", 1.0, done=True)
            else:
                self._show(_AMBER, "Hand released", "Show an open palm to start again", "!", 0.0, done=False)
        else:
            self._flash = None
            if self._toast.isVisible():
                self._toast.hide()
        self._app.processEvents()

    def close(self) -> None:
        self._toast.close()
        self._app.processEvents()

    def _show(self, accent: Color, title: str, subtitle: str, center_text: str,
              progress: float, done: bool) -> None:
        self._toast.set_content(accent, title, subtitle, center_text, progress, done)
        if not self._toast.isVisible():
            self._toast.show()
        self._toast.update()
