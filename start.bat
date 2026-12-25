@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo 가상환경이 없어 install.bat 을 먼저 실행합니다...
  call install.bat
)

if not exist ".env" copy /Y ".env.example" ".env" >nul

set "VILLAGE_OPEN_BROWSER=1"
echo.
echo 피클 AI 마을을 시작합니다... 브라우저가 자동으로 열립니다.
echo 종료하려면 이 창에서 Ctrl+C 를 누르세요.
echo.
".venv\Scripts\python.exe" server.py
pause
