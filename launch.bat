@echo off
setlocal
cd /d "%~dp0"

rem Hidden launcher: hands off to launch.vbs via wscript.exe (no console window).
rem This window closes right away; the server and app window are started by launch.vbs.
if not exist "%~dp0launch.vbs" (
  echo [ERROR] launch.vbs not found in %~dp0
  pause
  exit /b 1
)
start "" wscript.exe "%~dp0launch.vbs"
exit /b 0
