@echo off
setlocal
cd /d "%~dp0"

rem ---- read HOST / PORT from .env (default: 127.0.0.1:8792) ----
set "HOST=127.0.0.1"
set "PORT=8792"
if exist ".env" (
  for /f "tokens=2 delims==" %%A in ('findstr /b /i "HOST=" ".env" 2^>nul') do set "HOST=%%A"
  for /f "tokens=2 delims==" %%A in ('findstr /b /i "PORT=" ".env" 2^>nul') do set "PORT=%%A"
)
set "HOST=%HOST: =%"
set "HOST=%HOST:"=%"
set "PORT=%PORT: =%"
set "PORT=%PORT:"=%"
if not defined HOST set "HOST=127.0.0.1"
if not defined PORT set "PORT=8792"

set "PROBE_HOST=%HOST%"
if "%HOST%"=="0.0.0.0" set "PROBE_HOST=127.0.0.1"
if "%HOST%"=="::" set "PROBE_HOST=127.0.0.1"
set "URL=http://%PROBE_HOST%:%PORT%"

rem ---- already running? just open the browser ----
powershell -NoProfile -ExecutionPolicy Bypass -Command "try { $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 -Uri 'http://%PROBE_HOST%:%PORT%/api/health'; if ($r.StatusCode -eq 200) { exit 0 } } catch {}; exit 1" >nul 2>nul
if not errorlevel 1 (
  echo Pickle AI Village is already running at %URL%
  start "" "%URL%"
  exit /b 0
)

rem ---- first run: make sure the virtualenv exists ----
if not exist ".venv\Scripts\python.exe" (
  echo [INFO] First launch: running install.bat first ...
  call "%~dp0install.bat"
  if errorlevel 1 exit /b 1
)
if not exist ".env" copy /Y ".env.example" ".env" >nul

echo Starting Pickle AI Village at %URL% ...
start "Pickle AI Village" /min "%~dp0start.bat"
exit /b 0
