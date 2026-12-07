@echo off
title Explanation Videos - TRANSCRIBE on the laptop (slow - Colab is faster)
pushd "%~dp0.." || (echo The _factory folder was not found. & pause & exit /b 1)
call factory\setup.bat || goto end
echo.
echo  Only use this when Colab does not work. The first time it downloads a 1.5 GB speech model.
echo.
chcp 65001 >nul
%PY% factory\listen.py %*
:end
popd
echo.
pause
