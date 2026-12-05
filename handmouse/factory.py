# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Composition root: the one place that wires concrete classes together."""

from __future__ import annotations

import dataclasses
import logging
from typing import Tuple

from .app import HandMouseApp
from .camera import Camera
from .config import Config
from .control_panel import ControlPanel, NullControlPanel
from .cursor_controller import CursorController
from .cursor_mapper import CursorMapper
from .errors import ConfigError, HandMouseError
from .gesture import GestureRecognizer
from .hand_lock import HandLock
from .hand_tracker import create_hand_tracker
from .input_backend import InputLedger, PyAutoGuiBackend
from .lock_feedback import LockFeedback, NullLockFeedback
from .motion import MotionGestures
from .mouse import SystemMouse
from .pointer_overlay import NullPointerOverlay, PointerOverlay
from .pointer_style import PointerStyler
from .posture import PostureEngine
from .preview import NullPreview, OpenCvPreview
from .shortcuts import KeyboardShortcuts

logger = logging.getLogger(__name__)


def create_screen_graphics(config: Config) -> Tuple[PointerOverlay, LockFeedback]:
    """Create the on-screen pointer and lock messages, or fall back to nothing if impossible."""
    if not config.show_pointer_overlay:
        return NullPointerOverlay(), NullLockFeedback()
    try:
        # Imported late: these modules need PySide6.
        from .qt_lock_feedback import QtLockFeedback
        from .qt_pointer_overlay import QtPointerOverlay

        feedback = QtLockFeedback(config.lock_flash_s)
        try:
            return QtPointerOverlay(config.pointer_max_diameter), feedback
        except Exception:
            feedback.close()
            raise
    except (ImportError, HandMouseError) as exc:
        logger.warning("On-screen graphics unavailable (%s). Using the normal cursor and no messages.", exc)
        return NullPointerOverlay(), NullLockFeedback()


def create_control_panel(config: Config) -> ControlPanel:
    if not config.show_control_panel:
        return NullControlPanel()
    try:
        from .qt_control_panel import QtControlPanel  # imported late: needs PySide6

        return QtControlPanel(config.window_title, config.show_preview)
    except (ImportError, HandMouseError) as exc:
        logger.warning("The control panel is unavailable (%s). Use the preview window keys instead.", exc)
        return NullControlPanel()


def create_app(config: Config) -> HandMouseApp:
    backend = PyAutoGuiBackend()
    ledger = InputLedger(backend)
    mouse = SystemMouse(backend, ledger)
    width, height = mouse.screen_size
    tracker = create_hand_tracker(config)
    try:
        overlay, feedback = create_screen_graphics(config)  # before the preview: Qt must start first
        panel = create_control_panel(config)
        if not config.show_preview:
            preview = NullPreview()
        else:
            embedded_preview = getattr(panel, "create_preview", None)
            preview = embedded_preview() if callable(embedded_preview) else OpenCvPreview(
                config.window_title, config.preview_width, config.frame_width / config.frame_height
            )
        if isinstance(panel, NullControlPanel) and isinstance(preview, NullPreview) and not config.autostart_camera:
            raise ConfigError("There is nothing to start the camera with: use --autostart-camera, "
                              "or leave the control panel or the preview window on.")
        if isinstance(panel, NullControlPanel):  # nobody could restart a failed camera: end with the error
            config = dataclasses.replace(config, exit_on_camera_error=True)
        return HandMouseApp(
            config=config,
            camera=Camera(config),  # created, not started: the camera stays off until the user asks
            tracker=tracker,
            lock=HandLock(config),
            recognizer=GestureRecognizer(config),
            mapper=CursorMapper(width, height, config),
            cursor=CursorController(width, height, config.offset_decay_per_s),
            styler=PointerStyler(config),
            mouse=mouse,
            shortcuts=KeyboardShortcuts(ledger),
            postures=PostureEngine(config),
            motion=MotionGestures(config),
            overlay=overlay,
            feedback=feedback,
            preview=preview,
            panel=panel,
        )
    except BaseException:
        tracker.close()
        raise
