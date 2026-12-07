$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ServiceDir = Split-Path -Parent $ScriptDir
$PidFile = Join-Path $ServiceDir "logs\authentication_service.pid"

if (-not (Test-Path $PidFile)) {
    Write-Host "No se encontro archivo PID; el servicio no esta en ejecucion."
    exit 0
}

$TargetPid = [int](Get-Content $PidFile -Raw)
$Proc = Get-Process -Id $TargetPid -ErrorAction SilentlyContinue
if ($Proc) {
    Stop-Process -Id $TargetPid -Force
    Write-Host "AUTHENTICATION_SERVICE_P1 detenido (PID $TargetPid)."
}
Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
