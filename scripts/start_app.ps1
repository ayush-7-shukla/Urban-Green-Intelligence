$ErrorActionPreference = 'Stop'
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$VenvPython = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
$FrontendDir = Join-Path $ProjectRoot 'frontend'
if (-not (Test-Path $VenvPython)) { throw 'Python environment missing. Run .\scripts\setup_windows.ps1 first.' }
if (-not (Test-Path (Join-Path $FrontendDir 'node_modules'))) { throw 'Frontend dependencies missing. Run .\scripts\setup_windows.ps1 first.' }

foreach ($Port in @(8001, 5173)) {
    $Listener = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($Listener) { throw "Port $Port is already in use (PID $($Listener.OwningProcess)). Close that application yourself, then rerun this script. No process was stopped." }
}

$EscapedRoot = $ProjectRoot.Replace("'", "''")
$BackendCommand = "Set-Location -LiteralPath '$EscapedRoot'; & '$VenvPython' -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8001"
$FrontendCommand = "Set-Location -LiteralPath '$EscapedRoot\frontend'; npm run dev"
Start-Process -FilePath 'powershell.exe' -ArgumentList @('-NoExit', '-ExecutionPolicy', 'Bypass', '-Command', $BackendCommand)
Start-Process -FilePath 'powershell.exe' -ArgumentList @('-NoExit', '-ExecutionPolicy', 'Bypass', '-Command', $FrontendCommand)

$Ready = $false
for ($Attempt = 0; $Attempt -lt 40; $Attempt++) {
    Start-Sleep -Milliseconds 750
    try {
        $Response = Invoke-RestMethod -Uri 'http://127.0.0.1:8001/api/v1/ready' -TimeoutSec 2
        if ($Response.status -eq 'success' -and $Response.data.status -eq 'ready') { $Ready = $true; break }
    } catch { }
}
if (-not $Ready) { Write-Warning 'Backend process started, but readiness did not return within 30 seconds. Check the backend PowerShell window and runtime artifacts.' }
Write-Host 'Frontend: http://127.0.0.1:5173'
Write-Host 'Backend readiness: http://127.0.0.1:8001/api/v1/ready'
Write-Host 'Stop each service with Ctrl+C in its own PowerShell window.'
