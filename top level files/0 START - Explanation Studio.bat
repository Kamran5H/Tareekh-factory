@echo off
title Explanation Studio
pushd "%~dp0_factory" || (echo The _factory folder was not found next to this file. & pause & exit /b 1)
call factory\setup.bat || (popd & pause & exit /b 1)
start "" %PY:python=pythonw% factory\studio.py
popd
