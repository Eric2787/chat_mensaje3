#Requires -RunAsAdministrator
<#
.SYNOPSIS
    Instala Prometheus de forma nativa en Windows (sin contenedores) y lo registra con NSSM.
#>
[CmdletBinding()]
param(
    [Parameter()]
    [string]$Version = "2.55.1",

    [Parameter()]
    [string]$InstallDir = "C:\opt\prometheus",

    [Parameter()]
    [string]$DataDir = "C:\ProgramData\prometheus\data",

    [Parameter()]
    [string]$LogDir = "C:\ProgramData\prometheus\logs",

    [Parameter()]
    [string]$NssmPath = "C:\Program Files\nssm\nssm.exe",

    [Parameter()]
    [string]$ListenAddress = "192.168.10.18:9091"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$zipName = "prometheus-$Version.windows-amd64.zip"
$url = "https://github.com/prometheus/prometheus/releases/download/v$Version/$zipName"
$tempZip = Join-Path $env:TEMP $zipName
$extractDir = Join-Path $env:TEMP "prometheus-extract"

foreach ($dir in @($InstallDir, $DataDir, $LogDir)) {
    if (-not (Test-Path $dir)) {
        New-Item -Path $dir -ItemType Directory -Force | Out-Null
    }
}

Write-Host "[*] Descargando Prometheus v$Version..." -ForegroundColor Cyan
Invoke-WebRequest -Uri $url -OutFile $tempZip -UseBasicParsing

if (Test-Path $extractDir) { Remove-Item -Path $extractDir -Recurse -Force }
Expand-Archive -Path $tempZip -DestinationPath $extractDir -Force

$inner = Join-Path $extractDir "prometheus-$Version.windows-amd64"
Copy-Item -Path (Join-Path $inner "*") -Destination $InstallDir -Recurse -Force

# Adaptar ruta de alerts.yml para Windows
$promConfig = (Get-Content -Path (Join-Path $scriptDir "prometheus.yml") -Raw).Replace("/etc/prometheus/alerts.yml", ($InstallDir + "\alerts.yml"))
Set-Content -Path (Join-Path $InstallDir "prometheus.yml") -Value $promConfig -Encoding UTF8
Copy-Item -Path (Join-Path $scriptDir "alerts.yml") -Destination (Join-Path $InstallDir "alerts.yml") -Force

& (Join-Path $InstallDir "promtool.exe") check config (Join-Path $InstallDir "prometheus.yml")
& (Join-Path $InstallDir "promtool.exe") check rules (Join-Path $InstallDir "alerts.yml")

if (Test-Path $NssmPath) {
    $svcName = "Prometheus-ChatDistribuidoP1"
    $existing = Get-Service -Name $svcName -ErrorAction SilentlyContinue
    if ($null -ne $existing) {
        if ($existing.Status -ne "Stopped") { Stop-Service -Name $svcName -Force }
        & $NssmPath remove $svcName confirm | Out-Null
    }
    $args = "--config.file=`"$InstallDir\prometheus.yml`" --storage.tsdb.path=`"$DataDir`" --web.listen-address=$ListenAddress --web.enable-lifecycle"
    & $NssmPath install $svcName (Join-Path $InstallDir "prometheus.exe") $args | Out-Null
    & $NssmPath set $svcName AppDirectory $InstallDir | Out-Null
    & $NssmPath set $svcName AppStdout (Join-Path $LogDir "prometheus.stdout.log") | Out-Null
    & $NssmPath set $svcName AppStderr (Join-Path $LogDir "prometheus.stderr.log") | Out-Null
    & $NssmPath set $svcName Start SERVICE_AUTO_START | Out-Null
    Start-Service -Name $svcName
    Write-Host "[+] Prometheus instalado y ejecutandose como servicio '$svcName'." -ForegroundColor Green
} else {
    Write-Warning "NSSM no encontrado en '$NssmPath'. Binarios instalados en '$InstallDir'."
}

Remove-Item -Path $tempZip, $extractDir -Recurse -Force -ErrorAction SilentlyContinue
