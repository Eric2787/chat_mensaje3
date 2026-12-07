$ErrorActionPreference = "Stop"
$ServiceDir = Split-Path -Parent $PSScriptRoot
$PidFile = Join-Path $ServiceDir "logs\database_service.pid"

if (Test-Path $PidFile) {
    $pidValue = (Get-Content $PidFile -Raw).Trim()
    if ($pidValue) {
        Stop-Process -Id ([int]$pidValue) -Force -ErrorAction SilentlyContinue
    }
    Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
    Write-Host "DATABASE_SERVICE_P1 detenido."
} else {
    Write-Host "No se encontro archivo PID para DATABASE_SERVICE_P1."
}
