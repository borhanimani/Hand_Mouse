# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Qt implementation of the pointer overlay (modern glowing ring with click pulse).

Imported only by factory.py and only when the overlay is enabled, so the rest of
the app does not need Qt. Raises ImportError if PySide6 is not installed.
"""

from __future__ import annotations

import math
import sys
import time
from typing import Optional, Tuple

from PySide6 import QtCore, QtGui, QtWidgets

from .domain import ClickButton
from .errors import OverlayError
from .pointer_overlay import PointerFrame, to_logical_coords
from .qt_support import get_qt_app, make_click_through

Color = Tuple[int, int, int]

_PULSE_SECONDS = 0.45
_PULSE_COLORS = {ClickButton.LEFT: (96, 165, 250), ClickButton.RIGHT: (251, 191, 36)}
_WINDOW_SCALE = 2.2  # window side / max diameter: room for the glow and the click pulse
_GLOW_RADIUS = 1.7  # glow radius / ring radius
_PULSE_GROWTH = 0.9  # how far the click pulse expands (fraction of the ring radius)


class _PointerWidget(QtWidgets.QWidget):
    """Transparent, click-through, always-on-top window that paints the pointer."""

    def __init__(self, side: int) -> None:
        super().__init__()
        make_click_through(self)
        self.resize(side, side)

        self._diameter = 40.0
        self._color: Color = (34, 211, 238)
        self._pressed = False
        self._pulse: Optional[float] = None  # 0 (just clicked) .. 1 (finished)
        self._pulse_color: Color = (255, 255, 255)

    def set_state(self, diameter: float, color: Color, pressed: bool,
                  pulse: Optional[float], pulse_color: Color) -> None:
        self._diameter, self._color, self._pressed = diameter, color, pressed
        self._pulse, self._pulse_color = pulse, pulse_color

    def paintEvent(self, _event: QtGui.QPaintEvent) -> None:  # noqa: N802 (Qt naming)
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        center = QtCore.QPointF(self.width() / 2, self.height() / 2)
        radius = self._diameter / 2
        self._paint_glow(painter, center, radius)
        self._paint_body(painter, center, radius)
        self._paint_ring(painter, center, radius)
        self._paint_hotspot(painter, center)
        if self._pulse is not None:
            self._paint_pulse(painter, center, radius)
        painter.end()

    def _rgba(self, alpha: int, color: Optional[Color] = None) -> QtGui.QColor:
        r, g, b = color or self._color
        return QtGui.QColor(r, g, b, max(0, min(255, alpha)))

    def _paint_glow(self, painter: QtGui.QPainter, center: QtCore.QPointF, radius: float) -> None:
        outer = radius * _GLOW_RADIUS
        gradient = QtGui.QRadialGradient(center, outer)
        gradient.setColorAt(0.0, self._rgba(0))
        gradient.setColorAt(1.0 / _GLOW_RADIUS, self._rgba(120 if self._pressed else 90))
        gradient.setColorAt(1.0, self._rgba(0))
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawEllipse(center, outer, outer)

    def _paint_body(self, painter: QtGui.QPainter, center: QtCore.QPointF, radius: float) -> None:
        gradient = QtGui.QRadialGradient(center, radius)  # frosted-glass look
        gradient.setColorAt(0.0, QtGui.QColor(255, 255, 255, 25))
        gradient.setColorAt(1.0, self._rgba(110 if self._pressed else 60))
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawEllipse(center, radius, radius)

    def _paint_ring(self, painter: QtGui.QPainter, center: QtCore.QPointF, radius: float) -> None:
        width = max(2.0, radius * (0.14 if self._pressed else 0.08))
        painter.setPen(QtGui.QPen(self._rgba(240), width))
        painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        painter.drawEllipse(center, radius, radius)

    def _paint_hotspot(self, painter: QtGui.QPainter, center: QtCore.QPointF) -> None:
        """Small centre dot marking the exact click position."""
        painter.setPen(QtGui.QPen(QtGui.QColor(15, 23, 42, 210), 1.5))
        painter.setBrush(self._rgba(255) if self._pressed else QtGui.QColor(255, 255, 255, 245))
        painter.drawEllipse(center, 4.5, 4.5)

    def _paint_pulse(self, painter: QtGui.QPainter, center: QtCore.QPointF, radius: float) -> None:
        progress = self._pulse or 0.0
        pulse_radius = radius * (1.0 + _PULSE_GROWTH * progress)
        painter.setPen(QtGui.QPen(self._rgba(int(220 * (1.0 - progress)), self._pulse_color), 1.5 + 3.0 * (1.0 - progress)))
        painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        painter.drawEllipse(center, pulse_radius, pulse_radius)


class QtPointerOverlay:
    """Draws the pointer in a transparent window that follows the cursor."""

    def __init__(self, max_diameter: int) -> None:
        self._app = get_qt_app()
        screen = QtGui.QGuiApplication.primaryScreen()
        if screen is None:
            raise OverlayError("No screen is available for the pointer overlay.")
        self._dpr = screen.devicePixelRatio()
        self._widget = _PointerWidget(math.ceil(max_diameter * _WINDOW_SCALE))
        self._pulse_started_at: Optional[float] = None
        self._pulse_color: Color = (255, 255, 255)

    def update(self, frame: Optional[PointerFrame]) -> None:
        if frame is None:
            if self._widget.isVisible():
                self._widget.hide()
        else:
            self._draw(frame, time.monotonic())
        self._app.processEvents()

    def close(self) -> None:
        self._widget.close()
        self._app.processEvents()

    def _draw(self, frame: PointerFrame, now: float) -> None:
        if frame.click is not None:
            self._pulse_started_at = now
            self._pulse_color = _PULSE_COLORS[frame.click]
        x, y = to_logical_coords(frame.x, frame.y, self._dpr, sys.platform)
        half = self._widget.width() / 2
        self._widget.move(round(x - half), round(y - half))
        self._widget.set_state(
            frame.style.diameter, frame.style.color, frame.pressed,
            self._pulse_progress(now), self._pulse_color,
        )
        if not self._widget.isVisible():
            self._widget.show()
        self._widget.update()

    def _pulse_progress(self, now: float) -> Optional[float]:
        if self._pulse_started_at is None:
            return None
        progress = (now - self._pulse_started_at) / _PULSE_SECONDS
        if progress >= 1.0:
            self._pulse_started_at = None
            return None
        return progress
