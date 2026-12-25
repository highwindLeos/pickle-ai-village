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
if not defined PORT set "PORT=8792"

set "PROBE_HOST=%HOST%"
if "%HOST%"=="0.0.0.0" set "PROBE_HOST=127.0.0.1"
if "%HOST%"=="::" set "PROBE_HOST=127.0.0.1"

echo Stopping Pickle AI Village (port %PORT%) ...

rem ---- 1) PID file written by the running server ----
set "PID="
if exist ".village.pid" set /p PID=<".village.pid"
if not defined PID goto :portlookup
tasklist /FI "PID eq %PID%" /NH 2>nul | find "%PID%" >nul
if errorlevel 1 goto :portlookup
rem -- make sure the PID still belongs to our server (guards against a recycled PID)
rem -- hidden launcher (launch.vbs) runs server.py with pythonw.exe or python.exe, so match the command line
powershell -NoProfile -Command "try { $p = Get-CimInstance Win32_Process -Filter 'ProcessId=%PID%' -ErrorAction Stop; if ($p -and $p.CommandLine -match 'server\.py') { exit 0 } } catch {}; exit 1" >nul 2>nul
if errorlevel 1 goto :portlookup

echo Found server process PID %PID% - asking it to shut down ...
powershell -NoProfile -Command "try { Invoke-RestMethod -Method Post -TimeoutSec 2 -Uri 'http://%PROBE_HOST%:%PORT%/api/shutdown' | Out-Null } catch {}" >nul 2>nul
for /l %%I in (1,1,15) do (
  tasklist /FI "PID eq %PID%" /NH 2>nul | find "%PID%" >nul
  if errorlevel 1 goto :stopped
  timeout /t 1 /nobreak >nul
)
echo Process %PID% is still alive - forcing it to stop ...
taskkill /PID %PID% /T /F >nul 2>nul
goto :stopped

:portlookup
rem ---- 2) fall back to whatever is listening on the port ----
set "FOUND="
for /f "tokens=5" %%P in ('netstat -ano -p tcp 2^>nul ^| findstr /r /c:":%PORT% .*LISTENING"') do set "FOUND=%%P"
if not defined FOUND goto :not_running
echo Found process listening on port %PORT% (PID %FOUND%) - stopping ...
taskkill /PID %FOUND% /T /F >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Could not stop PID %FOUND%. Try running this script as Administrator.
  pause
  exit /b 1
)

:stopped
if exist ".village.pid" del /q ".village.pid" >nul 2>nul
echo [OK] Pickle AI Village stopped.
exit /b 0

:not_running
if exist ".village.pid" del /q ".village.pid" >nul 2>nul
echo Pickle AI Village is not running on port %PORT%.
exit /b 0
