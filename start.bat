@echo off
setlocal
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" goto :checkenv
echo [INFO] .venv not found. Running install.bat first ...
call "%~dp0install.bat"
if errorlevel 1 exit /b 1

:checkenv
if not exist ".env" copy /Y ".env.example" ".env" >nul

set "VILLAGE_OPEN_BROWSER=1"
echo.
echo Starting Pickle AI Village at http://127.0.0.1:8792 ...
echo Press Ctrl+C in this window to stop.
echo.
".venv\Scripts\python.exe" server.py
pause
