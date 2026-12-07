title Explanation Videos - TRANSCRIBE (what you really said)
@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
pushd "%~dp0.." || (echo Factory folder not found & pause & exit /b 1)
call factory\setup.bat || goto end
echo The first time this downloads a 1.5 GB speech model - please wait.
python factory\listen.py %*
:end
popd
echo.
pause
