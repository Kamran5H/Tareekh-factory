@echo off
title Explanation Videos - PUBLISH to YouTube
pushd "%~dp0_factory" || (echo The _factory folder was not found next to this file. & pause & exit /b 1)
call factory\setup.bat || goto end

echo.
echo  PUBLISH: uploads a finished video from "Ready to Upload" to YouTube and fills in everything:
echo    title, description (chapters, sources, picture credits), tags, not for kids, altered content,
echo    Urdu language, Education category, thumbnail, Public / Schedule, Urdu + English subtitles, comment.
echo  It asks its questions first and uploads ONLY after you type YES.
echo  A separate Chrome window opens: the first time, sign in there to the Google account of Sensor-5.
echo.

%PY% -c "import playwright" >nul 2>&1 || %PY% -m pip install --user --quiet --disable-pip-version-check playwright
chcp 65001 >nul
%PY% factory\publish.py %*

:end
popd
echo.
pause
