@echo off
:: Called by every bat:  call factory\setup.bat || goto end
:: Finds Python (sets PY) and installs the tools once per computer.
:: No "chcp 65001" here: it breaks typed answers (set /p). Each bat switches to UTF-8 right before its main program.
set PYTHONIOENCODING=utf-8

set "PY="
python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" <nul >nul 2>nul && set "PY=python"
if not defined PY (py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" <nul >nul 2>nul && set "PY=py -3")
if not defined PY (
    echo.
    echo  Python 3.10 or newer was not found on this computer.
    echo  Install it from  https://www.python.org/downloads/
    echo  IMPORTANT: tick "Add python.exe to PATH" in the installer, then double-click this file again.
    exit /b 1
)

:: one time per computer (the marker is on this PC, not in Google Drive, so every helper's PC installs its own tools)
set "EV_READY=%LOCALAPPDATA%\ExplanationVideos\tools_ready_6"
if exist "%EV_READY%" exit /b 0

echo.
echo  First time on this computer: getting the tools ready (2-5 minutes, needs internet) ...
%PY% -m pip install --user --quiet --disable-pip-version-check ^
    pillow numpy scipy soundfile imageio-ffmpeg edge-tts ^
    arabic-reshaper python-bidi uharfbuzz fonttools brotli "opencv-contrib-python-headless<5" <nul
if errorlevel 1 (
    echo.
    echo  Installing the tools failed. Check the internet and double-click the file again.
    exit /b 1
)
if not exist "%LOCALAPPDATA%\ExplanationVideos" mkdir "%LOCALAPPDATA%\ExplanationVideos"
echo ok> "%EV_READY%"
echo  Tools ready.
exit /b 0
