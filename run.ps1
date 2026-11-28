# Start the whole EasySchool demo locally WITHOUT Docker (Windows PowerShell 5.1+).
# Opens three windows: simulator :8100, backend :8000, frontend :5173.
# Usage:  powershell -ExecutionPolicy Bypass -File .\run.ps1
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot

if (-not (Test-Path (Join-Path $root '.env'))) {
    Copy-Item (Join-Path $root '.env.example') (Join-Path $root '.env')
    Write-Host 'Created .env from .env.example - put your own PERUN_API_KEY into it.'
}

function Initialize-Venv([string]$dir) {
    $py = Join-Path $dir '.venv\Scripts\python.exe'
    if (-not (Test-Path $py)) {
        python -m venv (Join-Path $dir '.venv')
        if ($LASTEXITCODE -ne 0) { throw "Could not create venv in $dir" }
    }
    & $py -m pip install -q -r (Join-Path $dir 'requirements.txt')
    if ($LASTEXITCODE -ne 0) { throw "pip install failed in $dir" }
    return $py
}

function Start-EasySchoolWindow([string]$title, [string]$dir, [string]$command) {
    Start-Process powershell -WorkingDirectory $dir -ArgumentList @(
        '-NoExit', '-Command', "`$Host.UI.RawUI.WindowTitle = '$title'; $command")
}

$simPy = Initialize-Venv (Join-Path $root 'simulator')
$backPy = Initialize-Venv (Join-Path $root 'backend')

$frontend = Join-Path $root 'frontend'
if (-not (Test-Path (Join-Path $frontend 'node_modules'))) {
    Push-Location $frontend
    npm.cmd install
    if ($LASTEXITCODE -ne 0) { Pop-Location; throw 'npm install failed' }
    Pop-Location
}

Start-EasySchoolWindow 'EasySchool simulator :8100' (Join-Path $root 'simulator') "& '$simPy' -m uvicorn app.main:app --port 8100 --reload --env-file '$root\.env'"
Start-EasySchoolWindow 'EasySchool backend :8000' (Join-Path $root 'backend') "& '$backPy' -m uvicorn app.main:app --port 8000 --reload --env-file '$root\.env'"
Start-EasySchoolWindow 'EasySchool frontend :5173' $frontend 'npm.cmd run dev'

Write-Host ''
Write-Host 'EasySchool is starting:'
Write-Host '  App        http://localhost:5173'
Write-Host '  API        http://localhost:8000/api/health'
Write-Host '  Simulator  http://localhost:8100/admin/  (SIMULATION control panel)'
