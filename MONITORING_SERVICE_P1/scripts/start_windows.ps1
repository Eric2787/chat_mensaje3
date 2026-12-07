$ErrorActionPreference = "Stop"
$ServiceDir = Split-Path -Parent $PSScriptRoot
Set-Location $ServiceDir
New-Item -ItemType Directory -Force -Path "$ServiceDir\logs" | Out-Null
$VenvPy = Join-Path $ServiceDir ".venv\Scripts\python.exe"
& $VenvPy scripts\validate_environment.py
$Proc = Start-Process -FilePath $VenvPy -ArgumentList "run.py" -WorkingDirectory $ServiceDir -PassThru -WindowStyle Hidden
$Proc.Id | Set-Content -Path "$ServiceDir\logs\service.pid"
Write-Host "MONITORING_SERVICE_P1 iniciado (PID $($Proc.Id))."
