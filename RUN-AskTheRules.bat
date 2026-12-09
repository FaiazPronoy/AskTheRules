@echo off
setlocal
title AskTheRules
cd /d "%~dp0"

echo ==========================================
echo   ASKTHERULES  (answers with their sources)
echo ==========================================
echo.

where py >nul 2>&1
if errorlevel 1 (
  echo [X] Python was not found.
  echo     Install Python 3.12 from python.org, tick "Add to PATH",
  echo     then run this file again.
  echo.
  pause
  exit /b 1
)

rem another program on the same port stops the server from starting
netstat -ano | findstr /r /c:":8766 .*LISTENING" >nul && (
  echo [X] Port 8766 is already in use. Close the other AskTheRules window first.
  pause
  exit /b 1
)

echo [1/5] Checking the Python environment ...
if not exist ".venv\Scripts\python.exe" (
  echo       creating it, the first run takes a few minutes ...
  py -3.12 -m venv .venv || goto fail
  ".venv\Scripts\python.exe" -m pip install -e ".[local-models,redis]" || goto fail
)

if not exist ".env" (
  echo       Writing a local .env from .env.example ...
  copy /y ".env.example" ".env" >nul
)

echo [2/5] Checking the web app build ...
set "STAMP="
for /f %%h in ('git log -1 --format^=%%h -- web 2^>nul') do set "STAMP=%%h"
set "BUILT="
if exist "web\dist\.stamp" set /p BUILT=<"web\dist\.stamp"
rem no build yet, or no git to compare with: a missing build always gets built
if not exist "web\dist\index.html" set "BUILT=none"
if not "%BUILT%"=="%STAMP%" (
  where npm >nul 2>&1 || (
    echo [X] Node.js is needed once to build the web app. Install Node 20 from nodejs.org.
    goto fail
  )
  echo       building it ...
  pushd web
  call npm ci --no-audit --no-fund || (popd & goto fail)
  call npm run build || (popd & goto fail)
  popd
  if defined STAMP (echo %STAMP%)>"web\dist\.stamp"
)

set PYTHONUTF8=1
echo [3/5] Checking the demo documents ...
if not exist "data\asktherules.db" (
  echo       reading the 12 demo university documents into the index ...
  ".venv\Scripts\asktherules.exe" ingest || goto fail
)

echo [4/5] Starting the server ...
start "AskTheRules server" /min ".venv\Scripts\asktherules.exe" serve --port 8766

echo [5/5] Waiting for it to answer ...
for /l %%i in (1,1,40) do (
  curl -s -o nul http://127.0.0.1:8766/ && goto ready
  timeout /t 2 /nobreak >nul
)
echo [X] The server did not answer. Look at the "AskTheRules server" window for the error.
pause
exit /b 1

:ready
echo       Ready.
echo.
echo   Open      http://127.0.0.1:8766/
echo.
echo   Admin     the password is ATR_ADMIN_PASSWORD in .env,
echo             or the one printed in the "AskTheRules server" window
echo   Live LLM  put GEMINI_API_KEY in .env; without it, quote mode still works
echo   Stop it   close the "AskTheRules server" window
echo.

start "" http://127.0.0.1:8766/
pause
exit /b 0

:fail
echo.
echo [X] AskTheRules did not start. Read the message above.
pause
exit /b 1
