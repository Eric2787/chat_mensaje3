#Requires -RunAsAdministrator
<#
.SYNOPSIS
    Instala Grafana OSS de forma nativa en Windows (sin contenedores) con provisioning y dashboards.
#>
[CmdletBinding()]
param(
    [Parameter()]
    [string]$Version = "11.3.0",

    [Parameter()]
    [string]$InstallDir = "C:\opt\grafana",

    [Parameter()]
    [string]$NssmPath = "C:\Program Files\nssm\nssm.exe"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$zipName = "grafana-$Version.windows-amd64.zip"
$url = "https://dl.grafana.com/oss/release/$zipName"
$tempZip = Join-Path $env:TEMP $zipName
$extractDir = Join-Path $env:TEMP "grafana-extract"

if (-not (Test-Path $InstallDir)) {
    New-Item -Path $InstallDir -ItemType Directory -Force | Out-Null
}

Write-Host "[*] Descargando Grafana v$Version..." -ForegroundColor Cyan
Invoke-WebRequest -Uri $url -OutFile $tempZip -UseBasicParsing

if (Test-Path $extractDir) { Remove-Item -Path $extractDir -Recurse -Force }
Expand-Archive -Path $tempZip -DestinationPath $extractDir -Force

$inner = Get-ChildItem -Path $extractDir -Directory | Select-Object -First 1
Copy-Item -Path (Join-Path $inner.FullName "*") -Destination $InstallDir -Recurse -Force

$provDsDir = Join-Path $InstallDir "conf\provisioning\datasources"
$provDbDir = Join-Path $InstallDir "conf\provisioning\dashboards"
$jsonDir = Join-Path $provDbDir "json"
foreach ($d in @($provDsDir, $provDbDir, $jsonDir)) {
    if (-not (Test-Path $d)) { New-Item -Path $d -ItemType Directory -Force | Out-Null }
}

Copy-Item -Path (Join-Path $scriptDir "provisioning\datasources\prometheus.yaml") -Destination (Join-Path $provDsDir "prometheus.yaml") -Force
$providerYaml = (Get-Content -Path (Join-Path $scriptDir "provisioning\dashboards\provider.yaml") -Raw).Replace("/etc/grafana/provisioning/dashboards/json", $jsonDir.Replace("\", "/"))
Set-Content -Path (Join-Path $provDbDir "provider.yaml") -Value $providerYaml -Encoding UTF8
Copy-Item -Path (Join-Path $scriptDir "dashboards\*.json") -Destination $jsonDir -Force

if (Test-Path $NssmPath) {
    $svcName = "Grafana-ChatDistribuidoP1"
    $existing = Get-Service -Name $svcName -ErrorAction SilentlyContinue
    if ($null -ne $existing) {
        if ($existing.Status -ne "Stopped") { Stop-Service -Name $svcName -Force }
        & $NssmPath remove $svcName confirm | Out-Null
    }
    $exe = Join-Path $InstallDir "bin\grafana-server.exe"
    $args = "--homepath `"$InstallDir`" --config `"$InstallDir\conf\defaults.ini`""
    & $NssmPath install $svcName $exe $args | Out-Null
    & $NssmPath set $svcName AppDirectory $InstallDir | Out-Null
    & $NssmPath set $svcName Start SERVICE_AUTO_START | Out-Null
    Start-Service -Name $svcName
    Write-Host "[+] Grafana instalado y ejecutandose como servicio '$svcName'." -ForegroundColor Green
} else {
    Write-Warning "NSSM no encontrado en '$NssmPath'. Grafana instalado en '$InstallDir'."
}

Remove-Item -Path $tempZip, $extractDir -Recurse -Force -ErrorAction SilentlyContinue
