@echo off
chcp 65001 >nul
title Tareekh Ki Kahani - COVERS FOR ALL SHORTS
cd /d "%~dp0"
call "%~dp0factory\setup.bat" || goto :end
python "factory\covers.py"
:end
echo.
pause
