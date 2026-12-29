@echo off
setlocal
cd /d "%~dp0.." || goto wrong
if not exist "ANH_HASAKI\BAT_ANH.cmd" goto wrong
if not exist "CHAY_HASAKI.cmd" goto wrong
if not exist "docker-compose.yml" goto wrong
if not exist ".env.v12" goto off
findstr /x /c:"COMPOSE_PROJECT_NAME=hasaki_dss_v12" ".env.v12" >nul || goto wrong
findstr /x /c:"HASAKI_IMAGE_TAG=local-v12" ".env.v12" >nul || goto wrong
if not exist "TAI_ANH\web\index.html" goto wrong
if not exist "TAI_ANH\web\products\local-index.json" goto wrong
findstr /x /c:"VITE_API_BASE_URL=http://localhost:8001" ".env.v12" >nul || goto port
findstr /x /c:"BACKEND_PORT=8001" ".env.v12" >nul || goto port
findstr /x /c:"FRONTEND_PORT=5174" ".env.v12" >nul || goto port
powershell.exe -NoLogo -NoProfile -NonInteractive -Command "try { if ((Invoke-WebRequest -UseBasicParsing -Uri 'http://localhost:8001/health' -TimeoutSec 6).StatusCode -ne 200) { exit 1 } } catch { exit 1 }"
if errorlevel 1 goto off
set "HASAKI_IMAGE_TAG=local-v12"
set "FRONTEND_PORT=5174"
set "VITE_API_BASE_URL=http://localhost:8001"
docker info --format "{{.ServerVersion}}" >nul 2>&1
if errorlevel 1 goto off
docker compose --project-name hasaki_dss_v12 --env-file ".env.v12" -f "docker-compose.yml" -f "TAI_ANH/offline.yml" config --quiet
if errorlevel 1 goto failed
echo Dang cap nhat giao dien V1.2. Khong khoi dong lai database.
docker compose --project-name hasaki_dss_v12 --env-file ".env.v12" -f "docker-compose.yml" -f "TAI_ANH/offline.yml" up -d --no-deps --no-build --pull never --force-recreate frontend
if errorlevel 1 goto failed
powershell.exe -NoLogo -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; for ($i=0; $i -lt 15; $i++) { try { (Invoke-WebRequest -UseBasicParsing -Uri 'http://localhost:5174/products/local-index.json' -TimeoutSec 3).Content | ConvertFrom-Json | Out-Null; exit 0 } catch { Start-Sleep -Seconds 1 } }; exit 1"
if errorlevel 1 goto failed
echo Da bat giao dien anh tren may. Mo http://localhost:5174 va bam Ctrl + F5.
pause
exit /b 0
:wrong
echo Dat nguyen thu muc TAI_ANH ben canh CHAY_HASAKI.cmd cua ban V1.2.
goto end
:off
echo Hay mo Docker Desktop va chay CHAY_HASAKI.cmd trong thu muc V1.2 truoc.
goto end
:port
echo Ban nay dung localhost:8001 cho API va localhost:5174 cho giao dien. Kiem tra .env.v12.
goto end
:failed
echo Chua xac nhan giao dien. Xem loi phia tren. Dung 06_VE_BAN_CU.cmd de tro ve giao dien goc.
:end
pause
exit /b 1
