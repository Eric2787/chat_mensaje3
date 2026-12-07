$ErrorActionPreference = "Stop"
$ServiceDir = Split-Path -Parent $PSScriptRoot
$PidFile = Join-Path $ServiceDir "logs\service.pid"
if (Test-Path $PidFile) {
    $ServicePid = [int](Get-Content $PidFile)
    Stop-Process -Id $ServicePid -ErrorAction SilentlyContinue
    Remove-Item $PidFile -Force
    Write-Host "GATEWAY_SERVICE_P1 detenido (PID $ServicePid)."
}
