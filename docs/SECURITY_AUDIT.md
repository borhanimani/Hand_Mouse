# Security and Privacy Audit (version 1.2.0)

**Read this first.** This file lists what was found, what was changed, and, just as important,
what was actually *verified* and what was **NOT VERIFIED**. Nothing here is a claim that the
application is "production ready": several required checks can only be done on a real Windows
computer with a real webcam, and they have not been done yet. They are listed in section 5 as a
checklist you can follow.

## 1. How the audit was done

- Every source file in `handmouse/` was read, and the code was searched for network use, file
  writes, process creation, dynamic code and logging of sensitive data.
- Changes were tested with automated tests (202 tests, all passing at the time of writing) that
  use **fake** cameras, mice and keyboards. These prove logic, not real hardware or drivers.
- The real MediaPipe package (version 0.10.33, Python 3.12) was imported and exercised where
  possible. No hand model file was available offline, so real hand *detection* with the new API
  was not run.
- Not available in the audit environment, so **NOT RUN**: Ruff, Bandit, mypy, pip-audit,
  PySide6, Windows, a webcam, PyInstaller, a network monitor.

## 2. Findings and what was done

| # | Severity | Finding | Status |
|---|---|---|---|
| 1 | High | Camera release could be skipped: the old code gave up waiting for the capture thread and then did not release the device | **Changed.** One thread owns the device (opens, reads and releases it), so release can never overlap a read. Verified with fake devices only |
| 2 | High | The hand-tracking code used `mediapipe.solutions`, which was **removed in MediaPipe 0.10.31**; the old pinned version (0.10.14) is also old | **Changed.** New adapter for the maintained Tasks API with a local model file; the old API stays as a fallback only if the installed MediaPipe still has it. Real detection with the new adapter: **NOT VERIFIED** (no model file offline) |
| 3 | High | Buttons and keys were pressed through PyAutoGUI calls that were not tracked: an exception could leave Ctrl or a button held, and the PyAutoGUI fail-safe could even block the release itself | **Changed.** All input goes through a ledger of what the app holds; releases are forced (not blocked by the fail-safe). Verified with a fake backend; real Windows input **NOT VERIFIED** |
| 4 | High | The camera started automatically when the program started | **Changed.** The camera is off until the user starts it (button, key C, or `--autostart-camera`) |
| 5 | Medium | No emergency stop; the fail-safe corner simply ended the program | **Changed.** Emergency stop (button, key E, fail-safe corner) releases everything and disables gestures until a separate re-arm. A global keyboard shortcut is **NOT implemented** |
| 6 | Medium | Shutdown was not ordered and gave no report | **Changed.** A fixed order with a report, in which every step runs even if another fails |
| 7 | Medium | Nothing enforced "never use the network" | **Added** an in-process guard that refuses socket use from Python code, plus a static test of the source. It cannot see native code (see 3.1) |
| 8 | Medium | The screen size was read once | **Changed.** Re-read every second; multi-monitor is still primary-screen only |
| 9 | Medium | Input could be generated in the first frames after the camera started | **Changed.** A 0.6 s start-up grace period |
| 10 | Medium | Dependencies were version-pinned but not hash-locked; no CVE assessment | **Partly done.** Version ranges updated. A hash lock and `pip-audit` are **NOT DONE** (need internet) |
| 11 | Medium | Frame processing and the on-screen windows share the main thread | **NOT changed.** The camera is read on its own thread and old frames are dropped, but hand detection still runs on the main thread. See `KNOWN_LIMITATIONS.md` |
| 12 | Medium | The camera driver could block forever in a native call | **Evaluated, not changed** (decision in 3.2) |
| 13 | Low | Logging | **Checked.** Logs never contain images, landmarks or coordinates (a static test enforces it); no log file is ever written; `--no-log` reduces output |
| 14 | Low | A one-file .exe unpacks itself into a temporary folder at every start | **Documented** (section 4). A one-folder build avoids it |
| 15 | Low | Administrator mode was suggested for Task Manager | **Kept optional and discouraged.** Nothing in the program needs it; the default build does not ask for it |

## 3. Decisions

### 3.1 Offline guarantee

