#requires -Version 5.1
<#
HASAKI DSS V1.1 - start backend + frontend locally in the background.
- Ensures PostgreSQL container is up (docker compose up -d db) if the DB port is not reachable.
- Writes PID files and logs under .run/ (never tracked/shipped).
- Idempotent: if a service already answers on its port, it is not started twice.
#>
[CmdletBinding()]
param(
    [switch]$BackendOnly,
    [switch]$FrontendOnly
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $Root
$VenvPython = Join-Path $Root '.venv\Scripts\python.exe'
$EnvFile = Join-Path $Root '.env'
$RunDir = Join-Path $Root '.run'

function Write-Step([string]$Message) { Write-Host "==> $Message" -ForegroundColor Cyan }
function Fail([string]$Message) { Write-Host "ERROR: $Message" -ForegroundColor Red; exit 1 }

if (-not (Test-Path -LiteralPath $EnvFile)) { Fail '.env not found. Run .\scripts\setup.ps1 first.' }
if (-not (Test-Path -LiteralPath $VenvPython)) { Fail '.venv not found. Run .\scripts\setup.ps1 first.' }

$dotenv = @{}
foreach ($line in (Get-Content -LiteralPath $EnvFile -Encoding UTF8)) {
    $t = $line.Trim()
    if (-not $t -or $t.StartsWith('#')) { continue }
    $i = $t.IndexOf('=')
    if ($i -gt 0) { $dotenv[$t.Substring(0, $i).Trim()] = $t.Substring($i + 1).Trim() }
}
$backPort = if ($dotenv['BACKEND_PORT']) { [int]$dotenv['BACKEND_PORT'] } else { 8000 }
$frontPort = if ($dotenv['FRONTEND_PORT']) { [int]$dotenv['FRONTEND_PORT'] } else { 5173 }
$apiBase = if ($dotenv['VITE_API_BASE_URL']) { $dotenv['VITE_API_BASE_URL'] } else { "http://localhost:$backPort" }
New-Item -ItemType Directory -Path $RunDir -Force | Out-Null

function Test-Http([string]$Url, [int]$TimeoutMs = 1500) {
    try {
        $req = [System.Net.WebRequest]::Create($Url)
        $req.Timeout = $TimeoutMs
        $resp = $req.GetResponse()
        $code = [int]$resp.StatusCode
        $resp.Close()
        return ($code -ge 200 -and $code -lt 500)
    } catch { return $false }
}

function Test-Tcp([string]$HostName, [int]$Port) {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $iar = $client.BeginConnect($HostName, $Port, $null, $null)
        if (-not $iar.AsyncWaitHandle.WaitOne(800)) { return $false }
        $client.EndConnect($iar); return $true
    } catch { return $false } finally { $client.Close() }
}

$backendUrl = "http://127.0.0.1:$backPort"
$frontUrl = "http://127.0.0.1:$frontPort"

# ── Database (only needed for backend) ───────────────────────────────────────
if (-not $FrontendOnly) {
    $dbPort = 5432
    if ($dotenv['DATABASE_URL'] -match '@([^/:]+)(?::(\d+))?/') {
        if ($Matches[2]) { $dbPort = [int]$Matches[2] }
    }
    if (-not (Test-Tcp '127.0.0.1' $dbPort)) {
        Write-Step "PostgreSQL port $dbPort not reachable - starting docker compose service 'db'"
        & docker compose up -d db
        if ($LASTEXITCODE -ne 0) { Fail 'Could not start PostgreSQL container. Start Docker Desktop or local PostgreSQL 16.' }
        for ($i = 0; $i -lt 45; $i++) {
            if (Test-Tcp '127.0.0.1' $dbPort) { break }
            Start-Sleep -Seconds 2
        }
        if (-not (Test-Tcp '127.0.0.1' $dbPort)) { Fail "PostgreSQL did not open port $dbPort." }
    }
}

