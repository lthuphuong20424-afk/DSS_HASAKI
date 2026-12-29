@echo off
setlocal
cd /d "%~dp0.." || exit /b 1
call "%~dp0chay_sua.bat" review
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="1" if exist "KET_QUA\XEM_SUA_ANH.html" start "" "%CD%\KET_QUA\XEM_SUA_ANH.html"
if not "%RESULT%"=="0" echo Xem thong bao phia tren truoc khi chay tiep.
pause
exit /b %RESULT%
