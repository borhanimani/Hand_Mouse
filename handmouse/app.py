# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Application orchestrator. Depends only on abstractions (Protocols), never on libraries."""

from __future__ import annotations

import logging
import time
from typing import Callable, Optional, Sequence, Tuple

from .aim_history import AimHistory
from .camera import CameraState, FrameSource
from .commands import UserCommand
from .config import Config
from .control_panel import ControlPanel, ControlState, StatusSnapshot
from .cursor_controller import CursorController
from .cursor_mapper import CursorMapper
from .cursor_watchdog import CursorWatchdog
from .domain import ClickButton, CursorMode, GestureResult, HandPose, MotionResult, MouseAction, Swipe
from .errors import CameraError, EmergencyStop
from .gesture import GestureRecognizer
from .hand_lock import HandLock, LockEvent, LockState, LockUpdate
from .hand_tracker import HandTracker
from .lock_feedback import LockFeedback
from .motion import MotionGestures
from .mouse import MouseController
from .pointer_overlay import PointerFrame, PointerOverlay
from .pointer_style import PointerStyler
from .posture import Posture, PostureEngine
from .preview import Preview
from .shortcuts import SystemShortcuts
from .shutdown import ShutdownCoordinator, ShutdownReport

logger = logging.getLogger(__name__)

_FRAME_WAIT_S = 0.05  # how long to wait for a camera frame before keeping the window alive
_IDLE_S = 0.03  # pause between UI updates while the camera is off (no busy waiting)
_MAX_DT = 0.2  # longest time step used for smoothing (protects against a slow frame)
_CLICK_FLASH_SECONDS = 0.5
_NO_FRAME_NOTICE_S = 1.0  # no frame for this long while the camera runs: say so


