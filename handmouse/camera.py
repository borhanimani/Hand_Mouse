# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Camera adapter with an explicit lifecycle. Frames are processed in memory only.

State machine (all transitions are made under one lock):

    STOPPED --start()--> STARTING --camera opened--> RUNNING
       ^                     |                           |
       |                  stop()/error               stop()/error
       |                     v                           v
       +---- released <--- STOPPING <-------------------+        any failure --> ERROR

Safety rules:
  * ONE background thread owns the capture device. It opens it, reads it and releases
    it itself, so `release()` can never run at the same time as `read()`.
  * `stop()` only asks the thread to finish and waits a bounded time. It never calls
    `release()` from another thread. If a driver call is stuck, the state stays STOPPING
    and `released` stays False: it is reported, never hidden. If the call ever returns,
    the thread releases the device by itself.
  * Only one capture can exist in this process, and never two threads for one camera.
  * Only the newest frame is kept (no queue), so nothing piles up.
"""

from __future__ import annotations

import logging
import threading
import time
from enum import Enum
from typing import Any, Callable, Optional, Protocol, Tuple

from .config import Config
from .errors import CameraError

logger = logging.getLogger(__name__)

_MAX_INVALID_FRAMES = 30


class CameraState(Enum):
    STOPPED = "stopped"
    STARTING = "starting"
    RUNNING = "running"
    STOPPING = "stopping"
    ERROR = "error"


class Capture(Protocol):
    """What the camera thread needs from a capture device."""

    def read(self) -> Tuple[bool, Any]: ...

    def release(self) -> None: ...


class FrameSource(Protocol):
    @property
    def state(self) -> CameraState: ...

    @property
    def error_message(self) -> Optional[str]: ...

    @property
    def released(self) -> Optional[bool]:
        """True: the device was released. False: not released (yet). None: never opened."""

    def start(self) -> bool:
        """Begin capturing in the background. Returns False if it is already busy."""

    def stop(self, timeout: float = 0.0) -> bool:
        """Ask to stop. True once the camera is fully stopped and released."""

    def read(self, timeout: float = 0.1) -> Optional[Any]:
        """The newest frame not seen yet, or None. Raises CameraError if the camera failed."""

    def close(self, timeout: float = 2.0) -> bool: ...


def _is_valid_frame(frame: Any) -> bool:
    shape = getattr(frame, "shape", None)
    return shape is not None and len(shape) >= 2 and all(size > 0 for size in shape)


class _OpenCvCapture:
    """An OpenCV webcam, mirrored if wanted. Only the camera thread ever touches it."""

    def __init__(self, config: Config) -> None:
        import cv2  # imported here so the pure-logic modules never need OpenCV

        self._cv2 = cv2
        self._mirror = config.mirror
        self._capture = cv2.VideoCapture(config.camera_index)
        if not self._capture.isOpened():
            self._capture.release()
            raise CameraError(
                f"Cannot open camera {config.camera_index}. Check that it is connected, "
                "not used by another program, and that camera permission is granted."
            )
        self._capture.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))  # faster at high resolution
        self._capture.set(cv2.CAP_PROP_FRAME_WIDTH, config.frame_width)
        self._capture.set(cv2.CAP_PROP_FRAME_HEIGHT, config.frame_height)
        self._capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # no queue of old frames

    def read(self) -> Tuple[bool, Any]:
        ok, frame = self._capture.read()
        if ok and self._mirror:
            frame = self._cv2.flip(frame, 1)
        return ok, frame

    def release(self) -> None:
        self._capture.release()


def open_opencv_capture(config: Config) -> Capture:
    return _OpenCvCapture(config)


class Camera:
    """Local webcam, read on a background thread."""

    _owner_lock = threading.Lock()
    _owner: Optional["Camera"] = None  # the one Camera that currently holds a device

    def __init__(
        self,
        config: Config,
        capture_factory: Callable[[Config], Capture] = open_opencv_capture,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._config = config
        self._factory = capture_factory
        self._clock = clock
        self._condition = threading.Condition(threading.RLock())
        self._state = CameraState.STOPPED
        self._thread: Optional[threading.Thread] = None
        self._stop_requested = threading.Event()
        self._frame: Optional[Any] = None
        self._sequence = 0
        self._seen = 0
        self._error: Optional[str] = None
        self._released: Optional[bool] = None

    # ------------------------------------------------------------ properties

    @property
    def state(self) -> CameraState:
        with self._condition:
            return self._state

    @property
    def error_message(self) -> Optional[str]:
        with self._condition:
            return self._error

    @property
    def released(self) -> Optional[bool]:
        with self._condition:
            return self._released

    # ------------------------------------------------------------- lifecycle

    def start(self) -> bool:
        with self._condition:
            if self._state in (CameraState.STARTING, CameraState.RUNNING, CameraState.STOPPING):
                return False
            if self._thread is not None and self._thread.is_alive():
                self._fail("The previous capture has not finished yet (the camera driver is busy).")
                return False
            with Camera._owner_lock:
                if Camera._owner is not None and Camera._owner is not self:
                    self._fail("Another camera session is already active.")
                    return False
                Camera._owner = self
            self._state, self._error, self._released = CameraState.STARTING, None, None
            self._frame, self._sequence, self._seen = None, 0, 0
            self._stop_requested.clear()
            self._thread = threading.Thread(target=self._run, name="camera-reader", daemon=True)
            self._thread.start()
            return True

    def stop(self, timeout: float = 0.0) -> bool:
        with self._condition:
            thread = self._thread
            if thread is None or not thread.is_alive():
                return self._released is not False
            if self._state in (CameraState.STARTING, CameraState.RUNNING):
                self._state = CameraState.STOPPING
            self._stop_requested.set()
        if timeout > 0:
            thread.join(timeout)
        with self._condition:
            return not thread.is_alive() and self._released is not False

    def close(self, timeout: float = 2.0) -> bool:
        return self.stop(timeout)

    def read(self, timeout: float = 0.1) -> Optional[Any]:
        with self._condition:
            self._condition.wait_for(
                lambda: self._sequence != self._seen or self._state is CameraState.ERROR, timeout
            )
            if self._state is CameraState.ERROR:
                raise CameraError(self._error or "The camera failed.")
            if self._sequence == self._seen:
                return None
            self._seen = self._sequence
            return self._frame

    # ------------------------------------------------------- the camera thread

    def _run(self) -> None:
        capture: Optional[Capture] = None
        failure: Optional[str] = None
        try:
            capture = self._factory(self._config)
            if not self._stop_requested.is_set():
                self._set_state(CameraState.RUNNING)
                self._capture_loop(capture)
        except BaseException as exc:  # a driver or OpenCV problem must end up as a reported error
            failure = str(exc) if isinstance(exc, CameraError) else f"{type(exc).__name__} in the camera thread"
        finally:
            self._finish(capture, failure)

    def _capture_loop(self, capture: Capture) -> None:
        last_good = self._clock()
        invalid = 0
        while not self._stop_requested.is_set():
            ok, frame = capture.read()
            now = self._clock()
            if not ok:
                if now - last_good > self._config.camera_stall_s:
                    raise CameraError("The camera stopped delivering frames (disconnected?).")
                time.sleep(0.01)  # a missed frame is normal
                continue
            if not _is_valid_frame(frame):
                invalid += 1
                if invalid >= _MAX_INVALID_FRAMES:
                    raise CameraError("The camera keeps delivering invalid frames.")
                continue
            invalid, last_good = 0, now
            with self._condition:
                self._frame = frame
                self._sequence += 1
                self._condition.notify_all()

    def _finish(self, capture: Optional[Capture], failure: Optional[str]) -> None:
        released: Optional[bool] = None
        if capture is not None:
            try:
                capture.release()  # by the thread that owns the device, after its last read
                released = True
            except Exception:
                released = False
                logger.error("The camera device could not be released.")
        with self._condition:
            self._released = released
            if failure is None and released is False:
                failure = "The camera could not be released."
            self._error = failure
            self._state = CameraState.ERROR if failure else CameraState.STOPPED
            self._frame = None
            with Camera._owner_lock:
                if Camera._owner is self:
                    Camera._owner = None
            self._condition.notify_all()

    def _set_state(self, state: CameraState) -> None:
        with self._condition:
            if self._state is not CameraState.STOPPING:  # a stop request wins over "now running"
                self._state = state
            self._condition.notify_all()

    def _fail(self, message: str) -> None:
        self._error = message
        self._state = CameraState.ERROR
        self._condition.notify_all()
