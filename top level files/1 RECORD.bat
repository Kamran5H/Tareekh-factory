@echo off
title Explanation Videos - RECORD
pushd "%~dp0_factory" || (echo The _factory folder was not found next to this file. & pause & exit /b 1)
call factory\setup.bat || goto end

:: close an older recorder window that is still running
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*record_web.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }" >nul 2>&1

echo.
echo  ============================================================
echo   RECORD - the recorder opens in your browser
echo  ============================================================
echo   1. Pick the video at the top.
echo   2. Read each scene, click Record, then Stop. Takes save by themselves.
echo   3. Keep THIS window open while you record. Close it when done.
echo   4. Wait until Google Drive has uploaded the takes (Drive icon in the
echo      taskbar), then in Colab press  2. TRANSCRIBE.
echo.
echo   If the browser does not open, go to:  http://localhost:8765
echo.
chcp 65001 >nul
%PY% factory\record_web.py

:end
popd
echo.
pause
