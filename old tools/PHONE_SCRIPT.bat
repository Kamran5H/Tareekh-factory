@echo off
chcp 65001 >nul
title Tareekh Ki Kahani - PHONE SCRIPT
cd /d "%~dp0"
call "%~dp0factory\setup.bat"
set EP=%1
if "%EP%"=="" set /p EP=Which video number? (example 11):
set EP=00%EP%
set EP=tk%EP:~-3%
python factory\phone_pack.py script %EP%
echo Copy "Phone recordings\%EP%_script.html" to your phone (WhatsApp to yourself / USB).
pause
