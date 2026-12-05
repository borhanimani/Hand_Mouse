@echo off
REM Builds dist\HandMouse.exe (ONE file) and a release folder. Run on Windows, in the project folder.
REM   build_windows.bat          normal build, with a console window showing the log
REM   build_windows.bat window   no console window (no log; quit with Q in the preview or the panel)
REM   build_windows.bat admin    the exe asks for administrator rights (NOT recommended: only needed to
REM                              control administrator windows such as Task Manager)
REM Before building: put models\hand_landmarker.task (+ .sha256) in place, see docs\MODEL_INSTALL.md
setlocal
cd /d "%~dp0"

set EXTRA=
for %%A in (%*) do (
  if /i "%%A"=="admin"  set EXTRA=%EXTRA% --uac-admin
  if /i "%%A"=="window" set EXTRA=%EXTRA% --noconsole
)

if not exist models\hand_landmarker.task (
  echo ERROR: models\hand_landmarker.task is missing. See docs\MODEL_INSTALL.md
  exit /b 1
)
if not exist .venv\Scripts\activate.bat py -3.12 -m venv .venv
call .venv\Scripts\activate.bat
python -m PyInstaller --version >nul 2>nul
if errorlevel 1 (
  echo ERROR: PyInstaller is not installed in the existing environment.
  echo This offline build does not install or download packages.
  exit /b 1
)

set MODELDATA=--add-data "models\hand_landmarker.task;models"
if exist models\hand_landmarker.task.sha256 set MODELDATA=%MODELDATA% --add-data "models\hand_landmarker.task.sha256;models"
set ICONDATA=--add-data "assets\HandMouse.ico;assets"

python -m PyInstaller --noconfirm --clean --onefile --name HandMouse --icon assets\HandMouse.ico ^
  --version-file packaging\version_info.txt %MODELDATA% %ICONDATA% %EXTRA% ^
  --collect-all mediapipe --exclude-module PySide6.QtNetwork ^
  --exclude-module tkinter --exclude-module pytest --exclude-module unittest ^
  run_handmouse.py || goto :error

REM The release folder: the exe plus the documents people need.
rmdir /s /q release 2>nul
mkdir release
copy /y dist\HandMouse.exe release\ >nul
for %%F in (README.md LICENSE THIRD_PARTY_NOTICES.md) do copy /y %%F release\ >nul
for %%F in (USER_GUIDE.md PRIVACY.md SECURITY.md KNOWN_LIMITATIONS.md DEPENDENCIES.md SIGNING.md) do copy /y docs\%%F release\ >nul
python -m pip freeze > release\DEPENDENCY_MANIFEST.txt
certutil -hashfile release\HandMouse.exe SHA256 > release\HandMouse.exe.sha256.txt
echo.
echo Done: release\HandMouse.exe  (sign it, test it, see docs\BUILD_WINDOWS.md and docs\SECURITY_AUDIT.md)
exit /b 0

:error
echo Build failed. See the messages above.
exit /b 1
