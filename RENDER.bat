@echo off
chcp 65001 >nul
title Tareekh Ki Kahani - RENDER
cd /d "%~dp0"
call "%~dp0factory\setup.bat" || goto :end
echo.
echo Making videos... (AI voice needs internet)
echo Your recordings are listened to first, for the subtitles. The first time this downloads a 1.5 GB speech model - please wait.
python "factory\render.py" %*
:end
echo.
pause
