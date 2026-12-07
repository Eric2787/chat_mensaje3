$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ServiceDir = Split-Path -Parent $ScriptDir
Set-Location $ServiceDir

$PidFile = Join-Path $ServiceDir "logs\authentication_service.pid"
if (Test-Path $PidFile) {
    $ExistingPid = [int](Get-Content $PidFile -Raw)
    $Proc = Get-Process -Id $ExistingPid -ErrorAction SilentlyContinue
    if ($Proc) {
        Write-Host "AUTHENTICATION_SERVICE_P1 ya esta en ejecucion (PID $ExistingPid)."
        exit 0
    }
}

$VenvPython = Join-Path $ServiceDir ".venv\Scripts\python.exe"
& $VenvPython "scripts\validate_environment.py"
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

$Process = Start-Process -FilePath $VenvPython `
    -ArgumentList "run.py" `
    -WorkingDirectory $ServiceDir `
    -RedirectStandardOutput (Join-Path $ServiceDir "logs\stdout.log") `
    -RedirectStandardError (Join-Path $ServiceDir "logs\stderr.log") `
    -PassThru

$Process.Id | Out-File -FilePath $PidFile -Encoding ascii
Write-Host "AUTHENTICATION_SERVICE_P1 iniciado con PID $($Process.Id)."
