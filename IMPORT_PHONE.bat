@echo off
chcp 65001 >nul
title Tareekh Ki Kahani - IMPORT PHONE RECORDINGS
cd /d "%~dp0"
call "%~dp0factory\setup.bat"
set EP=%1
if "%EP%"=="" set /p EP=Which video number? (example 11):
set EP=00%EP%
set EP=tk%EP:~-3%
if not exist "Phone recordings\%EP%\long" mkdir "Phone recordings\%EP%\long" & mkdir "Phone recordings\%EP%\short1" & mkdir "Phone recordings\%EP%\short2" & mkdir "Phone recordings\%EP%\short3"
python factory\phone_pack.py import %EP%
echo.
echo Done. Now run RENDER.bat
pause
