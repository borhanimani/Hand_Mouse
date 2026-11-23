# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Qt helpers shared by the on-screen overlays. Needs PySide6 (ImportError if missing)."""

from __future__ import annotations

import os
import sys

from PySide6 import QtCore, QtWidgets


def get_qt_app() -> QtWidgets.QApplication:
    """Return the one QApplication, creating it on first use."""
    # On Linux, OpenCV points Qt at its own plugin folder, which would break this
    # Qt. Hide that variable while Qt starts, then put it back for OpenCV.
    hidden = {}
    for name in ("QT_QPA_PLATFORM_PLUGIN_PATH", "QT_QPA_FONTDIR"):
        value = os.environ.get(name)
        if value and "cv2" in value:
            hidden[name] = os.environ.pop(name)
    try:
        return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    finally:
        os.environ.update(hidden)


def make_click_through(widget: QtWidgets.QWidget) -> None:
    """Make a window transparent, always on top, unfocusable and invisible to the mouse."""
    window_type = QtCore.Qt.WindowType
    flags = (
        window_type.FramelessWindowHint
        | window_type.WindowStaysOnTopHint
        | window_type.WindowTransparentForInput
        | window_type.WindowDoesNotAcceptFocus
    )
    if sys.platform != "darwin":
        flags |= window_type.Tool  # no taskbar entry (it would hide on macOS)
    if sys.platform.startswith("linux"):
        flags |= window_type.X11BypassWindowManagerHint
    widget.setWindowFlags(flags)
    widget.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground, True)
    widget.setAttribute(QtCore.Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
    widget.setAttribute(QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