# ── Backend (uvicorn) ────────────────────────────────────────────────────────
if (-not $FrontendOnly) {
    if (Test-Http "$backendUrl/health") {
        Write-Step "Backend already running at $backendUrl"
    } else {
        Write-Step "Starting backend (uvicorn) on port $backPort"
        $env:DATABASE_URL = $dotenv['DATABASE_URL']
        $outLog = Join-Path $RunDir 'backend.out.log'
        $errLog = Join-Path $RunDir 'backend.err.log'
        $proc = Start-Process -FilePath $VenvPython `
            -ArgumentList @('-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', "$backPort") `
            -WorkingDirectory (Join-Path $Root 'backend') `
            -RedirectStandardOutput $outLog -RedirectStandardError $errLog -PassThru -WindowStyle Hidden
        Set-Content -LiteralPath (Join-Path $RunDir 'backend.pid') -Value $proc.Id -Encoding Ascii
        $ok = $false
        for ($i = 0; $i -lt 60; $i++) {
            if ($proc.HasExited) { break }
            if (Test-Http "$backendUrl/health") { $ok = $true; break }
            Start-Sleep -Milliseconds 500
        }
        if (-not $ok) {
            Write-Host 'Last backend error log lines:' -ForegroundColor Yellow
            if (Test-Path $errLog) { Get-Content $errLog -Tail 15 | ForEach-Object { Write-Host "  $_" } }
            Fail "Backend failed to become healthy. See $errLog"
        }
        Write-Step "Backend healthy (PID $($proc.Id))"
    }
}

# ── Frontend (Vite dev server) ───────────────────────────────────────────────
if (-not $BackendOnly) {
    if (Test-Http $frontUrl) {
        Write-Step "Frontend already running at $frontUrl"
    } else {
        if (-not (Test-Path -LiteralPath (Join-Path $Root 'frontend\node_modules'))) {
            Fail 'frontend/node_modules missing. Run .\scripts\setup.ps1 first.'
        }
        Write-Step "Starting frontend (Vite dev server) on port $frontPort"
        $env:VITE_API_BASE_URL = $apiBase
        $outLog = Join-Path $RunDir 'frontend.out.log'
        $errLog = Join-Path $RunDir 'frontend.err.log'
        $npmCmd = if (Test-Path 'C:\Program Files\nodejs\npm.cmd') { 'C:\Program Files\nodejs\npm.cmd' } else { 'npm.cmd' }
        $proc = Start-Process -FilePath $npmCmd `
            -ArgumentList @('run', 'dev', '--', '--host', '127.0.0.1', '--port', "$frontPort") `
            -WorkingDirectory (Join-Path $Root 'frontend') `
            -RedirectStandardOutput $outLog -RedirectStandardError $errLog -PassThru -WindowStyle Hidden
        Set-Content -LiteralPath (Join-Path $RunDir 'frontend.pid') -Value $proc.Id -Encoding Ascii
        $ok = $false
        for ($i = 0; $i -lt 60; $i++) {
            if (Test-Http $frontUrl) { $ok = $true; break }
            Start-Sleep -Milliseconds 500
        }
        if (-not $ok) {
            Write-Host 'Last frontend error log lines:' -ForegroundColor Yellow
            if (Test-Path $errLog) { Get-Content $errLog -Tail 15 | ForEach-Object { Write-Host "  $_" } }
            Fail "Frontend did not start. See $errLog"
        }
        Write-Step "Frontend ready (PID $($proc.Id))"
    }
}

Write-Host ''
Write-Host 'HASAKI DSS V1.1 is running.' -ForegroundColor Green
Write-Host "  Frontend : http://localhost:$frontPort"
Write-Host "  Backend  : http://localhost:$backPort  (/health, /docs)"
Write-Host "  Logs     : $RunDir\backend.*.log, $RunDir\frontend.*.log"
Write-Host '  Stop     : .\scripts\stop.ps1   (add -IncludeDb to also stop PostgreSQL container; data is preserved)'
