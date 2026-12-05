# Building the Windows .exe

Build on a Windows computer with **Python 3.12** and the project dependencies plus PyInstaller
already available locally. The build script does not install packages or access the internet.

## Before you build

1. Install the hand model: `docs/MODEL_INSTALL.md` (the file goes into `models\`). The build script
   stops if it is missing.
2. Ensure the build environment already contains the required project dependencies and PyInstaller.
   If PyInstaller is missing, the script stops rather than downloading it.
3. Optional checks: `pip-audit`, `bandit`, `ruff`, `mypy`, and the tests (`docs/DEPENDENCIES.md`).

## Build

```powershell
build_windows.bat            # normal: console window shows the log
build_windows.bat window     # no console window
build_windows.bat admin      # NOT recommended: the exe asks for administrator rights
```
Result: `release\` containing `HandMouse.exe` (one file, with the executable icon, window icon,
version information and the hand model inside), the documents, `DEPENDENCY_MANIFEST.txt` (exact package versions) and
`HandMouse.exe.sha256.txt`. The exe works with no other file.

## What the build does for safety

- No administrator rights are requested by default.
- QtNetwork, tkinter and the test frameworks are excluded.
- The version resource (`packaging/version_info.txt`) is added; set your name there.
- The existing `assets\HandMouse.ico` is embedded for the executable and bundled for the Qt window/taskbar icon.
- Nothing is signed: see `docs/SIGNING.md`.

## After you build (required before you share it)

Test the **.exe itself**, on a clean Windows user account or machine, with a real webcam, following
the checklist in `docs/SECURITY_AUDIT.md` section 5: camera released after exit, emergency stop,
repeated start/stop, no network traffic during a full session, offline operation. Write down the
results. Until then the .exe is **not verified**.

## Good to know

- A one-file exe unpacks itself into `%TEMP%` for each run (several seconds to start; hundreds of MB).
  For a stricter setup, use `--onedir` in `build_windows.bat` and ship the whole folder.
- SmartScreen/antivirus may warn about an unsigned exe, and a program that moves the mouse looks
  suspicious to them. Signing helps; never ask users to disable their antivirus.
- If the exe says MediaPipe data or the model is missing, check that `models\hand_landmarker.task`
  existed at build time and that `--collect-all mediapipe` is still in the build command.
- Giving the exe to others is redistribution: allowed only with your written permission (LICENSE).
  Keep `LICENSE` and `THIRD_PARTY_NOTICES.md` with it (the release folder already has them).
- The icon comes from `assets/HandMouse.ico`; replace it and rebuild to change it.
