@echo off
title Explanation Videos - FLOW HELPER (keep this window open while you use Google Flow)
pushd "%~dp0_factory" || (echo The _factory folder was not found next to this file. & pause & exit /b 1)
call factory\setup.bat || goto end
chcp 65001 >nul
%PY% factory\flow_helper.py %*
:end
popd
echo.
pause