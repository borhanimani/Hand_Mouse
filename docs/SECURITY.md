# Safety, Privacy and Security

## Privacy: offline by design

- The app contains **no networking code** and never opens a connection.
- The hand-tracking model is bundled inside the MediaPipe package, so nothing
  is downloaded at run time.
- Video frames exist only in memory for the moment they are processed. They are
  never written to disk, logged or transmitted.
- To verify it yourself, run the app with your firewall blocking Python, or
  with the network disabled; it behaves identically.
- Installing dependencies with `pip` needs internet once. After that, the app
  is fully offline.

> **What is verified and what is not** is in [SECURITY_AUDIT.md](SECURITY_AUDIT.md). Statements below
> describe the design; items marked there as NOT VERIFIED still need testing on real hardware.

## Privacy: hands only

- Only the **wrist, hand and fingers** are analysed, using the MediaPipe Hands
  model. No face, pose or body model is loaded, no identity or biometric is
  computed, and no type in the code could represent anything but a hand.
- The preview window draws only the hand (a skeleton) on a dark background. The
  camera image is never displayed, so a face or body cannot appear in a
  screenshot or screen recording of it.
- The camera physically sees whatever is in front of it, and the hand model
  inspects the image to find hands, but nothing else is extracted or kept.

## Safety controls (protecting your computer)

| Control | How |
|---|---|
| Camera off by default | The camera starts only on request; the panel shows its state and whether it was released |
| Emergency stop | Button, key E or the fail-safe corner: releases every held input, disables gestures until a separate re-arm |
| Input ledger | Every button and key the app holds is tracked; no duplicate presses, no unmatched releases, forced release that the fail-safe cannot block |
| Ordered shutdown | Disable input, release inputs, stop and release the camera (bounded), close windows, with a report; exit code 3 if something was not released |
| Network guard | Python-level network calls are refused and recorded; native code is not covered (see SECURITY_AUDIT.md) |
| Deliberate activation | Nothing controls the mouse until an open palm is held still for 1.5 s ("hand lock"), so waving or talking cannot click anything |
| One controlling hand | Other hands are ignored while a hand is locked; if it leaves for 1 s, control is released |
| Quit instantly | `Q` or `Esc` in the preview window, close the window, or `Ctrl+C` in the terminal |
| Pause/resume | `P` or `Space` in the preview window, or `--start-paused`; pausing also drops the lock, and camera frames are not analysed |
| OS fail-safe | PyAutoGUI's fail-safe is on: pushing the real mouse into the top-left screen corner stops the app |
| Hand cannot trigger the fail-safe | Hand-driven movement is kept one pixel away from that corner |
| Buttons never stay down | The left button is released when the pinch opens, when the hand is lost, when the app pauses, on every exit path, and after 30 s at most |
| Click protection | Hysteresis, smoothing, a short cooldown and cursor freeze during a pinch prevent accidental or repeated clicks |
| Responsive even when stuck | The camera runs on its own thread; a stalled camera ends the app with a clear error instead of freezing it |
| Visible problems | If Windows stops following the cursor (for example an administrator window in front), the status says so |
| Gestures cannot clash with clicks | Scroll, zoom and swipes need a deliberate finger posture held for a moment; the posture cannot change during a pinch; the cursor stays still in them; `--no-postures` turns them off |
| Keys never stay pressed | The Ctrl key for zoom is pressed and released within one call (released even on errors). Swipes send only complete shortcuts (Alt+Tab, Win+D, Win+Tab) |
| Validated configuration | Invalid settings are rejected at start-up |

Tip: if you use the app without the preview window (`--no-preview`), you can
stop it only with `Ctrl+C` or the fail-safe corner, so start with the preview
until you are comfortable.

### Administrator windows

Windows blocks simulated input to programs running as administrator (Task
Manager, installers). Running HandMouse as administrator lifts that limit but
also gives the app more power: only do it for yourself, from a terminal you
opened on purpose, and only with a copy of the software you trust.

## Pointer overlay

- The overlay never touches the real cursor, cursor themes, accessibility
  settings, the registry or any system file. Closing or killing the app removes
  it, so the system always returns to exactly how it was.
- The overlay window is click-through and cannot take focus, so it cannot
  intercept clicks or keystrokes.
- It is purely visual and contains no networking code (Qt is used only for
  drawing). The lock messages use the same kind of transparent window.
- If the overlay cannot start, the app logs a warning and keeps working with the
  normal cursor. Use `--no-overlay` to turn it off.

## Code safety

- No `eval`, `exec`, shell commands, file writes or dynamic code loading.
- Dependencies are pinned to version ranges in `requirements.txt`.
- Install only from the official package index, and keep dependencies updated.

## Misuse

This software is licensed to specific people only, and the Owner is not
responsible for misuse or for modified copies (see [LICENSE](../LICENSE)). The
app only moves the cursor and clicks; it cannot read other programs' data.
