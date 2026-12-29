@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\launch-v12.ps1" -Action Account
if errorlevel 1 (
  echo.
  echo Chua hoan tat. Xem thong bao phia tren.
  pause
  exit /b 1
)
pause
exit /b 0
