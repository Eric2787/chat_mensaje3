$ErrorActionPreference = "Stop"
$ServiceDir = Split-Path -Parent $PSScriptRoot
Set-Location $ServiceDir
New-Item -ItemType Directory -Force -Path "$ServiceDir\logs" | Out-Null
$VenvPy = Join-Path $ServiceDir ".venv\Scripts\python.exe"
& $VenvPy scripts\validate_environment.py
& $VenvPy run.py