class HandMouseApp:
    """Runs the loop: camera -> hands -> lock -> posture -> gesture or motion -> mouse -> pointer, messages, UI."""

    def __init__(
        self,
        config: Config,
        camera: FrameSource,
        tracker: HandTracker,
        lock: HandLock,
        recognizer: GestureRecognizer,
        mapper: CursorMapper,
        cursor: CursorController,
        styler: PointerStyler,
        mouse: MouseController,
        shortcuts: SystemShortcuts,
        postures: PostureEngine,
        motion: MotionGestures,
        overlay: PointerOverlay,
        feedback: LockFeedback,
        preview: Preview,
        panel: ControlPanel,
        watchdog: Optional[CursorWatchdog] = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._config = config
        self._camera = camera
        self._tracker = tracker
        self._lock = lock
        self._recognizer = recognizer
        self._mapper = mapper
        self._cursor = cursor
        self._styler = styler
        self._mouse = mouse
        self._shortcuts = shortcuts
        self._postures = postures
        self._motion = motion
        self._overlay = overlay
        self._feedback = feedback
        self._preview = preview
        self._panel = panel
        self._watchdog = watchdog or CursorWatchdog()
        self._clock = clock
        self._sleep = sleep
        self._paused = config.start_paused
        self._emergency = False  # input is disabled until the user re-arms
        self._closing = False
        self._message = ""
        self._aim = AimHistory(config.aim_history_s)
        self._posture = Posture.POINTING
        self._busy = False  # a pinch (click or drag) is in progress: the posture must not change
        self._desktop_hidden = False  # we minimised everything with a swipe down
        self._blocked = False  # the OS is ignoring our cursor moves
        self._last_time: Optional[float] = None
        self._last_hand_at = float("-inf")
        self._hand_active = False  # a hand was being followed until now
        self._ready_at: Optional[float] = None  # when the running camera was first seen
        self._last_frame_at = 0.0
        self._camera_error_reported = False
        self._screen_size = mouse.screen_size
        self._screen_checked_at = 0.0
        self._hands: Sequence[HandPose] = ()
        self._lock_update: Optional[LockUpdate] = None
        self._last_down_pos: Optional[Tuple[int, int]] = None  # where the left button last went down
        self._last_click: Optional[tuple] = None  # (ClickButton, time)
        self.shutdown_report: Optional[ShutdownReport] = None

    @property
    def camera_released(self) -> Optional[bool]:
        return self._camera.released

    def run(self) -> None:
        """Run until the user quits. Always releases every input and the camera, in a fixed order."""
        logger.info("Started. The camera is OFF until you start it (button, key C, or --autostart-camera).")
        try:
            self._loop()
        finally:
            self.shutdown_report = self._shutdown()

    # ------------------------------------------------------------------ loop

    def _loop(self) -> None:
        if self._config.autostart_camera:
            self._start_camera()
        while True:
            now = self._clock()
            self._check_screen(now)
            frame = None
            try:
                frame = self._poll_camera(now)
                if frame is not None:
                    self._process_frame(frame, now)
            except EmergencyStop as exc:  # the user pushed the real mouse into the fail-safe corner
                self._emergency_stop(str(exc))
            if frame is None and not self._camera_running():
                self._hands, self._lock_update = (), None
                self._sleep(_IDLE_S)  # nothing to wait for: do not spin
            if self._handle_commands(self._refresh_ui(now)):
                return

    def _refresh_ui(self, now: float) -> Tuple[UserCommand, UserCommand]:
        update = self._lock_update
        controlled = update.hand if update is not None else None
        status = self._status_line(update, now)
        from_preview = self._preview.show(self._hands, controlled, self._mapper.region, status)
        self._panel.update(self._snapshot(update, status))
        return from_preview, self._panel.poll()

    # ------------------------------------------------------------ the camera

    def _camera_running(self) -> bool:
        return self._camera.state is CameraState.RUNNING

    def _start_camera(self) -> None:
        if self._emergency:
            self._message = "Emergency stop is active: re-arm first."
            return
        self._camera_error_reported = False
        self._ready_at = None
        self._message = ""
        if not self._camera.start():
            self._message = self._camera.error_message or "The camera is busy."

    def _stop_camera(self) -> None:
        self._safe_state()
        self._camera.stop(0.0)  # never blocks the window; the state shows when it is released
        self._ready_at = None
        self._message = "Stopping the camera..."

    def _poll_camera(self, now: float) -> Optional[object]:
        state = self._camera.state
        if state is CameraState.ERROR and not self._camera_error_reported:
            self._on_camera_failed(self._camera.error_message or "The camera failed.")
            return None
        if state is not CameraState.RUNNING:
            self._ready_at = None
            if state is CameraState.STOPPED and self._camera.released and self._message.startswith("Stopping"):
                self._message = "Camera stopped and released."
            return None
        if self._ready_at is None:
            self._ready_at, self._last_frame_at = now, now
            self._message = ""
        try:
            frame = self._camera.read(_FRAME_WAIT_S)
        except CameraError as exc:
            self._on_camera_failed(str(exc))
            return None
        now = self._clock()
        if frame is not None:
            self._last_frame_at = now
            return frame
        if now - self._last_frame_at > self._config.camera_stall_s:  # a driver call that never returns
            self._camera.stop(0.0)
            self._on_camera_failed("The camera is not responding.")
        return None

    def _on_camera_failed(self, message: str) -> None:
        self._camera_error_reported = True
        self._safe_state()
        self._message = message
        logger.error("Camera problem: %s", message)
        if self._config.exit_on_camera_error:
            raise CameraError(message)

    # ---------------------------------------------------------- one camera frame

    def _process_frame(self, frame: object, now: float) -> None:
        assert self._ready_at is not None
        grace_over = now - self._ready_at >= self._config.startup_grace_s
        active = grace_over and not (self._paused or self._emergency or self._closing)
        hands = self._tracker.detect(frame) if active else ()
        update = self._lock.update(hands, now)
        self._log_lock_event(update)
        if update.state is LockState.SEARCHING:
            self._mapper.clear_anchor()
        other_hands = tuple(hand for hand in hands if hand is not update.hand) if update.hand is not None else ()
        self._handle_pose(update.hand, now, other_hands)
        self._feedback.update(update, now)
        self._hands, self._lock_update = hands, update

    def _handle_pose(self, pose: Optional[HandPose], now: float, other_hands: Sequence[HandPose] = ()) -> None:
        if pose is None:
            if self._hand_active and now - self._last_hand_at > self._config.hand_loss_grace_s:
                self._on_hand_lost()
            return  # a short tracking dropout changes nothing
        self._hand_active = True
        self._last_hand_at = now
        dt = min(now - self._last_time, _MAX_DT) if self._last_time is not None else 0.0
        self._last_time = now

        paired_zoom = (
            self._motion.update_two_hand_zoom(pose, other_hands, now)
            if self._config.enable_postures else None
        )
        if paired_zoom is not None:
            posture = Posture.ZOOM
        else:
            posture = self._postures.update(pose, now, self._busy) if self._config.enable_postures else Posture.POINTING
        if posture is not self._posture:
            self._change_posture(posture)
        if posture is Posture.POINTING:
            self._follow_pointer(pose, now, dt)
        else:
            self._run_motion(pose, posture, now, dt, paired_zoom)

    def _follow_pointer(self, pose: HandPose, now: float, dt: float) -> None:
        result = self._recognizer.update(pose, now)
        target = self._mapper.update(pose, now)
        x, y = self._cursor.update(target, result.cursor_mode, dt)
        self._move_cursor(x, y, now)
        self._aim.add(now, result.closeness, (x, y))
        self._aim_the_click(result, now)
        for action in result.actions:
            self._perform(action, now)
        self._busy = result.pinching
        self._update_overlay(pose, result.pressed, result.actions)

    def _aim_the_click(self, result: GestureResult, now: float) -> None:
        """Make a click land where the finger pointed BEFORE the pinch pulled the fingertip down."""
        if MouseAction.LEFT_DOWN not in result.actions and MouseAction.RIGHT_CLICK not in result.actions:
            return
        aim = self._aim.aim(result.aim_closeness)
        if aim is None:
            return
        self._cursor.snap_to(*aim)
        self._mouse.move_to(*aim)
        self._aim.clear()
        self._aim.add(now, result.closeness, aim)

    def _run_motion(
        self, pose: HandPose, posture: Posture, now: float, dt: float,
        motion_override: Optional[MotionResult] = None,
    ) -> None:
        """Scroll, zoom or swipe. The cursor stays where it is: scrolling acts on the window under it."""
        motion = motion_override if motion_override is not None else self._motion.update(pose, posture, now)
        target = self._mapper.update(pose, now)  # keeps the filters warm for when pointing resumes
        x, y = self._cursor.update(target, CursorMode.FREEZE, dt)
        self._move_cursor(x, y, now)
        self._perform_motion(motion)
        self._update_overlay(pose, False, ())

    def _change_posture(self, posture: Posture) -> None:
        logger.debug("Posture: %s", posture.name)
        self._posture = posture
        self._motion.reset(include_two_hand=False)
        if posture is Posture.ZOOM:
            self._postures.reset()
        self._aim.clear()
        self._release_recognizer()  # a pinch that was closing must not turn into a click afterwards
        self._busy = False

    def _release_recognizer(self) -> None:
        for action in self._recognizer.reset():  # releases the button if it was held
            self._perform(action, self._clock())

    def _on_hand_lost(self) -> None:
        self._hand_active = False
        self._release_recognizer()
        self._postures.reset()
        self._motion.reset()
        self._aim.clear()
        self._posture = Posture.POINTING
        self._busy = False
        self._mouse.release_all()
        self._mapper.reset()
        self._cursor.reset()
        self._styler.reset()
        self._watchdog.reset()
        self._overlay.update(None)  # no controlling hand: show the normal cursor only

    def _move_cursor(self, x: int, y: int, now: float) -> None:
        self._mouse.move_to(x, y)
        blocked = self._watchdog.update((x, y), self._mouse.position(), now)
        if blocked and not self._blocked:
            logger.warning("The operating system is not moving the cursor. If an administrator "
                           "window (such as Task Manager) is in front, run HandMouse as administrator.")
        self._blocked = blocked

    def _perform(self, action: MouseAction, now: float) -> None:
        if action is MouseAction.LEFT_DOWN:
            self._last_down_pos = self._mouse.position()
            self._mouse.press(ClickButton.LEFT)
            self._last_click = (ClickButton.LEFT, now)
        elif action is MouseAction.LEFT_UP:
            self._mouse.release(ClickButton.LEFT)
        elif action is MouseAction.LEFT_DOUBLE_CLICK:
            if self._last_down_pos is not None:  # a double click only counts at the same spot
                self._cursor.snap_to(*self._last_down_pos)
                self._mouse.move_to(*self._last_down_pos)
            self._mouse.double_click()
            self._last_click = (ClickButton.LEFT, now)
        elif action is MouseAction.RIGHT_CLICK:
            self._mouse.click(ClickButton.RIGHT)
            self._last_click = (ClickButton.RIGHT, now)

    def _perform_motion(self, motion: MotionResult) -> None:
        if motion.scroll_x or motion.scroll_y:
            self._mouse.scroll(motion.scroll_y, motion.scroll_x)
        if motion.zoom:
            self._mouse.zoom(motion.zoom)
        if motion.swipe is not None:
            self._perform_swipe(motion.swipe)

    def _perform_swipe(self, swipe: Swipe) -> None:
        """Like a three-finger touchpad: sideways switches windows, up/down shows all windows or the desktop."""
        logger.debug("Swipe %s", swipe.name)
        if swipe is Swipe.RIGHT:
            self._shortcuts.next_window()
        elif swipe is Swipe.LEFT:
            self._shortcuts.previous_window()
        elif swipe is Swipe.DOWN:
            if not self._desktop_hidden:
                self._shortcuts.show_desktop()  # minimise everything
                self._desktop_hidden = True
        elif self._desktop_hidden:  # swipe up
            self._shortcuts.show_desktop()  # bring everything back
            self._desktop_hidden = False
        else:
            self._shortcuts.task_view()  # show all windows

    def _update_overlay(self, pose: HandPose, pressed: bool, actions: Tuple[MouseAction, ...]) -> None:
        click = None
        if MouseAction.RIGHT_CLICK in actions:
            click = ClickButton.RIGHT
        elif MouseAction.LEFT_DOWN in actions or MouseAction.LEFT_DOUBLE_CLICK in actions:
            click = ClickButton.LEFT
        x, y = self._mouse.position()  # draw at the REAL cursor, so ring and cursor can never separate
        self._overlay.update(PointerFrame(x, y, self._styler.style_for(pose), pressed, click))

    # --------------------------------------------------- safety: stop, pause, re-arm

    def _safe_state(self) -> None:
        """No hand controls anything and nothing the application holds stays pressed."""
        self._on_hand_lost()
        self._lock.reset()
        self._hands, self._lock_update = (), None

    def _emergency_stop(self, reason: str) -> None:
        self._emergency = True
        self._safe_state()
        self._message = "EMERGENCY STOP. Press R (or the Re-arm button) to continue."
        logger.warning("EMERGENCY STOP (%s). All input released; gestures are disabled until re-armed.", reason)

    def _rearm(self) -> None:
        if not self._emergency:
            return
        self._emergency = False
        self._ready_at = self._clock() if self._camera_running() else None  # a new start-up grace period
        self._message = ""
        logger.info("Re-armed: show an open palm to take control.")

    def _toggle_pause(self) -> None:
        self._paused = not self._paused
        self._safe_state()  # after a pause, the hand must be matched again
        logger.info("Paused" if self._paused else "Resumed")

    def _handle_commands(self, commands: Tuple[UserCommand, UserCommand]) -> bool:
        """Returns True when the user wants to quit."""
        for command in commands:
            if command is UserCommand.QUIT:
                return True
            if command is UserCommand.TOGGLE_PAUSE:
                self._toggle_pause()
            elif command is UserCommand.TOGGLE_CAMERA:
                if self._camera.state in (CameraState.RUNNING, CameraState.STARTING):
                    self._stop_camera()
                else:
                    self._start_camera()
            elif command is UserCommand.EMERGENCY_STOP:
                self._emergency_stop("user request")
            elif command is UserCommand.REARM:
                self._rearm()
        return False

    def _check_screen(self, now: float) -> None:
        """The resolution can change while we run (a monitor is plugged in, scaling changes)."""
        if now - self._screen_checked_at < self._config.screen_check_interval_s:
            return
        self._screen_checked_at = now
        size = self._mouse.screen_size
        if size != self._screen_size:
            self._screen_size = size
            self._mapper.set_screen_size(*size)
            self._cursor.set_screen_size(*size)
            logger.info("Screen size changed to %dx%d", *size)

    # ---------------------------------------------------------------- status

    @staticmethod
    def _log_lock_event(update: LockUpdate) -> None:
        if update.event is LockEvent.LOCKED:
            logger.info("Hand locked: this hand now controls the mouse.")
        elif update.event is LockEvent.RELEASED:
            logger.info("Hand released: show an open palm to take control again.")

    def _control_state(self, update: Optional[LockUpdate]) -> ControlState:
        if self._emergency:
            return ControlState.EMERGENCY
        state = self._camera.state
        if state is CameraState.ERROR:
            return ControlState.CAMERA_ERROR
        if state is not CameraState.RUNNING:
            return ControlState.CAMERA_OFF
        if self._paused:
            return ControlState.PAUSED
        if update is not None and update.state is LockState.LOCKED and update.hand is not None:
            return ControlState.ACTIVE
        return ControlState.WAITING_FOR_PALM

    def _snapshot(self, update: Optional[LockUpdate], status: str) -> StatusSnapshot:
        return StatusSnapshot(
            camera=self._camera.state,
            camera_released=self._camera.released,
            hand_detected=bool(self._hands),
            control=self._control_state(update),
            message=self._message or status,
        )

    def _status_line(self, update: Optional[LockUpdate], now: float) -> str:
        if self._emergency:
            return "EMERGENCY STOP - press R to re-arm"
        state = self._camera.state
        if state is CameraState.ERROR:
            return f"CAMERA ERROR: {self._message}"
        if state is not CameraState.RUNNING:
            return self._message or "CAMERA OFF - press C to start"
        if self._paused:
            return "PAUSED (P/Space = resume, Q = quit)"
        if now - self._last_frame_at > _NO_FRAME_NOTICE_S:
            return "WAITING FOR THE CAMERA..."
        if now - (self._ready_at or now) < self._config.startup_grace_s:
            return "CAMERA STARTING..."
        if self._blocked:
            return "CURSOR BLOCKED - admin window? run as administrator"
        if update is None or update.state is LockState.SEARCHING:
            return "SHOW YOUR OPEN PALM TO TAKE CONTROL" if self._config.require_hand_lock else "ACTIVE - no hand detected"
        if update.state is LockState.CONFIRMING:
            return f"MATCHING {round(update.progress * 100)}% - hold your open palm still"
        if update.hand is not None and self._posture is not Posture.POINTING:
            return f"{self._posture.name} MODE"
        if self._last_click and now - self._last_click[1] < _CLICK_FLASH_SECONDS:
            button: ClickButton = self._last_click[0]
            return f"{button.name} CLICK"
        return "ACTIVE" if update.hand is not None else "ACTIVE - hand lost"

    # -------------------------------------------------------------- shutdown

    def _shutdown(self) -> ShutdownReport:
        """Fixed order: stop input, release held inputs, stop and release the camera, close the rest."""
        timeout = self._config.camera_stop_timeout_s
        coordinator = ShutdownCoordinator(self._clock)
        coordinator.add("disable gesture input", self._disable_input)
        coordinator.add("release held mouse buttons and keys", self._mouse.release_all)
        coordinator.add("stop the camera and release it", lambda: self._camera.close(timeout), timeout + 0.5)
        coordinator.add("close the control panel", self._panel.close)
        coordinator.add("close the lock messages", self._feedback.close)
        coordinator.add("close the pointer ring", self._overlay.close)
        coordinator.add("close the preview", self._preview.close)
        coordinator.add("close the hand tracker", self._tracker.close)
        report = coordinator.run()
        if report.ok:
            logger.info("Shutdown complete. Camera released: %s.", "yes" if self._camera.released is not False else "NO")
        else:
            logger.error("Shutdown finished with problems: %s", ", ".join(s.name for s in report.failed))
        return report

    def _disable_input(self) -> None:
        self._closing = True
        self._emergency = True
        self._on_hand_lost()
