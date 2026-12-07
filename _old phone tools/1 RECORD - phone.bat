@echo off
title Explanation Videos - RECORD with the phone
chcp 65001 >nul
set PYTHONIOENCODING=utf-8

pushd "%~dp0_factory" || (echo The _factory folder was not found. & pause & exit /b 1)
call factory\setup.bat || goto end

set "NUM="
set /p NUM=Which video number? (example 1):
if "%NUM%"=="" (echo No number typed. & goto end)
set "PFX=ev"
for /f "tokens=1,* delims==" %%a in ('findstr /b /i "prefix" CHANNEL.txt 2^>nul') do set "PFX=%%b"
set "PFX=%PFX: =%"
set "EP=00%NUM%"
set "EP=%PFX%%EP:~-3%"

echo.
echo  Video: %EP%
echo.
echo   1 = Make the script page for the phone (read it on the phone while you record)
echo   2 = Import the phone recordings (after you copied them into Phone recordings\%EP%\)
echo.
set "CH="
set /p CH=Type 1 or 2:
if "%CH%"=="1" goto script
if "%CH%"=="2" goto import
echo Please type 1 or 2.
goto end

:script
python factory\phone_pack.py script %EP%
echo.
echo  Open the page on the phone, record each scene as its own file (01, 02 ...).
goto end

:import
if not exist "..\Phone recordings\%EP%\long" mkdir "..\Phone recordings\%EP%\long" "..\Phone recordings\%EP%\short1" "..\Phone recordings\%EP%\short2" "..\Phone recordings\%EP%\short3" 2>nul
echo.
echo  Copy the phone files into:
echo    Phone recordings\%EP%\long     (the long video, one file per scene, in order)
echo    Phone recordings\%EP%\short1   short2   short3   (the Shorts)
echo.
pause
python factory\phone_pack.py import %EP%
echo.
echo  Next: Colab - 2 TRANSCRIBE (video number %NUM%).
goto end

:end
popd
echo.
pause
