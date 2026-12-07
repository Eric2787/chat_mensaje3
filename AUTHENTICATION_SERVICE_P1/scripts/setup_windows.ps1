$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ServiceDir = Split-Path -Parent $ScriptDir
Set-Location $ServiceDir

$PythonExe = if ($env:PYTHON_EXE) { $env:PYTHON_EXE } else { "python" }

& $PythonExe -m venv .venv
$VenvPython = Join-Path $ServiceDir ".venv\Scripts\python.exe"
& $VenvPython -m pip install --upgrade pip
& $VenvPython -m pip install -r requirements.txt

New-Item -ItemType Directory -Force -Path "logs" | Out-Null
New-Item -ItemType Directory -Force -Path "certs" | Out-Null

if (-not (Test-Path ".env") -and (Test-Path ".env.example")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Se creo .env desde .env.example; actualice secretos y rutas de certificados."
}

Write-Host "Setup completado para AUTHENTICATION_SERVICE_P1."
