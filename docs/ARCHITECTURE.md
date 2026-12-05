# Architecture

HandMouse uses a **ports-and-adapters (hexagonal)** style in a small codebase.
The logic that decides *what the hand means* is pure Python with no hardware
and no third-party libraries. Everything that touches the camera, the AI model,
the screen or the mouse sits behind a small interface (a `Protocol`).

## Layers

```
┌───────────────────────────── Entry layer ───────────────────────────────┐
│  __main__.py (CLI, logging, crash report)  ──►  factory.py (wiring)     │
└───────────────────────────────────┬─────────────────────────────────────┘
                                    │ builds and injects
┌───────────────────────────────────▼─────────────────────────────────────┐
│ Application layer              app.py  (HandMouseApp loop)              │
│ Depends only on interfaces: FrameSource, HandTracker, MouseController,  │
│                             PointerOverlay, LockFeedback, Preview       │
└──────┬─────────────────────────────┬────────────────────────┬───────────┘
       │ uses                        │ uses                   │ talks to
┌──────▼───────────────────┐ ┌───────▼────────────────┐ ┌─────▼───────────────────┐
│ Core: hand meaning       │ │ Core: pointer maths    │ │ Adapters (I/O)          │
│ hand_lock.py             │ │ cursor_mapper.py       │ │ camera.py (thread)      │
│ gesture.py               │ │ cursor_controller.py   │ │ hand_tracker.py         │
│ distance.py              │ │ cursor_watchdog.py     │ │ mouse.py                │
│ pointer_style.py         │ │ filters.py             │ │ preview.py              │
│ domain.py config.py      │ │                        │ │ pointer_overlay.py      │
│ errors.py                │ │                        │ │ lock_feedback.py        │
└──────────────────────────┘ └────────────────────────┘ │ qt_*.py (screen graphics)│
                                                        │ elevation.py            │
                                                        └─────────────────────────┘
```

## The dependency rule

Dependencies point **inwards**:

- `domain`, `config`, `errors`, `distance`, `filters`, `hand_lock`, `gesture`,
  `cursor_mapper`, `cursor_controller`, `cursor_watchdog` and `pointer_style`
  import nothing outside the Python standard library.
- `app.py` imports only core modules and the *interfaces* of the adapters, never
  OpenCV, MediaPipe, PyAutoGUI or Qt.
- Third-party libraries are imported **only inside adapter classes**, and only
  when an adapter is created. The Qt modules (`qt_support`, `qt_pointer_overlay`,
  `qt_lock_feedback`) are imported only by `factory.py`, and only when the
  on-screen graphics are enabled. If PySide6 is missing, the factory falls back
  to do-nothing versions and the app still works.
- Only `factory.py` knows which concrete classes exist.

## Data flow (one frame)

```
Camera thread ──► newest frame (older frames are dropped)
   │
   ▼
HandTracker.detect(frame) ─► hands: HandPose (21 landmarks each), possibly none
   │
   ▼
HandLock.update(hands) ─► LockUpdate: the one hand allowed to control, state, progress
   │                         └─► LockFeedback.update(): progress / green frame / released
   ▼ (controlled hand)
PostureEngine.update(pose) ─► POINTING | SCROLL | SWIPE
TwoHandZoomTracker(primary, other hands) ─► ZOOM (both thumb-index pinches)
   │   POINTING: GestureRecognizer.update(pose) ─► GestureResult(actions, cursor_mode, pressed)
   │   other:    MotionGestures.update(pose, posture) ─► MotionResult(scroll, zoom, swipe)
CursorMapper.update(pose)      ─► target position on the screen (size-scaled region, filtered)
   │                         │
   ▼                         ▼
CursorController.update(target, cursor_mode) ─► cursor position (no jumps, relative drag)
   │
   ▼
MouseController.move_to(...), then press / release / click / double_click / scroll / zoom
SystemShortcuts (Alt+Tab, Win+D, Win+Tab) for swipes
   │
   ▼
CursorWatchdog (is the OS following?)      PointerOverlay.update(real cursor position, style)
                                            Preview.show(hand drawings, region, status)
```

## Safety layers (added in 1.2)

- `camera.py`: a state machine (STOPPED, STARTING, RUNNING, STOPPING, ERROR). One thread owns the
  device: it opens, reads and releases it. `stop()` only asks and waits a bounded time.
- `input_backend.py`: `InputLedger` tracks every button and key the application holds; `PyAutoGuiBackend`
  forces releases even when the fail-safe corner is active. `mouse.py` and `shortcuts.py` use only the ledger.
- `shutdown.py`: `ShutdownCoordinator` runs the closing steps in a fixed order and reports each one.
- `commands.py`, `control_panel.py`, `qt_control_panel.py`: user commands and the control panel.
- `offline_guard.py`: refuses network use from Python code (installed first thing in `__main__`).
- `model_locator.py`: finds and checksum-verifies the local hand model; nothing is downloaded.

## Why this structure

| Need | How the structure meets it |
|---|---|
| Readability | One small module per responsibility; short functions; docstrings |
| Reusability | The recognizer, lock and mapper work with any landmark source and any mouse backend |
| Testability | The whole loop runs in tests with fakes (`tests/test_app.py`), with no camera or screen |
| Safety | OS-touching code is isolated in `mouse.py`; buttons are released on every exit path |
| Privacy | The only person-related type is `HandPose`; there is no face or body type anywhere |
| Replaceability | Swap MediaPipe or PyAutoGUI by writing one adapter class and changing one line in `factory.py` |

See [MODULES.md](MODULES.md) for each module and [DESIGN.md](DESIGN.md) for the
algorithms and decisions.
