$ErrorActionPreference = "Stop"
$ServiceDir = Split-Path -Parent $PSScriptRoot
Set-Location $ServiceDir

python -m venv .venv
& "$ServiceDir\.venv\Scripts\python.exe" -m pip install --upgrade pip
& "$ServiceDir\.venv\Scripts\pip.exe" install -r requirements.txt
New-Item -ItemType Directory -Force -Path "$ServiceDir\logs", "$ServiceDir\certs" | Out-Null
Write-Host "Entorno configurado para ENCRYPTION_SERVICE_P1."