The program has no networking code, and the static test fails if any is added. The in-process guard
refuses connects, binds, listens and name lookups made through Python's `socket` module and records
the calling module. **It cannot stop native code** inside OpenCV, MediaPipe or Qt from opening a
connection on its own. Only the operating system can prove that nothing goes out. Therefore: the
claim "completely offline" is **NOT VERIFIED** for the packaged .exe until the monitoring steps in
section 5 are done. The application never changes the Windows Firewall; an optional rule you add
yourself is described in `DEPENDENCIES.md`.

### 3.2 Camera worker process: not implemented

A separate process is the only way to kill a camera driver call that never returns. It was not added
because it could not be tested without a real camera, and an untested process boundary (frame
transfer, shutdown protocol, orphan processes) would add risk. What exists instead: a state machine,
bounded waits, no forced release while a read is running, honest reporting (`Camera released: NO`
and exit code 3 if the device could not be released), and a daemon thread so the operating system
frees the device when the program exits. If real-hardware testing shows drivers that hang, a worker
process is the next step.

## 4. Files and temporary data

The application never creates files of its own: no logs, no configuration, no images, no history.
A one-file PyInstaller .exe unpacks itself into `%TEMP%\_MEI...` for the run and removes it on exit;
that is PyInstaller's behaviour, not the application's. The hand model is read from inside the .exe
or from a `models` folder, read-only.

## 5. Verification matrix

Legend: **VERIFIED** = executed in the audit environment. **NOT VERIFIED** = must still be done.

| Requirement | Status | Evidence / what to do |
|---|---|---|
| Camera state machine, single thread, repeated start/stop, shutdown during start-up, blocked read, failing release, invalid frames, disconnect | **VERIFIED (fake devices)** | `tests/test_camera_lifecycle.py` |
| Release never overlaps a read | **VERIFIED (fake device)** | same file |
| Real camera released; another app can open it after exit | **NOT VERIFIED** | Close HandMouse, then open the Windows Camera app: it must open at once and the camera light must be off |
| No orphaned camera thread/process after exit | **VERIFIED (threads, fakes)** / **NOT VERIFIED (real)** | After exit, Task Manager must show no `HandMouse.exe` |
| Button/key release on failure, duplicate and unmatched presses, fail-safe cannot block a release | **VERIFIED (fake backend)** | `tests/test_input_safety.py` |
| Emergency stop, camera failure during a click, stop/shutdown during a click, ordered shutdown | **VERIFIED (fake components)** | `tests/test_app.py` |
| Real Windows mouse/keyboard behaviour | **NOT VERIFIED** | Manual: hold a pinch, press E, confirm the button is released; run Alt+Tab swipes and confirm no key stays down |
| No network, saving, subprocess, pickle or dynamic code in the source | **VERIFIED (static)** | `tests/test_static_security.py` |
| Python-level network use is refused | **VERIFIED** | `tests/test_offline_guard.py` |
| Native code makes no connection; DNS/TCP/UDP/HTTP(S) monitoring of the .exe | **NOT VERIFIED** | Run the .exe with Wireshark or TCPView/Resource Monitor for a full session including start, stop and quit; also run it with the network disabled |
| Hand model loads and detects (Tasks API) | **NOT VERIFIED** | Needs the model file and a camera; a corrupt model and a missing model are rejected (VERIFIED) |
| Python 3.13 | **NOT VERIFIED** | Only Python 3.12 was available. MediaPipe 0.10.31 and newer is reported to install on 3.13, but nothing was run there |
| PySide6 windows (control panel, ring, messages) | **NOT VERIFIED** | Code was written but could not be run (PySide6 missing). Test on Windows |
| Dependency CVEs (pip-audit), Bandit, Ruff, mypy | **NOT RUN** | `pip install -r requirements-dev.txt`, then the commands in `DEPENDENCIES.md` |
| Hash-locked dependencies | **NOT DONE** | `DEPENDENCIES.md` shows how |
| PyInstaller build, antivirus behaviour, clean Windows machine, signature | **NOT VERIFIED** | `BUILD_WINDOWS.md`, `SIGNING.md` |
| Memory / CPU / GUI responsiveness | **NOT MEASURED** | Watch Task Manager during a 30-minute session |

**Release rule:** do not distribute the .exe as "verified" until every NOT VERIFIED / NOT DONE line
above that matters to you has been checked and its result written down.
