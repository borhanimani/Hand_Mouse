# Design Decisions

## 1. Distance-independent measurements ("palm size")

Pixel distances change when the hand moves toward or away from the camera, so
every fingertip distance is divided by the **palm size** (wrist to
middle-finger knuckle). A pinch is the same gesture at 30 cm or 3 m. The image
aspect ratio is applied so distances are correct on 4:3 and 16:9 frames.

## 2. Hysteresis and smoothing for pinches

Landmarks jitter. `PinchLatch` closes at a ratio of 0.25 and only opens at 0.32 (a narrow band on purpose, so a fast double pinch that opens only slightly still registers);
between them it keeps its state. The ratios are also lightly smoothed. For a far
hand (fewer pixels, noisier fingertips) the thresholds grow by up to 35%
(`pinch_far_gain`), so pinches stay easy to make at a distance.

## 3. A pinch is a real button press, not a one-shot click

Closing the pinch presses the left button; opening releases it. A quick pinch is
a click; pinching and moving is a **drag**. This is what lets you move windows,
select text and drag files. Safety nets: losing the hand releases the button
(after a short grace period for tracking dropouts), `release_all()` runs on every
exit path, and a button held longer than `max_press_s` is released.

## 4. Double click

Two pinches (within 1.0 s of each other) at the same spot (within 0.7 palm sizes) are
sent as one real double click at the position of the first. This is more
forgiving than relying on the operating system's 0.5 s double-click timer, which
is too tight for a pinch gesture. A drag is never part of a double click, and a
third pinch starts fresh.

## 4b. Clicks land where you pointed, not where the finger dipped

When you pinch, the index fingertip moves toward the thumb (usually downward), which
would drag the cursor down and make the click land too low. Two things prevent it:

- **Early freeze:** the moment the fingers start to come together fast (more than 0.05
  palm per frame while still fairly apart), the cursor freezes for 0.25 s. The cursor
  therefore stops before most of the dip has happened.
- **Aim look-back:** the app remembers the cursor's last 0.6 s together with how far
  apart the fingers were. When a click happens, the cursor first returns to where it
  was the last time the fingers were clearly apart (or, for relaxed fingers that are
  never "clearly apart", where they were widest, which is where the closing started).
  The click then goes there. This is the same idea as a touchscreen using the
  touch-down point.

For a drag, the cursor also moves relative to the aimed spot, so the drag starts exactly
there.

## 5. Cursor = target + offset

The finger's mapped position is the *target*. The cursor is `target + offset`:

- **FOLLOW:** the offset fades, so the cursor re-aligns with the finger smoothly.
- **FREEZE** (a pinch is closing or the button is down but no drag yet): the
  cursor stays still; the offset absorbs the finger's movement. This keeps clicks
  precise, because the fingertip moves while pinching.
- **DRAG:** the offset stays constant, so the cursor moves exactly like the hand,
  starting from where it was. When the pinch starts to loosen, the cursor freezes
  just before the release, so the drop lands where you meant.

Because of the offset the cursor never jumps when a pinch starts or ends.

## 6. A control area that scales with the hand (work from where you stand)

The farther the hand, the smaller it looks and the less it moves in the image.
The control area (the part of the image that covers the whole screen) therefore
has a width of `reach_palms` palm widths, and the same shape as the screen so
horizontal and vertical speed match. It is:

- centred on the fingertip position when the hand was matched (the "anchor"),
  so you can stand anywhere in the camera's view;
- capped to stay inside the image (`active_margin`), and shifted inward if the
  anchor is close to an edge;
- helped by `edge_gain`, so screen edges and corners are reached before the
  hand reaches the area's border (hand tracking is weakest near image edges).

The palm size that scales the area is smoothed, so tilting the hand does not
make the pointer swim. To re-centre, lower the hand and match it again.

## 7. One Euro filter instead of a fixed smoother

A fixed smoother is either shaky or laggy. The One Euro filter smooths strongly
while the hand is nearly still (kills tremor, which is amplified when far) and
hardly at all during fast movement (low lag). Its resting steadiness is stronger
for a far hand (`cursor_min_cutoff_far`).

### Resting dead zone (easier clicking)

A hand is never perfectly still, and the tremor is amplified into cursor movement
(more so when far). So after the filter, a **dead zone** holds the cursor
perfectly still while the fingertip stays inside a small circle (default 0.4% of
the screen width, twice that for a far hand). When the finger leaves the circle,
the cursor follows at the circle's edge, so it is never more than that radius away
from where the finger points. This makes it easy to rest on a small item and
click, while normal movement is not slowed down. The resting steadiness of the
filter is also a little stronger than before.

## 7b. Postures: scroll, zoom and window switching

Which **fingers** are stretched decides what the hand is doing, so these gestures
never clash with the thumb-based pinch clicks:

| Posture | Fingers | Action |
|---|---|---|
| POINTING (default) | anything else | cursor follows the index finger; pinches click and drag |
| SCROLL | index + middle stretched and together, ring + pinky curled | scroll |
| ZOOM | both hands pinch thumb + index and remain 0.8-4.5 palm widths apart | Ctrl + wheel |
| SWIPE | index + middle + ring stretched and side by side, pinky curled | Alt+Tab, show desktop, task view |

How conflicts and flicker are avoided:

- Each finger has two thresholds (stretched / curled); a half-bent finger keeps its
  last state.
- A posture must be held 0.2 s to start and 0.1 s to end.
- While a pinch is closed or a button is held, the posture cannot change, and
  when a posture ends, a pinch that is already closed must open before it can
  click. So a gesture cannot turn into an accidental click, or the reverse.
- Two-hand zoom requires both pinches and a bounded inter-hand distance. It
  waits briefly before activation and ends as soon as either pinch or the range
  check fails.
