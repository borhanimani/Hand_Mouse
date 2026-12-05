# Configuration and Tuning

Defaults live in `handmouse/config.py` (class `Config`). A few values can be
changed from the command line; the others are edited in `Config`. Settings are
validated at start-up. "Palm size" is the unit that keeps measurements
independent of distance.

## Command line

`python -m handmouse --camera 1 --reach 4 --margin 0.1 --no-preview --no-overlay --no-lock --no-postures --start-paused -v`

## Camera and detection

| Setting | Default | Meaning | Tune it when |
|---|---|---|---|
| `camera_index` (`--camera`) | 0 | Which camera | Several cameras |
| `frame_width` / `frame_height` | 1280 x 720 | Capture size | Lower if slow; keep high for far hands |
| `mirror` | True | Flip like a mirror | Movement feels reversed |
| `camera_stall_s` | 5 | Seconds without a frame before the camera is reported as failed | A slow camera wakes up late |
| `autostart_camera` (`--autostart-camera`) | False | Start the camera at launch. Off by default: the camera only starts when you ask | You run without a panel or preview |
| `startup_grace_s` | 0.6 | No input is generated for this long after the camera starts | |
| `camera_stop_timeout_s` | 2 | How long closing the app waits for the camera to be released | |
| `hand_model_path` (`--model`) | empty | Path to `hand_landmarker.task` (empty: standard places) | The model is stored elsewhere |
| `min_detection_confidence` / `min_tracking_confidence` | 0.7 / 0.6 | Confidence to find / keep a hand | Hand missed (lower) or false hands (raise) |
| `max_hands` | 2 | Hands tracked at once | Two are needed for two-hand zoom; increasing this further can make MediaPipe slower |
| `model_complexity` | 1 | 0 = faster, 1 = more precise | The app lags (try 0) |

## Pointer movement

| Setting | Default | Meaning | Tune it when |
|---|---|---|---|
| `reach_palms` (`--reach`) | 5 | Hand travel (in palm widths) to cross the screen | Smaller = faster pointer, larger = slower and steadier |
| `active_margin` (`--margin`) | 0.08 | The control area stays this far from the image edges | Hand tracking is poor near the edges (raise) |
| `edge_gain` | 1.15 | Above 1: screen edges and corners are reached before the area's edge | Corners are hard to reach (raise) |
| `palm_smoothing` | 0.10 | Smooths the palm size that scales the area | The pointer swims when you tilt the hand (lower) |
| `cursor_min_cutoff_near` / `_far` | 1.2 / 0.5 | Steadiness at rest (Hz). Lower = steadier but laggier | Shaky when far (lower `_far`) |
| `steady_radius` | 0.004 | Resting dead zone, as a fraction of the screen width (about 8 px on a 1920 px screen). While the finger stays inside this circle the cursor does not move at all. 0 turns it off | The cursor still wobbles when your hand rests (raise, for example 0.008) or small adjustments feel stuck (lower) |
| `steady_far_gain` | 1.0 | The dead zone grows by this factor for a far hand (1.0 = twice as big when far) | Far-away hand wobbles more |
| `cursor_beta` | 12 | Lag during fast movement. Higher = less lag | Fast moves feel sluggish (raise) or overshoot (lower) |
| `offset_decay_per_s` | 4 | How fast the cursor re-aligns with the finger after a pinch | Cursor drifts back too slowly or too fast |

## Gestures

| Setting | Default | Meaning | Tune it when |
|---|---|---|---|
| `pinch_close_ratio` | 0.25 | A pinch presses at or below this | Clicks do not register (raise a little) or trigger too easily (lower) |
| `pinch_open_ratio` | 0.32 | A pinch releases at or above this. Low on purpose, so a quick double pinch only needs to open a little | Double presses appear (raise) or fast double pinches are missed (lower, but keep it above `pinch_close_ratio`) |
| `cursor_hold_ratio` | 0.50 | The cursor freezes below this | Freezes in a relaxed pose (lower, not below the open ratio) |
| `pinch_far_gain` | 0.35 | Thresholds grow by up to this fraction for a far hand | Clicks fail when far (raise) or misfire when far (lower) |
| `ratio_smoothing` | 0.6 | 1 = raw; lower smooths fingertip distances | Flickering clicks (lower) |
| `click_cooldown_s` | 0.10 | Minimum time between two pinches | Accidental repeats |
| `double_click_window_s` | 1.0 | A 2nd pinch this soon (after the first one started) at the same spot is a double click | Double click is too hard (raise) or happens by accident (lower) |
| `aim_ratio` | 0.9 | Fingertips this far apart (palm sizes) count as "not pinching yet"; the click aims where the cursor was then | A click still lands off-target (raise) |
| `aim_history_s` | 0.6 | How far back the click may look for that spot | |
| `closing_speed_palms` | 0.05 | Fingers closing faster than this per frame freeze the cursor early | The cursor still dips as you pinch (lower) or freezes while you merely wiggle your fingers (raise) |
| `closing_freeze_s` | 0.25 | How long that early freeze lasts | |
| `drag_threshold_palms` | 0.4 | Move this far while pinching to start a drag | Drags start too early (raise) or too late (lower) |
| `max_press_s` | 30 | Safety: a pinch held this long releases the button | |
| `hand_loss_grace_s` | 0.35 | Tracking dropouts shorter than this change nothing | Drags drop when tracking flickers (raise) |

