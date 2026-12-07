$ErrorActionPreference = "Stop"

$ServiceDir = Split-Path -Parent $PSScriptRoot
$PidPath = Join-Path $ServiceDir "logs\history_service_p1.pid"

if (-not (Test-Path $PidPath)) {
    Write-Output "No se encontro archivo PID en $PidPath."
    exit 0
}

$TargetPid = (Get-Content -Path $PidPath -Raw).Trim()
if ($TargetPid) {
    Stop-Process -Id ([int]$TargetPid) -Force -ErrorAction SilentlyContinue
}
Remove-Item -Path $PidPath -Force -ErrorAction SilentlyContinue
Write-Output "HISTORY_SERVICE_P1 detenido."