- Scroll stops immediately when the index-middle gap exceeds its release limit;
  its movement anchor and fractional wheel carry are cleared on exit.
- The cursor stays frozen in all postures: scrolling and zooming act on the
  window under it.

**Tolerance for sloppy air movements** (nobody moves a hand in a perfect line):

- *Scroll:* a small dead zone removes tremor. An axis lock watches the first
  0.15 palm of travel and picks vertical or horizontal (one direction must win by
  1.6x, or travel twice as far), pays out what was held back, then ignores the
  other direction. A pause of 0.4 s lets you choose again.
- *Swipe:* needs 1.3 palms of travel within 0.6 s, mostly along one axis (1.6x
  dominance). Diagonals do nothing. After a swipe, the opposite direction (the hand
  coming back) is ignored until the hand pauses for 0.35 s; the same direction
  can be repeated after the cooldown.
- *Zoom:* the finger gap when the zoom starts is the neutral point; each 0.12 palm
  of change is one Ctrl+wheel step.
- All distances are in palm sizes, so they do not depend on how far you stand.

Swipes are keyboard shortcuts: Alt+Tab / Alt+Shift+Tab (sideways), Win+D (down:
minimise everything; swiping up afterwards presses it again to restore),
Win+Tab (up, when nothing was minimised by us). macOS and Linux use their
closest equivalents; Windows is the main target.

## 8. Hand lock ("matching" a hand)

Nothing controls the mouse until an **open palm** (all fingers extended, thumb
out) is held roughly still for 1.2 s. The hold is forgiving: the hand may wander
about half a palm, slow drift never restarts it (the "still" reference follows
slow drift), and a palm recognition dropout shorter than 0.35 s is ignored.
Only a clear quick move or a real posture change restarts the timer. A progress ring shows the timer, then a green frame
confirms and disappears. After that only that hand controls the mouse:
other hands are ignored, judged purely by position and size continuity of the
wrist and palm. If the hand is gone for 1 s, control is released and anyone can
match a hand. Pausing also releases the lock. No identity is stored.

## 9. Hands only

Only the MediaPipe *Hands* model is loaded. No face, pose or body model exists
in the program, and `domain.py` has no type that could represent anything but a
hand. The preview shows a drawing of the hand on a dark background and never the
camera picture.

## 10. Smooth and responsive: a camera thread and a lean loop

- A background thread always keeps the **newest** frame and drops older ones, so a
  slow moment cannot create a queue of stale frames (lag).
- The main loop waits at most 50 ms for a frame, so the window and the on-screen
  graphics stay responsive even if the camera stalls; a stall longer than
  `camera_stall_s` ends the app with a clear error instead of freezing.
- Only one hand is tracked by default. With two or more, MediaPipe runs its
  palm detector on every frame to look for the missing hand, which costs a lot.
- The preview is small and cheap to draw. High capture resolution (720p, MJPG)
  gives steadier fingertips for far hands.
- Unexpected errors are logged with a traceback and cleanup always runs.

## 11. The ring is drawn at the real cursor

The overlay reads the operating system's real cursor position every frame, so
the ring and the cursor can never drift apart. If the OS stops following our
moves (for example because an administrator window is in front), the
`CursorWatchdog` notices and the app says so, instead of silently looking broken.

## 12. Pointer size and colour from hand distance

The palm size is mapped linearly between `near_palm_size` (0.22) and
`far_palm_size` (0.05) to a distance value from 0 to 1. That value sets the ring
diameter and its colour (a gradient through `pointer_colors`), smoothed so the
ring does not pulse with landmark noise. The same value drives the distance-aware
steadiness and pinch thresholds.

## 13. An overlay window instead of changing the system cursor

The ring is a **separate transparent, click-through window**. Replacing the
operating system's cursor was rejected: it changes global state (a crash could
leave the cursor changed), needs fragile per-OS code, and may need administrator
rights. With an overlay **nothing is changed**, so there is nothing to restore:
closing or even killing the app removes the ring. The window cannot take focus or
intercept clicks, and it is hidden when no hand controls the mouse.

## 14. Display scaling

PyAutoGUI reports physical pixels, while Qt positions windows in scaled units.
`to_logical_coords` divides by the screen's pixel ratio (except on macOS, where
both already use points), so the ring stays centred on scaled displays.

## 15. Camera lifecycle (1.2)

A device must never be released while another thread is reading it, and the window must never wait on
a driver. So one thread owns the device: it opens it (STARTING), reads (RUNNING) and releases it itself
when asked to stop or when anything fails. `stop()` sets a flag and waits a bounded time; if a driver
call is stuck, the state stays STOPPING and `released` stays False, which is reported to the user and
in the exit code. When the call finally returns, the thread releases the device. Only one capture can
exist in this process. A separate worker process was evaluated and not built (see SECURITY_AUDIT.md).

## 16. Input ownership and emergency stop (1.2)

Every press goes through a ledger that knows what the application holds. Releasing is forced, so the
PyAutoGUI fail-safe cannot block it. The emergency state disables gestures, releases everything, and
needs a separate re-arm. Closing runs a fixed sequence and reports every step.

## Known limitations

- One controlling hand, one primary screen.
- Windows ignores simulated input for administrator windows unless HandMouse runs
  as administrator too. This is an operating-system rule.
- The real cursor is still drawn underneath the ring.
- Distance is estimated from palm size, so tilting the hand changes the estimate
  slightly.
- Very far hands (several metres) cannot be detected reliably by the model, and
  tracking quality depends on lighting and background.
- The overlay needs a desktop compositor (normal on Windows, macOS and most X11
  desktops); Wayland is not supported.
- Thresholds may need tuning for your hand and camera (see CONFIGURATION.md).
