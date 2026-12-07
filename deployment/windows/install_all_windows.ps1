#Requires -RunAsAdministrator
<#
.SYNOPSIS
    Instala y registra los 9 servicios HTTP/WS de chat_distribuido_p1 en Windows Server / Windows 11.
.DESCRIPTION
    Permite elegir el modo NSSM (por defecto) o TaskScheduler, configura Event Log y solicita
    de forma segura las credenciales de la cuenta de servicio dedicada sin hardcodear secretos.
#>
[CmdletBinding()]
param(
    [Parameter()]
    [ValidateSet("NSSM", "TaskScheduler")]
    [string]$Mode = "NSSM",

    [Parameter()]
    [string]$InstallRoot = "C:\opt\chat-distribuido",

    [Parameter()]
    [string]$EnvRoot = "C:\ProgramData\chat-distribuido\env",

    [Parameter()]
    [string]$LogRoot = "C:\ProgramData\chat-distribuido\logs",

    [Parameter()]
    [string]$ServiceAccount = ".\chat-svc",

    [Parameter()]
    [string]$NssmPath = "C:\Program Files\nssm\nssm.exe",

    [Parameter()]
    [switch]$CreateAccount
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path

if ($CreateAccount) {
    & (Join-Path $scriptDir "create_service_account.ps1") `
        -AccountName ($ServiceAccount.Split("\")[-1]) `
        -LogRoot $LogRoot `
        -InstallRoot $InstallRoot
}

& (Join-Path $scriptDir "windows_eventlog_setup.ps1")

$securePwd = Read-Host -Prompt "Ingrese la contrasena de la cuenta '$ServiceAccount' para registrar los servicios" -AsSecureString
$credential = New-Object System.Management.Automation.PSCredential($ServiceAccount, $securePwd)

$services = @(
    @{ Dir = "DATABASE_SERVICE_P1";       Name = "ChatDistribuido-DatabaseP1" },
    @{ Dir = "ENCRYPTION_SERVICE_P1";     Name = "ChatDistribuido-EncryptionP1" },
    @{ Dir = "AUDIT_SERVICE_P1";          Name = "ChatDistribuido-AuditP1" },
    @{ Dir = "AUTHENTICATION_SERVICE_P1"; Name = "ChatDistribuido-AuthenticationP1" },
    @{ Dir = "USER_SERVICE_P1";           Name = "ChatDistribuido-UserP1" },
    @{ Dir = "MESSAGE_SERVICE_P1";        Name = "ChatDistribuido-MessageP1" },
    @{ Dir = "FILES_SERVICE_P1";          Name = "ChatDistribuido-FilesP1" },
    @{ Dir = "HISTORY_SERVICE_P1";        Name = "ChatDistribuido-HistoryP1" },
    @{ Dir = "GATEWAY_SERVICE_P1";        Name = "ChatDistribuido-GatewayP1" },
    @{ Dir = "MONITORING_SERVICE_P1";     Name = "ChatDistribuido-MonitoringP1" }
)

foreach ($svc in $services) {
    if ($Mode -eq "NSSM") {
        & (Join-Path $scriptDir "register_nssm_service.ps1") `
            -ServiceDirName $svc.Dir `
            -ServiceName $svc.Name `
            -InstallRoot $InstallRoot `
            -EnvRoot $EnvRoot `
            -LogRoot $LogRoot `
            -NssmPath $NssmPath `
            -Credential $credential
    } else {
        & (Join-Path $scriptDir "register_scheduled_task.ps1") `
            -ServiceDirName $svc.Dir `
            -TaskName $svc.Name `
            -InstallRoot $InstallRoot `
            -LogRoot $LogRoot `
            -Credential $credential
    }
}

Write-Host "[+] Todos los servicios han sido registrados en modo $Mode." -ForegroundColor Green
