# Third-Party Notices

HandMouse's own code is under the proprietary [LICENSE](LICENSE). It **does not
include or redistribute** any third-party code: users install the libraries
below themselves with `pip`, directly from their publishers. Each library stays
under its own license, and you must follow those licenses.

## Direct dependencies

| Library | Purpose | License |
|---|---|---|
| [MediaPipe](https://github.com/google-ai-edge/mediapipe) | Hand landmark detection (model files are bundled in the wheel, so it runs offline) | Apache License 2.0 |
| [opencv-contrib-python](https://github.com/opencv/opencv-python) | Camera access, drawing, preview window | MIT (packaging) and Apache 2.0 (OpenCV). The wheels also bundle FFmpeg (LGPL-2.1) and, on Linux, Qt (LGPL-3.0) |
| [NumPy](https://numpy.org) | Array maths used by OpenCV and MediaPipe | BSD 3-Clause (plus permissive licenses of bundled libraries) |
| [PySide6-Essentials](https://pypi.org/project/PySide6-Essentials/) (Qt for Python) | Draws the transparent on-screen pointer | LGPL-3.0 (also available under GPL-3.0 or a commercial license from The Qt Company). It is installed separately via `pip` and used unmodified as a dynamically linked library |
| [PyAutoGUI](https://github.com/asweigart/pyautogui) | Moving the mouse and clicking | BSD 3-Clause |

## Transitive dependencies

These libraries install their own dependencies (for example `protobuf`,
`absl-py`, `attrs`, `flatbuffers`, `jax`, `matplotlib`, `sounddevice`,
`PyMsgBox`, `PyTweening`, `PyScreeze`, `pygetwindow`, `MouseInfo`). To produce
the exact, current list of every installed package and its license, run:

```
pip install pip-licenses
pip-licenses --format=markdown --with-urls
```

## The hand model file

`hand_landmarker.task` is a separate file published by Google with MediaPipe. It is not part of this
repository and is not downloaded by the program (see [docs/MODEL_INSTALL.md](docs/MODEL_INSTALL.md)). Check the
license stated on its official model card before bundling it into an .exe you give to others; it was
**not** checked here (no internet).

## If you ever bundle or redistribute (for example with PyInstaller)

Redistribution needs the Owner's written permission (see LICENSE). If it is
given, the bundle must also:

- include the full license text and notices of every bundled library (Apache 2.0
  and BSD require this);
- keep LGPL components (FFmpeg, Qt, PySide6) replaceable by the user, for example as
  dynamic libraries, and offer their source as the LGPL requires.

This file is an informational summary, not legal advice. Always check each
publisher's current license text before distributing.
