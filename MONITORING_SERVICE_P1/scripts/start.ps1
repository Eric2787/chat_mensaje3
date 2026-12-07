# Arranque local de MONITORING_SERVICE_P1 en Windows PowerShell
$ErrorActionPreference = "Stop"
if (Test-Path ".venv\Scripts\Activate.ps1") {
    . .\.venv\Scripts\Activate.ps1
}
python run.py