## Hand lock

| Setting | Default | Meaning |
|---|---|---|
| `require_hand_lock` (`--no-lock`) | True | False: the first hand seen controls the mouse |
| `lock_hold_s` | 1.2 | Seconds the open palm must be held (roughly) still |
| `lock_still_tolerance_palms` | 0.5 | How far the hand may wander while holding, in palm sizes. A clear, quick move beyond this restarts the hold |
| `lock_anchor_follow` | 0.1 | The "still" reference follows slow drift by this much per frame, so slow drifting never restarts the hold |
| `lock_grace_s` | 0.35 | The palm may go unrecognised this long without restarting the hold |
| `lock_release_s` | 1.0 | Seconds the hand may be missing before control is released |
| `lock_max_jump` | 0.25 | Max wrist movement between frames to count as the same hand |
| `open_palm_extension_ratio` | 1.2 | How far fingers must extend to count as an open palm |
| `lock_flash_s` | 1.2 | How long the "locked" / "released" message stays |

## Postures: scroll, zoom, window switching

| Setting | Default | Meaning |
|---|---|---|
| `enable_postures` (`--no-postures`) | True | False: the hand only points, clicks and drags |
| `finger_extended_ratio` / `finger_curled_ratio` | 1.25 / 1.10 | A finger counts as stretched at or above the first, curled at or below the second; in between it keeps its last state |
| `posture_enter_s` / `posture_exit_s` | 0.20 / 0.10 | How long a posture must be held to start / stop |
| `two_finger_together_max` | 0.45 | Index-middle tip gap (palm sizes) up to which the two fingers count as "together" (scroll) |
| `three_finger_together_max` | 0.55 | Three fingers count as side by side up to this gap |
| `natural_scrolling` | False | False: hand down = scroll down. True: the opposite |
| `scroll_notches_per_palm` | 4 | Wheel notches per palm size of hand travel (scroll speed) |
| `scroll_deadband_palms` | 0.04 | Tremor smaller than this does not scroll |
| `scroll_release_gap` | 0.58 | Spreading the index and middle fingers beyond this immediately stops scroll |
| `scroll_axis_lock_palms` | 0.15 | Travel needed to choose vertical or horizontal |
| `axis_dominance` | 1.6 | One direction must beat the other by this factor (also used for swipes). Higher = stricter |
| `axis_idle_reset_s` | 0.4 | A pause this long lets you pick the other direction |
| `max_scroll_notches_per_frame` | 6 | Safety limit |
| `swipe_distance_palms` | 1.3 | Hand travel that counts as a swipe |
| `swipe_window_s` | 0.6 | ... within this time |
| `swipe_cooldown_s` | 0.6 | Minimum time between swipes |
| `swipe_rearm_still_s` / `swipe_still_palms` | 0.35 / 0.2 | After a swipe, the way back is ignored until the hand pauses this long (moving less than this) |
| `two_hand_zoom_min_gap_palms` / `two_hand_zoom_max_gap_palms` | 0.8 / 4.5 | Allowed separation of the two pinched hands |
| `two_hand_zoom_enter_s` | 0.18 | Time both pinches must be held before zoom starts |
| `two_hand_zoom_step_palms` | 0.12 | Change in normalized hand separation for one zoom step |
| `max_two_hand_zoom_steps_per_frame` | 3 | Safety limit |

## On-screen pointer and preview

| Setting | Default | Meaning |
|---|---|---|
| `show_pointer_overlay` (`--no-overlay`) | True | Draw the ring and the lock messages |
| `pointer_min_diameter` / `pointer_max_diameter` | 20 / 50 | Ring size (pixels), hand near / far; size caps at the middle colour stop while colour continues changing |
| `near_palm_size` / `far_palm_size` | 0.22 / 0.05 | Palm size (in image heights) counted as near / far. Also used for distance-aware steadiness and pinch thresholds |
| `pointer_style_smoothing` | 0.15 | Calmer size and colour changes |
| `pointer_colors` | cyan, violet, rose | RGB gradient from near to far |
| `show_preview` (`--no-preview`) | True | Small window with the hand drawing |
| `show_control_panel` (`--no-panel`) | True | The control panel (status lights, camera / pause / emergency buttons); with Qt, the hand preview is embedded here |
| `screen_check_interval_s` | 1 | How often a change of screen resolution is looked for |
| `preview_width` | 480 | Preview width in pixels (small = cheap to draw) |
| `start_paused` (`--start-paused`) | False | Start with control paused |

Rules enforced at start-up include
`0 < pinch_close_ratio < pinch_open_ratio <= cursor_hold_ratio` and
`0 < far_palm_size < near_palm_size <= 1`.
