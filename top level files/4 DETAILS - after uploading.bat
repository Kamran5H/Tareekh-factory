@echo off
title Explanation Videos - DETAILS (after uploading)
pushd "%~dp0_factory" || (echo The _factory folder was not found next to this file. & pause & exit /b 1)
call factory\setup.bat || goto end

echo.
echo  STEP 1 (you):  upload the video and the 3 Shorts in YouTube Studio by hand.
echo                 The title can stay as the file name.
echo  STEP 2 (this): fills in title, description + chapters, tags, thumbnail, Urdu + English
echo                 subtitles and the schedule. Running it again is safe.
echo.
pause

%PY% -c "import googleapiclient, google_auth_oauthlib" >nul 2>&1 || %PY% -m pip install --user --quiet --disable-pip-version-check google-api-python-client google-auth-oauthlib google-auth-httplib2
chcp 65001 >nul
%PY% factory\yt_details.py %*

:end
popd
echo.
pause
