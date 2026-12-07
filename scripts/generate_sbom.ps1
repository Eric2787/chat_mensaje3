<#
.SYNOPSIS
    Genera SBOM en formato CycloneDX JSON por cada uno de los 10 servicios de chat_distribuido_p1.
#>
[CmdletBinding()]
param(
    [Parameter()]
    [string]$PythonExe = "python"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$rootDir = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$outDir = Join-Path $rootDir "sbom"

if (-not (Test-Path $outDir)) {
    New-Item -Path $outDir -ItemType Directory -Force | Out-Null
}

$services = @(
    "GATEWAY_SERVICE_P1",
    "AUTHENTICATION_SERVICE_P1",
    "USER_SERVICE_P1",
    "MESSAGE_SERVICE_P1",
    "HISTORY_SERVICE_P1",
    "ENCRYPTION_SERVICE_P1",
    "AUDIT_SERVICE_P1",
    "DATABASE_SERVICE_P1",
    "MONITORING_SERVICE_P1",
    "GUI_CLIENT_P1"
)

foreach ($svc in $services) {
    $svcDir = Join-Path $rootDir $svc
    $reqFile = Join-Path $svcDir "requirements.txt"
    $outFile = Join-Path $outDir "$svc.cyclonedx.json"

    if (-not (Test-Path $svcDir)) {
        Write-Warning "Directorio no encontrado: $svcDir"
        continue
    }

    $venvPython = Join-Path $svcDir ".venv\Scripts\python.exe"
    $svcPython = if (Test-Path $venvPython) { $venvPython } else { $PythonExe }

    if (Test-Path $reqFile) {
        & $svcPython -m cyclonedx_py requirements $reqFile --output-format JSON -o $outFile
    } else {
        & $svcPython -m cyclonedx_py environment --output-format JSON -o $outFile
    }

    if ($LASTEXITCODE -ne 0) {
        throw "Error generando SBOM CycloneDX para $svc"
    }
    Write-Host "[+] SBOM CycloneDX generado: $outFile" -ForegroundColor Green
}
