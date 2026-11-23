# Module Reference

All modules live in the `handmouse/` package.

| Module | Layer | Responsibility | Depends on |
|---|---|---|---|
| `__main__.py` | Entry | Command-line options, logging, crash handling (`faulthandler`, unexpected errors logged), Windows administrator hint | `factory`, `config`, `errors`, `elevation` |
| `factory.py` | Entry | Composition root: creates the real adapters and injects them | everything |
| `app.py` | Application | `HandMouseApp`: frame loop, camera-stall detection, hand-loss grace, performing mouse actions, cleanup | core modules, adapter *interfaces* |
| `hand_lock.py` | Core | `HandLock`: open-palm activation (timer), follows one hand, ignores others, release and re-match; `is_open_palm` | `domain`, `config` |
| `posture.py` | Core | `PostureEngine`, `Posture`, `FingerStates`: which fingers are stretched decides POINTING / SCROLL / ZOOM / SWIPE, with hysteresis and hold times | `domain`, `config` |
| `motion.py` | Core | `ScrollTracker` (dead zone + `AxisLock`), `SwipeDetector`, `ZoomTracker`, `MotionGestures` | `domain`, `config`, `filters`, `posture` |
| `gesture.py` | Core | `GestureRecognizer`: press/release, double click, drag, right click, cursor mode, safety release; `PinchLatch` (hysteresis) | `domain`, `config`, `distance` |
| `aim_history.py` | Core | `AimHistory`: remembers recent cursor positions with finger openness, to aim clicks at the spot before the pinch | none |
| `distance.py` | Core | `distance_factor`: how far the hand is, from palm size | none |
| `cursor_mapper.py` | Core | `CursorMapper`: size-scaled control region, anchored at the lock position; filtered target position | `domain`, `config`, `filters`, `distance` |
| `cursor_controller.py` | Core | `CursorController`: target + offset model (freeze, relative drag, no jumps) | `domain` |
| `cursor_watchdog.py` | Core | `CursorWatchdog`: notices when the OS ignores cursor moves | none |
| `filters.py` | Core | `ScalarSmoother`, `OneEuroFilter`, `PointFilter` | none |
| `pointer_style.py` | Core | `PointerStyler`: hand distance to ring size and colour | `domain`, `config`, `distance` |
| `domain.py` | Core | `Point`, `HandPose`, `Landmark`, `MouseAction`, `CursorMode`, `ClickButton`, `GestureResult` | stdlib only |
| `config.py` | Core | Immutable, validated `Config` | `errors` |
| `errors.py` | Core | Exception hierarchy rooted at `HandMouseError` | none |
| `camera.py` | Adapter | `CameraState`, `FrameSource` interface, `Camera`: lifecycle state machine; one thread owns, reads and releases the device; newest frame only | OpenCV (lazy) |
| `hand_tracker.py` | Adapter | `HandTracker` interface; `MediaPipeTasksHandTracker` (maintained API, local model), `LegacyMediaPipeHandTracker` (old API, fallback only), `create_hand_tracker` | MediaPipe, OpenCV (lazy) |
| `mouse.py` | Adapter | `MouseController` interface and `SystemMouse` (move, press, release, click, double click, wheel, Ctrl+wheel zoom, release-all) on an input backend | `input_backend` |
| `shortcuts.py` | Adapter | `SystemShortcuts` interface and `KeyboardShortcuts`: Alt+Tab, Win+D, Win+Tab chords through the ledger | `input_backend` |
| `preview.py` | Adapter | `Preview` interface; `OpenCvPreview` (hands only, no camera image); `NullPreview` | OpenCV, NumPy (lazy) |
| `pointer_overlay.py` | Adapter interface | `PointerOverlay`, `PointerFrame`, `NullPointerOverlay`, `to_logical_coords` | `domain`, `pointer_style` |
| `lock_feedback.py` | Adapter interface | `LockFeedback`, `NullLockFeedback` | `hand_lock` |
| `qt_support.py` | Adapter | Shared Qt helpers: one `QApplication`, click-through transparent windows | PySide6 |
| `qt_pointer_overlay.py` | Adapter | `QtPointerOverlay`: glowing ring, click pulse, pressed look | PySide6 |
| `qt_lock_feedback.py` | Adapter | `QtLockFeedback`: progress ring, green "locked" frame, amber "released" message | PySide6 |
| `elevation.py` | Adapter | Detects (on Windows) that the app is not running as administrator | stdlib |
| `input_backend.py` | Adapter | `InputBackend` interface, `PyAutoGuiBackend` (fail-safe on, forced releases), `InputLedger` | PyAutoGUI (lazy) |
| `shutdown.py` | Core | `ShutdownCoordinator`, `ShutdownReport`: ordered, reported shutdown | none |
| `commands.py` | Core | `UserCommand` (quit, pause, camera, emergency stop, re-arm) | none |
| `control_panel.py` | Adapter interface | `ControlPanel`, `StatusSnapshot`, `ControlState`, `NullControlPanel` | `camera`, `commands` |
| `qt_control_panel.py` | Adapter | Qt panel: status lights, camera / pause / emergency stop / re-arm buttons | PySide6 |
| `offline_guard.py` | Core | Refuses network use from Python code and records attempts | stdlib `socket` |
| `model_locator.py` | Adapter | Finds the local `hand_landmarker.task`, verifies its SHA-256 | stdlib |

## How the modules are connected

1. `__main__.main()` builds a `Config` from the command line.
2. `factory.create_app(config)` creates the mouse, tracker, camera, on-screen
   graphics, preview, hand lock, recognizer, mapper, cursor controller and
   styler, and passes them to `HandMouseApp`.
3. `HandMouseApp.run()` loops. Per frame: newest camera frame, hands, lock,
   gesture and mapped target, cursor controller, mouse actions, ring, messages,
   preview. It uses only interfaces.
4. When the loop ends (quit key, Ctrl+C, error, fail-safe), `_close_all()` first
   releases any held mouse button, then closes the messages, ring, preview,
   tracker and camera.

## Extending the app

- **New gesture:** add logic in `gesture.py` (a new `MouseAction`), handle it in
  `HandMouseApp._perform`, add a method to `MouseController` if needed, and add tests.
- **Different tracking library:** write a class with `detect()` and `close()`
  that returns hand poses, then use it in `factory.py`.
- **Different mouse backend:** write a class implementing `MouseController`.
- **Different pointer look:** edit the paint helpers in `qt_pointer_overlay.py`,
  or change colours and sizes in `Config`. For another toolkit, implement `PointerOverlay`.
- **Headless or custom UI:** implement `Preview`.

## Tests

`python -m unittest discover -s tests -t .` runs the tests (resting dead zone included) using only the
standard library. They cover the lock, gestures (click, double click, drag,
safety), the size-scaled mapping, the cursor controller, filters, the
watchdog, pointer style, configuration validation, and the full loop with fake
camera, tracker, mouse, overlay and preview.
