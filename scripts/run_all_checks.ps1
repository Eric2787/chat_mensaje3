<#
.SYNOPSIS
    Ejecuta todas las verificaciones de politica, calidad, seguridad y pruebas en el repositorio y los 10 servicios.
#>
[CmdletBinding()]
param(
    [Parameter()]
    [string]$PythonExe = "python"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$rootDir = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)

$services = @(
    "GATEWAY_SERVICE_P1",
    "AUTHENTICATION_SERVICE_P1",
    "USER_SERVICE_P1",
    "MESSAGE_SERVICE_P1",
    "FILES_SERVICE_P1",
    "HISTORY_SERVICE_P1",
    "ENCRYPTION_SERVICE_P1",
    "AUDIT_SERVICE_P1",
    "DATABASE_SERVICE_P1",
    "MONITORING_SERVICE_P1",
    "GUI_CLIENT_P1"
)

Write-Host "[1/6] Verificando politica cero-contenedores..." -ForegroundColor Cyan
& $PythonExe (Join-Path $rootDir "scripts\verify_no_containers.py") --root $rootDir
if ($LASTEXITCODE -ne 0) { throw "Fallo la verificacion cero-contenedores." }

Write-Host "[2/6] Ejecutando ruff..." -ForegroundColor Cyan
if (Get-Command ruff -ErrorAction SilentlyContinue) {
    ruff check $rootDir
    if ($LASTEXITCODE -ne 0) { throw "Ruff reporto errores." }
} else {
    Write-Warning "ruff no esta instalado en PATH."
}

Write-Host "[3/6] Ejecutando bandit..." -ForegroundColor Cyan
if (Get-Command bandit -ErrorAction SilentlyContinue) {
    bandit -r $rootDir -c (Join-Path $rootDir "pyproject.toml")
    if ($LASTEXITCODE -ne 0) { throw "Bandit reporto hallazgos." }
} else {
    Write-Warning "bandit no esta instalado en PATH."
}

Write-Host "[4/6] Ejecutando gitleaks..." -ForegroundColor Cyan
if (Get-Command gitleaks -ErrorAction SilentlyContinue) {
    gitleaks detect --source $rootDir --config (Join-Path $rootDir ".gitleaks.toml") --no-git
    if ($LASTEXITCODE -ne 0) { throw "Gitleaks detecto posibles secretos." }
} else {
    Write-Warning "gitleaks no esta instalado en PATH."
}

Write-Host "[5/6] Ejecutando pytest raiz..." -ForegroundColor Cyan
& $PythonExe -m pytest (Join-Path $rootDir "tests")
if ($LASTEXITCODE -ne 0) { throw "Fallaron pruebas raiz." }

Write-Host "[6/6] Ejecutando pytest y pip-audit por servicio..." -ForegroundColor Cyan
foreach ($svc in $services) {
    $svcDir = Join-Path $rootDir $svc
    if (-not (Test-Path $svcDir)) {
        throw "Falta el directorio del servicio: $svc"
    }

    $venvPython = Join-Path $svcDir ".venv\Scripts\python.exe"
    $svcPython = if (Test-Path $venvPython) { $venvPython } else { $PythonExe }

    Write-Host "--- Servicio: $svc ---" -ForegroundColor Yellow
    $testsDir = Join-Path $svcDir "tests"
    if (Test-Path $testsDir) {
        & $svcPython -m pytest $testsDir
        if ($LASTEXITCODE -ne 0) { throw "Fallaron pruebas de $svc" }
    }

    $reqFile = Join-Path $svcDir "requirements.txt"
    if ((Test-Path $reqFile) -and (Get-Command pip-audit -ErrorAction SilentlyContinue)) {
        pip-audit -r $reqFile
        if ($LASTEXITCODE -ne 0) { throw "pip-audit detecto vulnerabilidades en $svc" }
    }
}

Write-Host "[+] Todas las verificaciones completadas con exito." -ForegroundColor Green
