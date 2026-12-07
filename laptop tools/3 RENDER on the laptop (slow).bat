@echo off
title Explanation Videos - RENDER on the laptop (slow - Colab is faster)
pushd "%~dp0.." || (echo The _factory folder was not found. & pause & exit /b 1)
call factory\setup.bat || goto end
set "NUM="
set /p NUM=Which video number? (example 1): 
if "%NUM%"=="" (echo No number typed. & goto end)
chcp 65001 >nul
%PY% factory\render.py %NUM%
:end
popd
echo.
pause
