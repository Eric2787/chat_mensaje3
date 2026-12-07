$ErrorActionPreference = "Stop"
$ServiceDir = Split-Path -Parent $PSScriptRoot
Set-Location $ServiceDir

if (Get-Command py -ErrorAction SilentlyContinue) {
    py -3.14 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 14) else 1)"
    if ($LASTEXITCODE -ne 0) { throw "Se requiere Python 3.14." }
    py -3.14 -m venv .venv
} else {
    python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 14) else 1)"
    if ($LASTEXITCODE -ne 0) { throw "Se requiere Python 3.14 o superior." }
    python -m venv .venv
}

$VenvPy = Join-Path $ServiceDir ".venv\Scripts\python.exe"
& $VenvPy -m pip install --upgrade pip setuptools wheel
& $VenvPy -m pip install -r requirements.txt
New-Item -ItemType Directory -Force -Path "$ServiceDir\logs", "$ServiceDir\certs" | Out-Null
Write-Host "Entorno configurado para MONITORING_SERVICE_P1."
