# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Application-specific exceptions (one place, so callers can catch precisely)."""


class HandMouseError(Exception):
    """Base class for every error raised on purpose by this application."""


class ConfigError(HandMouseError):
    """A configuration value is invalid."""


class CameraError(HandMouseError):
    """The camera could not be opened or stopped delivering frames."""


class TrackerError(HandMouseError):
    """The hand-tracking backend is missing or failed."""


class EmergencyStop(HandMouseError):
    """The operating-system fail-safe was triggered; the app must stop at once."""


class OverlayError(HandMouseError):
    """The on-screen pointer overlay could not be created."""
