$ErrorActionPreference = "Stop"

$ServiceDir = Split-Path -Parent $PSScriptRoot
Set-Location $ServiceDir

if (-not (Test-Path ".venv")) {
    python -m venv .venv
}

& ".\.venv\Scripts\python.exe" -m pip install --upgrade pip
& ".\.venv\Scripts\python.exe" -m pip install -r requirements.txt

if (-not (Test-Path "logs")) {
    New-Item -ItemType Directory -Path "logs" | Out-Null
}
if (-not (Test-Path "storage\encrypted_files")) {
    New-Item -ItemType Directory -Path "storage\encrypted_files" -Force | Out-Null
}

Write-Output "FILES_SERVICE_P1 entorno Windows preparado correctamente."
