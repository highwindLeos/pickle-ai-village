@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

where py >nul 2>nul
if %errorlevel%==0 (set "PY=py -3") else (set "PY=python")

if not exist ".venv\Scripts\python.exe" (
  echo [1/3] 가상환경(.venv)을 만듭니다...
  %PY% -m venv .venv
  if errorlevel 1 goto :fail
)

echo [2/3] 필요한 패키지를 설치합니다...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :fail

if not exist ".env" (
  echo [3/3] .env 파일을 만듭니다 ^(.env.example 복사^)
  copy /Y ".env.example" ".env" >nul
) else (
  echo [3/3] 기존 .env 파일을 그대로 둡니다.
)

echo.
echo 설치 완료! 이제 start.bat 을 실행하세요.
pause
exit /b 0

:fail
echo.
echo 설치 중 오류가 발생했습니다. Python 3.10 이상이 설치되어 있는지 확인해 주세요.
echo (python.org 에서 받거나 Microsoft Store 의 Python 을 설치)
pause
exit /b 1
