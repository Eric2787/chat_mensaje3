#Requires -RunAsAdministrator
<#
.SYNOPSIS
    Registra el registro de eventos personalizado y las fuentes de los microservicios en Windows Event Log.
#>
[CmdletBinding()]
param(
    [Parameter()]
    [string]$LogName = "ChatDistribuidoP1"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$sources = @(
    "ChatDistribuido-GatewayP1",
    "ChatDistribuido-AuthenticationP1",
    "ChatDistribuido-UserP1",
    "ChatDistribuido-MessageP1",
    "ChatDistribuido-HistoryP1",
    "ChatDistribuido-EncryptionP1",
    "ChatDistribuido-AuditP1",
    "ChatDistribuido-DatabaseP1",
    "ChatDistribuido-MonitoringP1"
)

foreach ($source in $sources) {
    if (-not [System.Diagnostics.EventLog]::SourceExists($source)) {
        New-EventLog -LogName $LogName -Source $source
        Write-Host "[+] Fuente de Event Log registrada: $LogName / $source" -ForegroundColor Green
    } else {
        Write-Host "[*] Fuente ya registrada: $source" -ForegroundColor Cyan
    }
}

Limit-EventLog -LogName $LogName -MaximumSize 64MB -OverflowAction OverwriteAsNeeded
Write-Host "[+] Windows Event Log '$LogName' configurado (64MB max, OverwriteAsNeeded)." -ForegroundColor Green
