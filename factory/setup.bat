@echo off
title Explanation Videos - Setup
chcp 65001 >nul

:: Check Python
where python >nul 2>nul
if errorlevel 1 (
    echo.
    echo  Python not found. Install from https://www.python.org/downloads/
    echo  IMPORTANT: Tick "Add python.exe to PATH" during install, then re-run.
    exit /b 1
)

:: Check version >= 3.10
for /f "tokens=2,3 delims=. " %%a in ('python --version 2^>^&1') do (
    set PY_MAJ=%%a
    set PY_MIN=%%b
)
if %PY_MAJ% LSS 3 (
    echo Python 3.10+ required. Found %PY_MAJ%.%PY_MIN%. Please upgrade.
    exit /b 1
)
if %PY_MAJ% EQU 3 if %PY_MIN% LSS 10 (
    echo Python 3.10+ required. Found %PY_MAJ%.%PY_MIN%. Please upgrade.
    exit /b 1
)

:: Skip if already initialized
if exist "%~dp0.ready5" exit /b 0

echo First run: installing tools (one time, needs internet)...

:: Core packages
python -m pip install --user --quiet --upgrade pip
python -m pip install --user --quiet ^
    edge-tts pillow imageio-ffmpeg sounddevice soundfile numpy ^
    arabic-reshaper python-bidi uharfbuzz fonttools brotli ^
    faster-whisper "opencv-contrib-python-headless<5" ^
    psutil pydantic pyyaml tqdm requests

if errorlevel 1 (
    echo Install failed. Check internet connection and try again.
    exit /b 1
)

:: Optional: CLIP for image validation (large, skip if no internet)
python -m pip install --user --quiet "clip @ git+https://github.com/openai/CLIP.git" 2>nul || echo CLIP skipped (optional)

:: Create ready marker
echo ok> "%~dp0.ready5"
echo Setup complete.
exit /b 0