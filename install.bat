@echo off
setlocal
cd /d "%~dp0"

set "PY="
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
  if not errorlevel 1 set "PY=py -3"
)

if not defined PY (
  where python >nul 2>nul
  if %errorlevel%==0 (
    python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
    if not errorlevel 1 set "PY=python"
  )
)

if not defined PY goto :nopython

if exist ".venv\Scripts\python.exe" goto :pipstep
echo [1/3] Creating virtual environment .venv ...
%PY% -m venv .venv
if errorlevel 1 goto :fail

:pipstep
echo [2/3] Installing packages from requirements.txt ...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 echo Warning: pip upgrade failed, continuing...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :fail

if exist ".env" goto :envexists
echo [3/3] Creating .env from .env.example ...
copy /Y ".env.example" ".env" >nul
goto :done

:envexists
echo [3/3] Keeping existing .env file.

:done
echo.
echo [OK] Install complete! Run start.bat to launch Pickle AI Village.
echo Tip: Run create_shortcut.bat to add a "Pickle AI Village" icon to your Desktop.
echo.
pause
exit /b 0

:nopython
echo.
echo [ERROR] Python 3.10 or newer was not found.
echo Please install Python 3.10+ from https://www.python.org/downloads/
echo (Check "Add Python to PATH" during installation.)
echo.
pause
exit /b 1

:fail
echo.
echo [ERROR] Install failed. Check the messages above and try again.
echo.
pause
exit /b 1
