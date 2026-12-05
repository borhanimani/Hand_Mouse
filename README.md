<p align="center"><img src="assets/icon.png" alt="HandMouse icon" width="128"></p>

# HandMouse

Control your computer's mouse with your hand, using only a webcam. Built with
Python, fully offline, and it only ever looks at your **hand**.

> **License notice:** this software is proprietary. **You may not use it unless
> the Owner has given you permission**, and even then only after reading the
> [LICENSE](LICENSE). No commercial use. No editing or redistribution.

## What it does

| Gesture | Action |
|---|---|
| **Open palm**, held roughly still for about 1.2 s | "Match" your hand: it takes control (a timer shows the progress). Small movements are fine |
| Move your **index finger** | The cursor follows the fingertip |
| **Index finger + thumb** touch, then release | Left click |
| Pinch **twice** at the same spot, up to about a second apart | Double click (for example to open "This PC"). The pinches may be small and quick: the fingers only need to open a little in between |
| Pinch, **keep pinching and move**, then release | Drag (move windows, select, drag files) |
| **Thumb + pinky** touch | Right click |
| **Index + middle finger together** (ring and pinky curled), move up / down | Scroll up / down |
| ... move left / right | Scroll left / right |
| Pinch **thumb + index on both hands**; spread the hands / bring them together | Zoom in / zoom out (Ctrl + mouse wheel). Keep both pinches 0.8-4.5 palm widths apart |
| **Index + middle + ring finger side by side** (pinky curled), swipe left / right | Switch windows (Alt+Tab / Alt+Shift+Tab) |
| ... swipe down | Show the desktop (minimise everything) |
| ... swipe up | Bring the windows back, or show all windows (Task View) |
| Take your hand out of view for about 1 second | Control is released. Anyone can match their own hand and take over |

### Scroll, zoom and swipes: made for sloppy air movements

Nobody can move a hand through the air in a perfectly straight line, so these
gestures forgive that:

- **Scrolling** looks at the first part of your movement and picks one direction
  (vertical or horizontal), then ignores the other direction until you pause for a
  moment. A slightly crooked "down" scrolls only down. Small tremor is ignored;
  separating the two fingers stops scrolling immediately.
- **Swipes** must be clearly mostly sideways or mostly up/down; diagonals do
  nothing. After a swipe, the hand coming back is ignored until you pause, so
  swiping right does not also swipe left on the way back (to repeat, swipe again
  in the same direction).
- Scroll and swipe use held finger postures; zoom requires both hands to pinch
  and remain within a bounded distance for a short moment. An out-of-range or
  one-hand pinch is not a zoom. The cursor stays still during these gestures,
  so scrolling affects the window under it.
- Scroll direction: hand down = scroll down (like a Windows touchpad). Set
  `natural_scrolling = True` for the opposite. Turn all of these off with
  `--no-postures`.

It was made for controlling a computer from a greater distance
(see [docs/PURPOSE.md](docs/PURPOSE.md)).

### Works from where you stand

The farther you are, the smaller your hand looks and the less it moves in the
camera image. HandMouse scales the control area with the size of your hand, so
from near or far **the whole screen is reachable without walking**: hand
movements are measured in "palm widths". The area is centred on where your hand
was when you matched it, so match your hand at a comfortable spot (that spot
becomes the screen centre). To re-centre, lower your hand for a second and
match it again.

### Messages and pointer

- While you hold your palm, a **progress ring** appears at the top of the screen.
  When it completes, a **green frame with a check mark** shows for about a second
  and disappears. A short amber message appears when control is released. Nothing
  stays on screen otherwise.
- While your hand controls the mouse, a **glowing ring** surrounds the cursor.
  The farther your hand, the ring grows (up to 50 px) and its **colour**
  shifts (cyan, violet, rose). A pulse flashes on every click (blue = left, amber
  = right), and the ring thickens while you pinch. The ring is a separate
  transparent window: your real cursor and system settings are never changed, so
  there is nothing to restore when you close the app.

## Privacy: hands only

- Only the **wrist, hand and fingers** are analysed. No face, body or pose model
  is used, and no identity is stored: "the same hand" only means "a hand in
  nearly the same place and size as a moment ago".
- The preview in the control panel shows only a **drawing of your hands** on a
  dark background. The camera picture itself is never displayed, saved or sent.
