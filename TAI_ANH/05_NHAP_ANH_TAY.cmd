@echo off
setlocal
cd /d "%~dp0" || exit /b 1
call "%~dp0chay_cong_cu.bat" manual
set "RESULT=%ERRORLEVEL%"
if exist "KET_QUA\XEM_ANH.html" start "" "%CD%\KET_QUA\XEM_ANH.html"
if not "%RESULT%"=="0" echo Xem thong bao phia tren truoc khi chay tiep.
pause
exit /b %RESULT%
