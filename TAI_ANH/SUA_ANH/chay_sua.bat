@echo off
setlocal
cd /d "%~dp0.." || exit /b 1
chcp 65001 >nul
set "PYTHONUTF8=1"
set "DSS_ORIGINAL="
if not exist "tai_anh.py" goto bad
if not exist "SUA_ANH\ma_loi.csv" goto bad
if not exist "Hasaki-DSS-Images.csv" goto bad
if not exist "web\index.html" goto bad
py -3 -c "import sys;sys.exit(sys.version_info < (3,9))" >nul 2>&1
if not errorlevel 1 goto py
python -c "import sys;sys.exit(sys.version_info < (3,9))" >nul 2>&1
if not errorlevel 1 goto python
docker image inspect hasaki_dss-backend:local-v12 >nul 2>&1
if errorlevel 1 goto no
echo Dung Python co san trong image Docker V1.2...
set "EXTRA="
if exist "..\ANH_HASAKI\web\products\product-images.json" for %%P in ("..\ANH_HASAKI\web\products") do set EXTRA=--mount "type=bind,source=%%~fP,target=/existing,readonly" --env DSS_ORIGINAL=/existing
docker run --rm --pull never --name hasaki_v12_tai_anh --workdir /work --mount "type=bind,source=%CD%,target=/work" %EXTRA% --env PYTHONUTF8=1 hasaki_dss-backend:local-v12 python -B -u SUA_ANH/sua_anh.py %1
exit /b %ERRORLEVEL%
:py
py -3 -B -u SUA_ANH\sua_anh.py %1
exit /b %ERRORLEVEL%
:python
python -B -u SUA_ANH\sua_anh.py %1
exit /b %ERRORLEVEL%
:bad
echo Kiem tra TAI_ANH\tai_anh.py va TAI_ANH\SUA_ANH\ma_loi.csv. Khong long them thu muc.
exit /b 1
:no
echo Mo Docker Desktop va chay CHAY_HASAKI.cmd cua V1.2, hoac dung Python 3.9 tro len.
exit /b 1