- The running app makes no network connections and records nothing. See [docs/SECURITY.md](docs/SECURITY.md).

## How it works

1. A background thread reads the newest camera frame (no queue of old frames).
2. MediaPipe Hands (running locally, model bundled) finds 21 landmarks on your hand.
3. The **hand lock** waits for an open palm held still, then follows that hand
   and ignores others.
4. The **gesture recognizer** measures fingertip distances relative to your palm
   size, so it works at any distance. A pinch closing presses the left button,
   opening releases it. Moving while pinched drags.
5. The **cursor mapper** converts the index fingertip into a screen position
   using the size-scaled control area, and a One Euro filter removes tremor
   without adding lag.
6. The mouse is moved through PyAutoGUI. The ring is drawn at the real cursor.

Details: [Architecture](docs/ARCHITECTURE.md), [Modules](docs/MODULES.md),
[Design decisions](docs/DESIGN.md).

## Requirements

- Python 3.12 recommended. (Tested here on 3.12 only. 3.13 is **not verified**. An existing environment with the old `mediapipe==0.10.14` needs 3.9 to 3.12 and still works, see `requirements-legacy.txt`.)
- A webcam (720p works best; good, even lighting helps a lot)
- Windows, macOS, or Linux with an X11 session (Wayland is not supported by
  PyAutoGUI)
- macOS: grant **Camera** and **Accessibility** (and Screen Recording if asked)
  permission to your terminal app
- Internet **only once**, to install the dependencies (about 150 MB with PySide6, used for the on-screen graphics)

## Install

```bash
cd handmouse-project

# 1. create an isolated environment
python -m venv .venv

# 2. activate it
#    Windows (PowerShell):  .venv\Scripts\Activate.ps1
#    macOS / Linux:         source .venv/bin/activate

# 3. install the dependencies
pip install -r requirements.txt
```

After installation the app needs no internet connection.

4. **Install the hand model once** (it is not downloaded automatically, on purpose): see
   [docs/MODEL_INSTALL.md](docs/MODEL_INSTALL.md). An old environment using `requirements-legacy.txt`
   does not need this step yet.

## Use

```bash
python -m handmouse
```

A small **control panel** opens. The **camera is off** until you press *Start camera* (or key `C`, or
start with `--autostart-camera`). The panel always shows whether the camera is on, whether a hand is
detected, whether the mouse is controlled, and whether the camera was released.

1. Stand where you like, hold your **open palm** up, roughly still, until the
   ring completes and the green frame appears.
2. Point with your index finger. Pinch to click, double-pinch to double click,
   pinch and move to drag.
3. Lower your hand when you are done.

The control panel includes a hand-drawing preview and a white rectangle:
the part of the camera image that currently covers the whole screen. It shrinks
as you move away.

| Key (application window focused) | Action |
|---|---|
| `Q` or `Esc` | Quit |
| `P` or `Space` | Pause / resume (after a pause, match your hand again) |
| `C` | Start / stop the camera |
| `E` | **Emergency stop**: releases every button and key, disables gestures |
| `R` | Re-arm after an emergency stop (then show your open palm again) |

Other ways to stop: `Ctrl+C` in the terminal, or move the real mouse into the
**top-left screen corner** (fail-safe). Mouse buttons are always released when
the app stops.

Options: `--camera N`, `--reach 5`, `--margin 0.08`, `--no-preview`,
`--no-overlay`, `--no-lock`, `--no-postures`, `--autostart-camera`, `--no-panel`, `--model PATH`,
`--no-log`, `--start-paused`, `-v`. See
[docs/CONFIGURATION.md](docs/CONFIGURATION.md) for tuning.

Tip: rest your finger on the item you want, then pinch. The cursor stays still while your hand rests and while you pinch.

Tips: touch the fingertips together firmly and release before the next click;
keep your palm facing the camera; face a light source, not a window behind you.

### Windows: administrator windows (Task Manager, installers)

Windows deliberately ignores simulated mouse input sent to programs that run
**as administrator**, such as Task Manager. This is a Windows security feature,
not a bug. To control those windows, open your terminal with **Run as
administrator** and start HandMouse from there. The app tells you at start-up
when it is not elevated, and warns if Windows stops following the cursor.

## Documents

