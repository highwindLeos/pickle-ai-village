@echo off
setlocal
cd /d "%~dp0"

set "APP_DIR=%~dp0"
if "%APP_DIR:~-1%"=="\" set "APP_DIR=%APP_DIR:~0,-1%"

if not exist "%APP_DIR%\launch.bat" (
  echo [ERROR] launch.bat not found in %APP_DIR%
  pause
  exit /b 1
)
if not exist "%APP_DIR%\web\art\app-icon.ico" (
  echo [WARN] Icon file not found: web\art\app-icon.ico
  echo        The shortcut will use the default Windows icon.
)

powershell -NoProfile -ExecutionPolicy Bypass -Command "$ws = New-Object -ComObject WScript.Shell; $desktop = [Environment]::GetFolderPath('Desktop'); $lnkPath = Join-Path $desktop 'Pickle AI Village.lnk'; $s = $ws.CreateShortcut($lnkPath); $s.TargetPath = Join-Path $env:APP_DIR 'launch.bat'; $s.WorkingDirectory = $env:APP_DIR; $s.WindowStyle = 1; $s.Description = 'Pickle AI Village - local AI village dashboard'; $icon = Join-Path $env:APP_DIR 'web\art\app-icon.ico'; if (Test-Path -LiteralPath $icon) { $s.IconLocation = $icon + ',0' }; $s.Save(); Write-Host ('[OK] Desktop shortcut created: ' + $lnkPath)"
if errorlevel 1 (
  echo [ERROR] Could not create the desktop shortcut.
  pause
  exit /b 1
)
echo.
echo A "Pickle AI Village" icon is now on your Desktop.
echo Double-click it to start the village (and open it in your browser).
echo.
pause
exit /b 0
