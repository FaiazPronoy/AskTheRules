@echo off
rem Start AskTheRules on this Windows machine: http://127.0.0.1:8765
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo Creating the Python environment...
  py -3.12 -m venv .venv || goto :error
  ".venv\Scripts\python.exe" -m pip install -e ".[local-models,redis]" || goto :error
)

if not exist "web\dist\index.html" (
  where npm >nul 2>nul || (echo npm is needed once to build the web app. & goto :error)
  pushd web
  call npm ci || goto :error
  call npm run build || goto :error
  popd
)

set PYTHONUTF8=1
if not exist "data\asktherules.db" (
  echo Ingesting the demo documents...
  ".venv\Scripts\asktherules.exe" ingest || goto :error
)

start "" http://127.0.0.1:8765
".venv\Scripts\asktherules.exe" serve --port 8765
goto :eof

:error
echo.
echo AskTheRules did not start. Read the message above.
pause
exit /b 1
