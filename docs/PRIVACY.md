# Privacy Policy

HandMouse is a program that runs only on your computer.

**What it uses.** It uses your webcam to see your hand and nothing else: the hand, wrist and
fingers. It runs the MediaPipe *Hands* model; no face, body or identity model exists in the
program, and it does not compute or store anything that identifies a person.

**What it does with the camera.** Each picture is processed in memory for a moment and thrown away.
Pictures are never saved, recorded, uploaded or shown. The preview window draws only a skeleton
of the hand on a dark background.

**What it never does.** It never sends anything over the internet or any network. It has no
telemetry, analytics, update check, crash reporting, remote logging, license check or online model
download. It never starts at Windows start-up, never installs a service or scheduled task, and does
not change Windows security or firewall settings.

**Camera control.** The camera is off when the program starts. It is on only after you start it,
the panel shows "Camera: ON", and you can stop it at any moment. After stopping, the panel shows
whether the camera was released.

**Files.** The program creates no files (no logs, no settings, no history). A one-file .exe unpacks
itself into a temporary folder while it runs and removes it when it ends.

**Your responsibility.** Programs outside HandMouse (screen recorders, the operating system, other
apps) can still record your screen or camera. Check that nothing else is using the camera.

**Honest limit.** "Never sends anything" is guaranteed by the source code and an in-program guard
for Python code. It has not yet been confirmed for the packaged .exe by network monitoring
(see `SECURITY_AUDIT.md`).
