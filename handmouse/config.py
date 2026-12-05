# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Central, validated, immutable configuration."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

from .errors import ConfigError

Color = Tuple[int, int, int]


@dataclass(frozen=True)
class Config:
    """All tunable values of the application.

    Distances between fingertips are divided by the palm size (wrist to
    middle-finger knuckle), so they do not depend on how far the hand is from
    the camera. "Palm sizes" below means that unit.
    """

    # --- camera ---
    camera_index: int = 0
    frame_width: int = 1280  # more pixels on a far-away hand = steadier fingertips
    frame_height: int = 720
    mirror: bool = True
    camera_stall_s: float = 5.0  # no frame for this long: the camera is reported as failed
    autostart_camera: bool = False  # the camera only starts when the user asks (button, key C, or --autostart-camera)
    startup_grace_s: float = 0.6  # after the camera starts, no input is generated for this long
    camera_stop_timeout_s: float = 2.0  # how long closing the app waits for the camera to be released
    exit_on_camera_error: bool = False  # True when there is no control panel to show the error and restart
    hand_model_path: str = ""  # the hand_landmarker.task model file (empty: look in the standard places)

    # --- hand detection ---
    min_detection_confidence: float = 0.7
    min_tracking_confidence: float = 0.6
    max_hands: int = 2  # both hands are needed for the two-hand zoom gesture
    model_complexity: int = 1  # 0 = faster but less precise, 1 = more precise

    # --- pointer: the hand moves inside a region that scales with the hand's size ---
    active_margin: float = 0.08  # the region keeps this fraction away from the frame edges
    reach_palms: float = 5.0  # region width in palm sizes: smaller = faster pointer
    edge_gain: float = 1.15  # >1: screen edges are reached before the region edge
    palm_smoothing: float = 0.10  # smooths the palm size that scales the region
    cursor_min_cutoff_near: float = 1.2  # Hz: lower = steadier but laggier (hand close)
    cursor_min_cutoff_far: float = 0.5  # same, for a far hand (needs more steadiness)
    steady_radius: float = 0.004  # resting dead zone, as a fraction of the screen width (0 = off)
    steady_far_gain: float = 1.0  # the dead zone grows by this factor for a far hand
    cursor_beta: float = 12.0  # higher = less lag during fast movement
    offset_decay_per_s: float = 4.0  # how fast the cursor re-aligns with the finger after a click

    # --- gestures ---
    pinch_close_ratio: float = 0.25  # at or below this, a pinch "closes" (press)
    pinch_open_ratio: float = 0.32  # at or above this, a pinch "opens" (release); low = fast double pinches work
    cursor_hold_ratio: float = 0.50  # below this, the cursor is frozen
    pinch_far_gain: float = 0.35  # pinch thresholds grow by up to 35% for a far hand
    ratio_smoothing: float = 0.6  # 1.0 = raw; smooths the fingertip distances
    click_cooldown_s: float = 0.10  # minimum time between two pinches
    double_click_window_s: float = 1.0  # a 2nd pinch this soon, at the same spot, is a double click
    aim_ratio: float = 0.9  # fingers this far apart (palm sizes) count as "not pinching yet": the click aims where the cursor was then
    aim_history_s: float = 0.6  # how far back the click may look for that spot
    closing_speed_palms: float = 0.05  # fingers closing faster than this per frame freeze the cursor early
    closing_freeze_s: float = 0.25  # ... for this long
    drag_threshold_palms: float = 0.4  # move this far while pinching to start a drag
    max_press_s: float = 30.0  # safety: a pinch held longer than this releases the button
    hand_loss_grace_s: float = 0.35  # tracking dropouts shorter than this change nothing

    # --- hand postures: scroll, window switching, zoom ---
    enable_postures: bool = True  # False: the hand only points and clicks
    finger_extended_ratio: float = 1.25  # a finger counts as stretched at or above this reach ratio
    finger_curled_ratio: float = 1.10  # ... and as curled at or below this (between: unchanged)
    posture_enter_s: float = 0.20  # a posture must be held this long before it takes effect
    posture_exit_s: float = 0.10  # ... and its end must last this long
    two_finger_together_max: float = 0.45  # index-middle tip gap (palm sizes): at most this = together
    three_finger_together_max: float = 0.55  # three fingers count as side by side up to this gap

    # --- scrolling (two fingers) ---
    natural_scrolling: bool = False  # False: hand down = scroll down (Windows touchpad default)
    scroll_notches_per_palm: float = 4.0  # wheel notches per palm size of hand travel
    scroll_deadband_palms: float = 0.04  # tremor smaller than this does not scroll
    scroll_release_gap: float = 0.58  # spreading the two fingers this far stops scrolling immediately
    scroll_axis_lock_palms: float = 0.15  # travel needed to decide vertical or horizontal
    axis_dominance: float = 1.6  # one direction must beat the other by this factor to win
    axis_idle_reset_s: float = 0.4  # a pause this long lets you pick the other direction
    max_scroll_notches_per_frame: int = 6

    # --- zoom (both hands pinched) ---
    two_hand_zoom_min_gap_palms: float = 0.8
    two_hand_zoom_max_gap_palms: float = 4.5
    two_hand_zoom_enter_s: float = 0.18  # both pinches must be held before zoom starts
    two_hand_zoom_step_palms: float = 0.12
    max_two_hand_zoom_steps_per_frame: int = 3

    # --- window switching and desktop (three fingers) ---
    swipe_distance_palms: float = 1.3  # hand travel that counts as a swipe
    swipe_window_s: float = 0.6  # ... within this time
    swipe_cooldown_s: float = 0.6  # minimum time between swipes
    swipe_rearm_still_s: float = 0.35  # after a swipe, the way back is ignored until the hand pauses this long
    swipe_still_palms: float = 0.2  # "paused" = moved less than this

    # --- on-screen pointer (grows and changes colour as the hand moves away) ---
    show_pointer_overlay: bool = True
    pointer_min_diameter: int = 20  # pixels, hand close to the camera
    pointer_max_diameter: int = 30  # pixels, capped while the colour gradient continues
    near_palm_size: float = 0.22  # palm size (in image heights) that counts as "close"
    far_palm_size: float = 0.05  # palm size that counts as "far"
    pointer_style_smoothing: float = 0.15  # 1.0 = instant, smaller = calmer size/colour changes
    pointer_colors: Tuple[Color, ...] = (  # close -> middle -> far
        (34, 211, 238),  # cyan
        (167, 139, 250),  # violet
        (251, 113, 133),  # rose
    )

    # --- hand lock (deliberate activation, one controlling hand at a time) ---
    require_hand_lock: bool = True  # False: the first hand seen controls the mouse
    lock_hold_s: float = 1.2  # how long the open palm must be held (roughly) still
    lock_still_tolerance_palms: float = 0.5  # how far the hand may wander while holding (palm sizes)
    lock_anchor_follow: float = 0.1  # the "still" reference follows slow drift by this much per frame
    lock_grace_s: float = 0.35  # the palm may be unrecognised for this long without restarting
    lock_release_s: float = 1.0  # how long the locked hand may be missing before release
    lock_max_jump: float = 0.25  # max wrist movement between frames to be "the same hand"
    open_palm_extension_ratio: float = 1.2  # finger tip / middle joint reach from the wrist
    lock_flash_s: float = 1.2  # how long the "locked" / "released" message stays on screen

    # --- user interface ---
    show_preview: bool = True
    show_control_panel: bool = True
    screen_check_interval_s: float = 1.0  # how often a change of screen resolution is looked for
    preview_width: int = 480  # the preview is small on purpose: cheap to draw
    window_title: str = "HandMouse"
    start_paused: bool = False

    def __post_init__(self) -> None:
        if self.camera_index < 0:
            raise ConfigError("camera_index must be >= 0")
        if self.frame_width <= 0 or self.frame_height <= 0:
            raise ConfigError("frame size must be positive")
        if self.camera_stall_s <= 0:
            raise ConfigError("camera_stall_s must be > 0")
        if self.startup_grace_s < 0:
            raise ConfigError("startup_grace_s must be >= 0")
        if self.camera_stop_timeout_s <= 0 or self.screen_check_interval_s <= 0:
            raise ConfigError("camera_stop_timeout_s and screen_check_interval_s must be > 0")
        for name in ("min_detection_confidence", "min_tracking_confidence"):
            if not 0.0 <= getattr(self, name) <= 1.0:
                raise ConfigError(f"{name} must be between 0 and 1")
        if not 1 <= self.max_hands <= 4:
            raise ConfigError("max_hands must be between 1 and 4")
        if self.model_complexity not in (0, 1):
            raise ConfigError("model_complexity must be 0 or 1")
        if not 0.0 <= self.active_margin < 0.5:
            raise ConfigError("active_margin must be in [0, 0.5)")
        if self.reach_palms <= 0:
            raise ConfigError("reach_palms must be > 0")
        if self.edge_gain < 1.0:
            raise ConfigError("edge_gain must be >= 1")
        if not 0.0 < self.palm_smoothing <= 1.0:
            raise ConfigError("palm_smoothing must be in (0, 1]")
        for name in ("cursor_min_cutoff_near", "cursor_min_cutoff_far", "offset_decay_per_s"):
            if getattr(self, name) <= 0:
                raise ConfigError(f"{name} must be > 0")
        if self.cursor_beta < 0:
            raise ConfigError("cursor_beta must be >= 0")
        if not 0.0 <= self.steady_radius < 0.05:
            raise ConfigError("steady_radius must be in [0, 0.05)")
        if self.steady_far_gain < 0:
            raise ConfigError("steady_far_gain must be >= 0")
        if not 0.0 < self.pinch_close_ratio < self.pinch_open_ratio <= self.cursor_hold_ratio:
            raise ConfigError(
                "ratios must satisfy 0 < pinch_close_ratio < pinch_open_ratio <= cursor_hold_ratio"
            )
        if self.aim_ratio <= 0 or self.aim_history_s <= 0 or self.closing_speed_palms <= 0:
            raise ConfigError("aim_ratio, aim_history_s and closing_speed_palms must be > 0")
        if self.closing_freeze_s < 0:
            raise ConfigError("closing_freeze_s must be >= 0")
        if self.pinch_far_gain < 0:
            raise ConfigError("pinch_far_gain must be >= 0")
        if not 0.0 < self.ratio_smoothing <= 1.0:
            raise ConfigError("ratio_smoothing must be in (0, 1]")
        for name in ("click_cooldown_s", "double_click_window_s", "hand_loss_grace_s"):
            if getattr(self, name) < 0:
                raise ConfigError(f"{name} must be >= 0")
        for name in ("drag_threshold_palms", "max_press_s"):
            if getattr(self, name) <= 0:
                raise ConfigError(f"{name} must be > 0")
        if not 0 < self.pointer_min_diameter <= self.pointer_max_diameter:
            raise ConfigError("need 0 < pointer_min_diameter <= pointer_max_diameter")
        if not 0.0 < self.far_palm_size < self.near_palm_size <= 1.0:
            raise ConfigError("need 0 < far_palm_size < near_palm_size <= 1")
        if not 0.0 < self.pointer_style_smoothing <= 1.0:
            raise ConfigError("pointer_style_smoothing must be in (0, 1]")
        if len(self.pointer_colors) < 2 or any(
            len(c) != 3 or any(not 0 <= v <= 255 for v in c) for c in self.pointer_colors
        ):
            raise ConfigError("pointer_colors needs at least 2 RGB colours with values 0-255")
        for name in ("lock_hold_s", "lock_still_tolerance_palms", "lock_max_jump", "lock_flash_s"):
            if getattr(self, name) <= 0:
                raise ConfigError(f"{name} must be > 0")
        if not 0.0 < self.lock_anchor_follow <= 1.0:
            raise ConfigError("lock_anchor_follow must be in (0, 1]")
        if self.lock_grace_s < 0:
            raise ConfigError("lock_grace_s must be >= 0")
        if not 0.0 < self.finger_curled_ratio < self.finger_extended_ratio:
            raise ConfigError("need 0 < finger_curled_ratio < finger_extended_ratio")
        for name in ("posture_enter_s", "posture_exit_s", "three_finger_together_max", "scroll_notches_per_palm",
                     "scroll_axis_lock_palms", "axis_idle_reset_s", "swipe_distance_palms", "swipe_window_s",
                     "swipe_still_palms", "two_hand_zoom_enter_s", "two_hand_zoom_step_palms"):
            if getattr(self, name) <= 0:
                raise ConfigError(f"{name} must be > 0")
        for name in ("scroll_deadband_palms", "swipe_cooldown_s", "swipe_rearm_still_s"):
            if getattr(self, name) < 0:
                raise ConfigError(f"{name} must be >= 0")
        if self.scroll_release_gap <= self.two_finger_together_max:
            raise ConfigError("scroll_release_gap must be greater than two_finger_together_max")
        if not 0 < self.two_hand_zoom_min_gap_palms < self.two_hand_zoom_max_gap_palms:
            raise ConfigError("two-hand zoom gap limits must be positive and increasing")
        if self.axis_dominance < 1.0:
            raise ConfigError("axis_dominance must be >= 1")
        if self.max_scroll_notches_per_frame < 1 or self.max_two_hand_zoom_steps_per_frame < 1:
            raise ConfigError("max notches/steps per frame must be >= 1")
        if self.lock_release_s < 0:
            raise ConfigError("lock_release_s must be >= 0")
        if self.open_palm_extension_ratio <= 1.0:
            raise ConfigError("open_palm_extension_ratio must be > 1")
        if self.preview_width < 100:
            raise ConfigError("preview_width must be >= 100")
