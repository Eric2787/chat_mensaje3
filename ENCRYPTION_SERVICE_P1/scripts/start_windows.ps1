$ErrorActionPreference = "Stop"
$ServiceDir = Split-Path -Parent $PSScriptRoot
$PidFile = Join-Path $ServiceDir "logs\encryption_service.pid"
$PythonExe = Join-Path $ServiceDir ".venv\Scripts\python.exe"
if (-not (Test-Path $PythonExe)) {
    $PythonExe = "python"
}

Set-Location $ServiceDir
& $PythonExe "scripts\validate_environment.py"
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

$proc = Start-Process -FilePath $PythonExe -ArgumentList "run.py" -WorkingDirectory $ServiceDir -PassThru -WindowStyle Hidden
$proc.Id | Out-File -FilePath $PidFile -Encoding ascii
Write-Host "ENCRYPTION_SERVICE_P1 iniciado con PID $($proc.Id)."
