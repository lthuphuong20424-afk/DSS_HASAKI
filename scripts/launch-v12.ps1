# Windows PowerShell 5.1 or newer. Local installation dedicated to the V1.2 ZIP.
[CmdletBinding()]
param([ValidateSet('Start','Stop','Account','Check')][string]$Action='Start')
$ErrorActionPreference='Stop'
$Root=Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $Root
$Project='hasaki_dss_v12'
$File=Join-Path $Root '.env.v12'
$ComposeFile=Join-Path $Root 'docker-compose.yml'
$Volume='hasaki_dss_v12_pgdata'
$Logo=Join-Path $Root 'frontend/public/hasaki.webp'

function New-LocalKey([int]$Count) {
    $buf=New-Object byte[] $Count
    $rng=[System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($buf) } finally { $rng.Dispose() }
    return [BitConverter]::ToString($buf).Replace('-','').ToLowerInvariant()
}
function Initialize-LocalConfig {
    $config=@(
        '# Hasaki V1.2 - thong tin rieng tren may nay. Khong chia se.'
        'ENVIRONMENT=local'
        'COMPOSE_PROJECT_NAME=hasaki_dss_v12'
        'DB_CONTAINER_NAME=hasaki_dss_v12_db'
        'PGDATA_VOLUME=hasaki_dss_v12_pgdata'
        'HASAKI_IMAGE_TAG=local-v12'
        'POSTGRES_DB=hasaki_dss'
        'POSTGRES_USER=hasaki'
        "POSTGRES_PASSWORD=$(New-LocalKey 24)"
        'POSTGRES_PORT=15434'
        "JWT_SECRET_KEY=$(New-LocalKey 40)"
        'JWT_ALGORITHM=HS256'
        'JWT_EXPIRE_MINUTES=480'
        "SEED_CAT_PASSWORD=$(New-LocalKey 10)"
        "SEED_MKT_PASSWORD=$(New-LocalKey 10)"
        "SEED_ADMIN_PASSWORD=$(New-LocalKey 10)"
        'ACTIVE_RUN_ID=RUN_20261224_233851_HN_SITE_DEFAULT'
        'FRONTEND_PORT=5174'
        'BACKEND_PORT=8001'
        'VITE_API_BASE_URL=http://localhost:8001'
        'CORS_ORIGINS=http://localhost:5174,http://127.0.0.1:5174'
    )
    # CreateNew refuses to overwrite an existing file even on simultaneous launches.
    $stream=[IO.File]::Open($File,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)
    try {
        $bytes=[Text.Encoding]::ASCII.GetBytes(($config -join [Environment]::NewLine)+[Environment]::NewLine)
        $stream.Write($bytes,0,$bytes.Length)
    } finally { $stream.Dispose() }
}
function Read-LocalConfig {
    $values=@{}
    foreach ($line in (Get-Content -LiteralPath $File)) {
        if ($line -match '^([A-Z][A-Z0-9_]*)=(.+)$') { $values[$Matches[1]]=$Matches[2] }
    }
    if ($values.PGDATA_VOLUME -ne $Volume -or $values.COMPOSE_PROJECT_NAME -ne $Project -or
        $values.DB_CONTAINER_NAME -ne 'hasaki_dss_v12_db' -or $values.HASAKI_IMAGE_TAG -ne 'local-v12') {
        throw 'Sai cau hinh V1.2. Hay dung lai tep .env.v12 goc cua lan cai dat nay.'
    }
    foreach ($k in 'POSTGRES_PASSWORD','JWT_SECRET_KEY','SEED_CAT_PASSWORD','SEED_MKT_PASSWORD','SEED_ADMIN_PASSWORD') {
        if (-not $values[$k]) { throw "Thieu $k trong .env.v12" }
    }
    return $values
}
function Invoke-LocalCompose {
    $files=@('-f',$ComposeFile)
    $photoFile=Join-Path $Root 'TAI_ANH/offline.yml'
    $photoIndex=Join-Path $Root 'TAI_ANH/web/products/local-index.json'
    if ((Test-Path -LiteralPath $photoIndex -PathType Leaf) -and (Test-Path -LiteralPath $photoFile -PathType Leaf)) {
        $files+=@('-f',$photoFile)
    }
    & docker compose --project-name $Project --env-file $File @files @args
    if ($LASTEXITCODE -ne 0) { throw 'Lenh Docker Compose chua hoan tat. Xem thong bao o tren.' }
}
function Wait-LocalUrl([string]$Url) {
    for ($i=0;$i -lt 60;$i++) {
        try {
            $response=Invoke-WebRequest -UseBasicParsing -Uri $Url -TimeoutSec 3
            if ($response.StatusCode -eq 200) { return }
        } catch { }
        Start-Sleep -Seconds 2
    }
    throw "Chua mo duoc $Url. Kiem tra Docker Desktop."
}
if ($Action -eq 'Account') {
    if (-not (Test-Path -LiteralPath $File)) { throw 'Hay chay CHAY_HASAKI.cmd truoc.' }
    $cfg=Read-LocalConfig
    Write-Host '1. Marketing      - mkt_manager'
    Write-Host '2. Danh muc       - cat_manager'
    Write-Host '3. Quan tri       - admin'
    $which=Read-Host 'Chon 1, 2 hoac 3 de sao chep mat khau khoi tao'
    switch ($which) {
        '1' { $key='SEED_MKT_PASSWORD'; $account='mkt_manager' }
        '2' { $key='SEED_CAT_PASSWORD'; $account='cat_manager' }
        '3' { $key='SEED_ADMIN_PASSWORD'; $account='admin' }
        default { throw 'Hay nhap 1, 2 hoac 3.' }
    }
    Set-Clipboard -Value $cfg[$key]
    Write-Host "Ten dang nhap: $account" -ForegroundColor Green
    Write-Host 'Da sao chep mat khau khoi tao. Bam Ctrl+V vao o mat khau tren trinh duyet.'
    Write-Host 'Neu da doi mat khau, hay dung mat khau moi.'
    exit 0
}
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { throw 'Can cai va mo Docker Desktop truoc.' }
& docker compose version
if ($LASTEXITCODE -ne 0) { throw 'Khong tim thay Docker Compose. Hay kiem tra Docker Desktop.' }
if ($Action -ne 'Check') {
    & docker info --format '{{.ServerVersion}}' | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Hay mo Docker Desktop va doi Docker Engine khoi dong xong.' }
}
if (-not (Test-Path -LiteralPath $File)) {
    if ($Action -eq 'Stop') { throw 'Thu muc nay chua co cau hinh V1.2.' }
    if ($Action -eq 'Start') {
        $existing=& docker volume ls -q --filter "name=^$Volume$"
        if ($LASTEXITCODE -ne 0) { throw 'Khong kiem tra duoc du lieu Docker.' }
        if ($existing -contains $Volume) { throw 'May da co du lieu V1.2. Hay mo thu muc cai dat V1.2 cu hoac khoi phuc dung .env.v12. Khong xoa volume.' }
    }
    Initialize-LocalConfig
}
$cfg=Read-LocalConfig
foreach ($key in $cfg.Keys) {
    # Override conflicting host variables for this launcher process only.
    [Environment]::SetEnvironmentVariable($key,$cfg[$key],'Process')
}
if ($Action -eq 'Stop') {
    Invoke-LocalCompose stop
    Write-Host 'Da dung V1.2. Du lieu van duoc giu lai.'
    exit 0
}
if ((Get-FileHash -LiteralPath $Logo -Algorithm SHA256).Hash -ne 'aa4bca110793694dffeb49d7b46b6ee51ba9d1fc106526c13e9d93aab59681f1') {
    Write-Warning 'Logo khac tep goc. Kiem tra frontend/public/hasaki.webp.'
}
Invoke-LocalCompose config --quiet
if ($Action -eq 'Check') {
    Write-Host 'Cau hinh Docker Compose V1.2 hop le.'
    exit 0
}
Write-Host 'Dang chuan bi Hasaki DSS. Lan dau can co Internet de tai cac goi phu thuoc.'
$existingServices=@(Invoke-LocalCompose ps -a --services)
if (($existingServices -contains 'frontend') -and ($existingServices -contains 'backend') -and ($existingServices -contains 'db')) {
    Invoke-LocalCompose start db
    Invoke-LocalCompose up -d --no-deps --no-build backend frontend
} else {
    # init and backend use the same image. Build it once to avoid a tag race.
    Invoke-LocalCompose build backend frontend
    Invoke-LocalCompose up -d --no-build
}
$web='http://localhost:'+$cfg.FRONTEND_PORT
Wait-LocalUrl ('http://localhost:'+$cfg.BACKEND_PORT+'/health')
Wait-LocalUrl ($web+'/healthz')
Write-Host "Hasaki DSS V1.2.1 da san sang tai $web" -ForegroundColor Green
Write-Host 'Mo TAI_KHOAN.cmd de sao chep mat khau. Chon 1 de vao Marketing.'
Start-Process $web