[User guide](docs/USER_GUIDE.md), [Privacy policy](docs/PRIVACY.md), [Security audit and what is verified](docs/SECURITY_AUDIT.md),
[Known limitations](docs/KNOWN_LIMITATIONS.md), [Dependencies](docs/DEPENDENCIES.md), [Model install](docs/MODEL_INSTALL.md),
[Build the .exe](docs/BUILD_WINDOWS.md), [Signing](docs/SIGNING.md).

## Safety

Instant stop and pause, fail-safe always on, deliberate activation (open palm),
buttons always released on exit. See [docs/SECURITY.md](docs/SECURITY.md).

## Tests

```bash
python -m unittest discover -s tests -t .
```

## Project layout

```
handmouse-project/
├── handmouse/          application package (see docs/MODULES.md)
├── assets/             app icon (HandMouse.ico for the Windows exe, icon.png)
├── tests/              unit tests (standard library only)
├── docs/               PURPOSE, ARCHITECTURE, MODULES, DESIGN, SECURITY, CONFIGURATION
├── LICENSE             proprietary license
├── PERMISSION_GRANT_TEMPLATE.md
├── THIRD_PARTY_NOTICES.md
├── requirements.txt
└── README.md
```

## Troubleshooting

| Problem | Fix |
|---|---|
| "Cannot open camera" | Close other apps using the camera, try `--camera 1`, check permissions |
| The app says the camera stopped | Another program took the camera, or the USB cable/port is unreliable. Restart the app |
| Cursor does not move (Linux) | Use an X11 session, not Wayland |
| Task Manager or an installer ignores clicks | Run HandMouse from an Administrator terminal (see above) |
| Palm is not "matched" | Spread your fingers, face the camera, keep the hand roughly still, and keep it fully in view. Small movements and short dropouts are tolerated; if it still restarts, raise `lock_still_tolerance_palms` or `lock_grace_s` |
| Scroll / swipe does not start | Hold the posture for a moment: index + middle stretched, ring and pinky clearly curled (swipe: ring stretched too, pinky curled). Fingers touching = scroll |
| Two-hand zoom does not start | Pinch thumb and index on both hands, keep both hands in view and about 0.8-4.5 palm widths apart, then move them apart / together |
| Scrolling goes the wrong way | Set `natural_scrolling = True` (see [docs/CONFIGURATION.md](docs/CONFIGURATION.md)) |
| Scrolls sideways when you wanted up/down (or the reverse) | Pause briefly to choose again; raise `axis_dominance` for stricter direction locking |
| Swipe triggers too easily or not at all | Raise or lower `swipe_distance_palms` |
| A click lands slightly lower than where you pointed | The app already aims the click at where the finger pointed *before* the pinch and freezes the cursor as the fingers close. If it still happens, raise `aim_ratio` (for example 1.1) or `closing_freeze_s` (for example 0.35) |
| Double click is not recognised | Raise `double_click_window_s` (for example 1.3) or lower `pinch_open_ratio` slightly (for example 0.30); keep the finger still between the two pinches |
| Clicks do not register when far away | Improve the lighting; raise `pinch_close_ratio` slightly; keep the thumb and index clearly visible |
| Pointer feels too slow or too fast | Use `--reach` (smaller = faster, for example 4; larger = slower) |
| Cursor shakes or drifts when your hand rests, hard to click small items | Raise `steady_radius` (for example 0.008): the cursor then stays perfectly still until your finger moves farther. For a far hand also lower `cursor_min_cutoff_far`. See [docs/CONFIGURATION.md](docs/CONFIGURATION.md) |
| Cannot reach screen edges | Lower `--margin`, or raise `edge_gain` |
| Everything lags | Use `model_complexity = 0`, keep `max_hands = 2` for two-hand zoom, and close other heavy programs |
| No big coloured pointer | Check the log for "On-screen graphics unavailable". Install PySide6 (`pip install -r requirements.txt`); on Linux it needs a compositing desktop (X11). Use `--no-overlay` to turn the graphics off on purpose |
| Linux: Qt "xcb" plugin error at start | Run with `--no-overlay`, or install `opencv-contrib-python-headless` instead of the normal OpenCV package and use `--no-preview` |

## License and permission

Copyright (c) 2026 <Borhan>. All rights reserved.

If the Owner has granted you permission, you **must first read the
[LICENSE](LICENSE)** and the permission you received
([template](PERMISSION_GRANT_TEMPLATE.md)). Third-party libraries keep their
own licenses: see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
