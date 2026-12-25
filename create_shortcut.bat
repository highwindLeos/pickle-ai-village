@echo off
setlocal
cd /d "%~dp0"

set "APP_DIR=%~dp0"
if "%APP_DIR:~-1%"=="\" set "APP_DIR=%APP_DIR:~0,-1%"

if not exist "%APP_DIR%\launch.vbs" (
  echo [ERROR] launch.vbs not found in %APP_DIR%
  pause
  exit /b 1
)
if not exist "%APP_DIR%\web\art\app-icon.ico" (
  echo [WARN] Icon file not found: web\art\app-icon.ico
  echo        The shortcut will use the default Windows icon.
)

rem Shortcut -> wscript.exe "launch.vbs" (no console window at all), icon = app-icon.ico
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ws = New-Object -ComObject WScript.Shell; $desktop = [Environment]::GetFolderPath('Desktop'); $lnkPath = Join-Path $desktop 'Pickle AI Village.lnk'; $s = $ws.CreateShortcut($lnkPath); $q = [string][char]34; $s.TargetPath = 'wscript.exe'; $s.Arguments = $q + (Join-Path $env:APP_DIR 'launch.vbs') + $q; $s.WorkingDirectory = $env:APP_DIR; $s.WindowStyle = 7; $s.Description = 'Pickle AI Village - local AI village dashboard'; $icon = Join-Path $env:APP_DIR 'web\art\app-icon.ico'; if (Test-Path -LiteralPath $icon) { $s.IconLocation = $icon + ',0' }; $s.Save(); Write-Host ('[OK] Desktop shortcut created: ' + $lnkPath)"
if errorlevel 1 (
  echo [ERROR] Could not create the desktop shortcut.
  pause
  exit /b 1
)
echo.
echo A "Pickle AI Village" icon is now on your Desktop.
echo Double-click it to start the village silently (no console window) and open it as an app window.
echo.
pause
exit /b 0
