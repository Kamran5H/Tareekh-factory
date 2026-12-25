@echo off
title Explanation Videos - AI HELP (ChatGPT, Gemini, Claude.ai, Kilo ...)
pushd "%~dp0_factory" || (echo The _factory folder was not found next to this file. & pause & exit /b 1)
call factory\setup.bat || goto end

:menu
echo.
echo  ============================================================
echo   AI HELP
echo  ============================================================
echo   1 = COPY the request for a NEW SCRIPT        (then paste it into the AI chat)
echo   2 = COPY the request for FACT CHECK + FLOW PROMPTS   (after TRANSCRIBE)
echo   3 = SAVE the AI's answer   (first press COPY under the AI's answer)
echo   4 = CHECK a script and its Flow prompts for mistakes  (and the lines to RECORD AGAIN)
echo   5 = RETENTION: which words were spoken when viewers left?   (times from YouTube Studio)
echo   6 = WHAT DO I DO NOW?   (the next step of every video)
echo   7 = DROP a wrong real picture   (names on PICTURES_CHECK.jpg, example 05b)
echo   8 = FIX: copy the mistakes of a script for the AI to repair
echo   0 = close
echo.
set "CH="
set /p CH=Type a number (1 to 8) and press Enter:
if "%CH%"=="1" goto newscript
if "%CH%"=="2" goto prompts
if "%CH%"=="3" goto save
if "%CH%"=="4" goto check
if "%CH%"=="5" goto retention
if "%CH%"=="6" goto next
if "%CH%"=="7" goto drop
if "%CH%"=="8" goto fix
if "%CH%"=="0" goto end
if "%CH%"=="" goto end
echo  Please type a number from 1 to 8.
goto menu

:newscript
chcp 65001 >nul
%PY% factory\ai_help.py script
goto end

:prompts
call :asknum || goto menu
chcp 65001 >nul
%PY% factory\ai_help.py prompts %NUM%
goto end

:save
set "NUM="
set /p NUM=Video number (example 1) - for a NEW SCRIPT just press Enter:
chcp 65001 >nul
%PY% factory\ai_help.py save %NUM%
goto end

:check
call :asknum || goto menu
chcp 65001 >nul
%PY% factory\validate_episodes.py %NUM% --online
if exist "..\Flow pictures and videos\%EV%\PROMPTS.txt" (%PY% factory\flow_validator.py %NUM%) else (echo  No PROMPTS.txt yet for this video - Flow prompts are checked after TRANSCRIBE.)
goto end

:retention
call :asknum || goto menu
echo  YouTube Studio ^> the video ^> Analytics ^> Engagement: read the times where the line drops.
set "TIMES="
set /p TIMES=Times (example 1:12, 3:40):
if not defined TIMES (echo  No times typed. & goto menu)
set "TIMES=%TIMES:"=%"
chcp 65001 >nul
%PY% factory\retention.py %NUM% "%TIMES%"
goto end

:next
chcp 65001 >nul
%PY% factory\ai_help.py next
goto end

:drop
call :asknum || goto menu
if exist "images\%EV%\PICTURES_CHECK.jpg" start "" "images\%EV%\PICTURES_CHECK.jpg"
set "PICS="
set /p PICS=Names of the wrong pictures (example 05b 07c):
if not defined PICS (echo  No names typed. & goto menu)
set "PICS=%PICS:"=%"
chcp 65001 >nul
%PY% factory\ai_help.py drop %NUM% "%PICS%"
goto end

:fix
call :asknum || goto menu
chcp 65001 >nul
%PY% factory\ai_help.py fix %NUM%
goto end

:asknum
set "NUM="
set /p NUM=Video number (example 1):
if "%NUM%"=="" (echo  No number typed. & exit /b 1)
for /f "delims=" %%e in ('%PY% -c "import sys; sys.path.insert(0, 'factory'); import channel; print(channel.ep(sys.argv[1]))" %NUM% 2^>nul') do set "EV=%%e"
exit /b 0

:end
popd
echo.
pause
