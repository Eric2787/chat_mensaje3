$ErrorActionPreference = "Stop"

$ServiceDir = Split-Path -Parent $PSScriptRoot
Set-Location $ServiceDir

$PythonExe = Join-Path $ServiceDir ".venv\Scripts\python.exe"
if (-not (Test-Path $PythonExe)) {
    $PythonExe = "python"
}

& $PythonExe "scripts\validate_environment.py"
$Proc = Start-Process -FilePath $PythonExe -ArgumentList "run.py" -WorkingDirectory $ServiceDir -PassThru
$PidPath = Join-Path $ServiceDir "logs\history_service_p1.pid"
Set-Content -Path $PidPath -Value $Proc.Id -Encoding ASCII
Write-Output "HISTORY_SERVICE_P1 iniciado con PID $($Proc.Id)."
