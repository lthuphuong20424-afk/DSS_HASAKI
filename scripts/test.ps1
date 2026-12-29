#requires -Version 5.1
<#
HASAKI DSS V1.1 - run the real regression suite and report PASS/FAIL honestly.
Steps: pytest (against dedicated hasaki_dss_test enforced by conftest.py), frontend lint, frontend build,
       model parity (verify_inference.py). Optional -WithE2E runs the Chrome CDP UI smoke test.
Never writes to the operational DB `hasaki_dss` (tests are hard-guarded to `hasaki_dss_test`).
#>
[CmdletBinding()]
param(
    [switch]$SkipFrontend,
    [switch]$SkipParity,
    [switch]$WithE2E
)

$ErrorActionPreference = 'Continue'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $Root
$VenvPython = Join-Path $Root '.venv\Scripts\python.exe'

if (-not (Test-Path -LiteralPath $VenvPython)) {
    Write-Host 'ERROR: .venv not found. Run .\scripts\setup.ps1 first.' -ForegroundColor Red
    exit 2
}

$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONIOENCODING = 'utf-8'
$results = New-Object System.Collections.ArrayList

function Invoke-Step([string]$Name, [scriptblock]$Body) {
    Write-Host ''
    Write-Host "==> $Name" -ForegroundColor Cyan
    $started = Get-Date
    & $Body
    $code = $LASTEXITCODE
    if ($null -eq $code) { $code = 0 }
    $elapsed = [math]::Round(((Get-Date) - $started).TotalSeconds, 2)
    $status = if ($code -eq 0) { 'PASS' } else { 'FAIL' }
    [void]$results.Add([pscustomobject]@{ Step = $Name; Status = $status; ExitCode = $code; Seconds = $elapsed })
    Write-Host "==> $Name : $status (exit $code, ${elapsed}s)" -ForegroundColor $(if ($code -eq 0) { 'Green' } else { 'Red' })
}

# ── 1) Backend pytest (dedicated test DB) ────────────────────────────────────
Invoke-Step 'Backend pytest (hasaki_dss_test)' {
    Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
    & $VenvPython -m pytest backend\tests -p no:cacheprovider -q
}

# ── 2) Frontend lint + build ─────────────────────────────────────────────────
if (-not $SkipFrontend) {
    if (-not (Test-Path -LiteralPath (Join-Path $Root 'frontend\node_modules'))) {
        Write-Host 'ERROR: frontend/node_modules missing. Run .\scripts\setup.ps1 first.' -ForegroundColor Red
        exit 2
    }
    Push-Location (Join-Path $Root 'frontend')
    try {
        Invoke-Step 'Frontend lint (npm run lint)' { & npm run lint }
        Invoke-Step 'Frontend production build (npm run build)' { & npm run build }
    } finally { Pop-Location }
}

# ── 3) Model parity (portable, frozen artifacts) ─────────────────────────────
if (-not $SkipParity) {
    Invoke-Step 'Model parity (verify_inference.py)' {
        $env:PYTHONWARNINGS = 'ignore'
        & $VenvPython verify_inference.py
    }
}

# ── 4) Optional browser E2E (Chrome headless CDP) ────────────────────────────
if ($WithE2E) {
    Invoke-Step 'Browser E2E (scripts/e2e_ui_smoke.py, Chrome CDP)' {
        & $VenvPython scripts\e2e_ui_smoke.py
    }
}

# ── Summary ──────────────────────────────────────────────────────────────────
Write-Host ''
Write-Host '================ TEST SUMMARY ================' -ForegroundColor Cyan
$results | Format-Table -AutoSize | Out-String | Write-Host
$failed = @($results | Where-Object { $_.Status -ne 'PASS' })
if ($failed.Count -gt 0) {
    Write-Host "RESULT: FAIL ($($failed.Count) step(s) failed)" -ForegroundColor Red
    exit 1
}
Write-Host 'RESULT: PASS (all steps passed)' -ForegroundColor Green
exit 0
