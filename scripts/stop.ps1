#requires -Version 5.1
<#
HASAKI DSS V1.1 - stop background backend/frontend started by scripts/start.ps1.
- Only stops processes recorded in .run/*.pid (process tree) - never kills unrelated processes.
- With -IncludeDb: also stops the PostgreSQL container (docker compose stop db); NEVER removes the volume.
#>
[CmdletBinding()]
param(
    [switch]$IncludeDb
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $Root
$RunDir = Join-Path $Root '.run'

function Stop-FromPidFile([string]$Name) {
    $pidFile = Join-Path $RunDir "$Name.pid"
    if (-not (Test-Path -LiteralPath $pidFile)) {
        Write-Host "==> $Name : no PID file (not started by scripts/start.ps1)"
        return
    }
    $procId = (Get-Content -LiteralPath $pidFile -ErrorAction SilentlyContinue | Select-Object -First 1)
    if ($procId -and ($procId -match '^\d+$')) {
        $proc = Get-Process -Id ([int]$procId) -ErrorAction SilentlyContinue
        if ($proc) {
            & taskkill /PID ([int]$procId) /T /F 2>&1 | Out-Null
            Write-Host "==> $Name : stopped process tree $procId"
        } else {
            Write-Host "==> $Name : process $procId was not running (stale PID file removed)"
        }
    }
    Remove-Item -LiteralPath $pidFile -Force -ErrorAction SilentlyContinue
}

Stop-FromPidFile 'frontend'
Stop-FromPidFile 'backend'

if ($IncludeDb) {
    Write-Host '==> Stopping PostgreSQL container (data volume hasaki_dss_pgdata is preserved)...'
    & docker compose stop db
    if ($LASTEXITCODE -ne 0) { Write-Warning 'docker compose stop db failed (Docker may not be running).' }
} else {
    Write-Host '==> PostgreSQL container left running (use -IncludeDb to stop it; volumes are never deleted).'
}

Write-Host 'HASAKI DSS V1.1 stopped.' -ForegroundColor Green
