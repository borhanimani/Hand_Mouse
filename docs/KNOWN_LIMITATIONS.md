# Known Limitations

- **Not verified on real hardware.** See `SECURITY_AUDIT.md`: real webcam release, the packaged .exe,
  network monitoring, PySide6 windows and real Windows input have not been tested yet.
- **Hand detection and the windows share one thread.** The camera is read on its own thread and old
  frames are dropped, but a slow detection delays window updates. Moving detection to a worker is
  planned, not done.
- **A stuck camera driver cannot be forced to release** without a separate worker process (not
  implemented). The program then says "Camera released: NO", exits with code 3, and the operating
  system frees the device when the program ends.
- **Native code and the network.** The in-program guard only sees Python's `socket` module.
- **Python versions.** Tested here on 3.12 only. 3.13 is not verified. MediaPipe's old API
  disappeared in 0.10.31.
- **The model file is not included and not downloaded**; the official checksum is not recorded here.
- **No global emergency shortcut.** Emergency stop is the panel button, key E in the preview window,
  or the top-left screen corner.
- **Primary screen only.** The cursor cannot be moved onto a second monitor.
- **Administrator windows** (Task Manager, installers) ignore simulated mouse input unless HandMouse
  runs as administrator. That is a Windows rule and an optional, discouraged mode.
- **One hand controls at a time.** The "lock" is not a security feature: anyone can show an open palm.
- **Dependencies are version ranges, not a hash lock, and no CVE scan has been run.**
