@echo off
setlocal
cd /d "%~dp0.." || exit /b 1
if not exist "ANH_HASAKI\BAT_ANH.cmd" (
  echo Khong thay ANH_HASAKI gan thu muc TAI_ANH.
  pause
  exit /b 1
)
call "ANH_HASAKI\BAT_ANH.cmd"
exit /b %ERRORLEVEL%
