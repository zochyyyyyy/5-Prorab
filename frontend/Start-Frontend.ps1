param([ValidateRange(1024,65535)][int]$Port = 5173)
$ErrorActionPreference = 'Stop'
$viteScript = Join-Path $PSScriptRoot 'node_modules\vite\bin\vite.js'
if (-not (Test-Path -LiteralPath $viteScript)) { throw 'Run npm ci in frontend first.' }
$nodePath = (Get-Command node -ErrorAction Stop).Source
$address = "http://127.0.0.1:$Port/"
try {
    $response = Invoke-WebRequest -Uri $address -TimeoutSec 2 -UseBasicParsing
    if ($response.StatusCode -eq 200 -and $response.Content -match '<title>EasySchool') { Write-Host "EasySchool already running: $address"; exit 0 }
} catch { }
$runtime = Join-Path $PSScriptRoot 'node_modules\.tmp'
New-Item -ItemType Directory -Force -Path $runtime | Out-Null
$process = Start-Process -FilePath $nodePath -ArgumentList @($viteScript,'--host','127.0.0.1','--port',"$Port",'--strictPort') -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru -RedirectStandardError (Join-Path $runtime 'radar-error.log') -RedirectStandardOutput (Join-Path $runtime 'radar-output.log')
Set-Content -LiteralPath (Join-Path $runtime 'radar.pid') -Value $process.Id
for ($attempt = 0; $attempt -lt 20; $attempt++) {
    try {
        $response = Invoke-WebRequest -Uri $address -TimeoutSec 2 -UseBasicParsing
        if ($response.StatusCode -eq 200 -and $response.Content -match '<title>EasySchool') { Write-Host "EasySchool ready: $address"; exit 0 }
    } catch { }
    if ($process.HasExited) { throw "Frontend exited. Inspect $runtime\radar-error.log" }
    Start-Sleep -Milliseconds 300
}
throw "Frontend did not become ready. Inspect $runtime\radar-error.log"
