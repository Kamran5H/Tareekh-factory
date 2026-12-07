title Explanation Videos - RENDER
@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
pushd "%~dp0.." || (echo Factory folder not found & pause & exit /b 1)
call factory\setup.bat || goto end
set /p NUM=Which video number? (example 16, or just Enter = every recorded video): 
python factory\render.py %NUM%
:end
popd
echo.
pause
