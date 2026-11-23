# Dependencies

Only these packages are used directly. All run locally. **No vulnerability assessment (pip-audit)
has been run yet, and no hash-locked file exists yet:** both need internet access.

| Package | Used for | Notes |
|---|---|---|
| mediapipe >= 0.10.31, < 0.11 | Hand landmarks (Tasks API, local model file) | Removed the old `solutions` API in 0.10.31. Seen working here: 0.10.33 on Python 3.12 (import and error handling only) |
| opencv-contrib-python >= 4.10 | Camera, image conversion, small preview window | Required by MediaPipe. Seen here: 4.13.0.92. Do not install `opencv-python` next to it |
| numpy >= 1.26 | Arrays | Seen here: 2.4.4 |
| pyautogui >= 0.9.54, < 1.0 | Mouse and keyboard output | Its own dependencies (pymsgbox, pytweening, pyscreeze, ...) install with it |
| PySide6-Essentials >= 6.7, < 7 | Control panel, ring, messages | Optional: the program runs without it. QtNetwork is excluded from the .exe build |

`requirements-legacy.txt` is only for an existing, working installation that still uses the old hand
API (Python 3.9 to 3.12).

## Reproducible, hash-locked install (do this once, with internet)

```powershell
pip install pip-tools
pip-compile requirements.txt --generate-hashes -o requirements.lock
pip install --require-hashes -r requirements.lock
```
The build script uses `requirements.lock` automatically if it exists. Commit the lock file.

## Checks to run

```powershell
pip install -r requirements-dev.txt
pip-audit -r requirements.lock          # known vulnerabilities in dependencies
bandit -r handmouse                      # security linter
ruff check handmouse tests               # style and bug linter
mypy handmouse                           # types
python -m unittest discover -s tests -t .    # or: pytest
```
Write the results (including "no issues found" or the list of issues) into the release notes. Do
not upgrade blindly: change one package, run the tests, then record the result.

## Optional: block the .exe in the firewall yourself

Not done by the program. In PowerShell as Administrator:
```powershell
New-NetFirewallRule -DisplayName "HandMouse out" -Direction Outbound -Program "C:\path\HandMouse.exe" -Action Block
New-NetFirewallRule -DisplayName "HandMouse in"  -Direction Inbound  -Program "C:\path\HandMouse.exe" -Action Block
```
The rule belongs to that path. Remove it with `Remove-NetFirewallRule -DisplayName "HandMouse out"`.
