#Requires -RunAsAdministrator
<#
.SYNOPSIS
    Aplica reglas de Windows Defender Firewall con principio de minimo privilegio para chat_distribuido_p1.
.DESCRIPTION
    Configura reglas entrantes estrictas segun el rol del nodo Windows 11 / Windows Server.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("gateway", "authentication", "user", "message", "history", "encryption", "audit", "database", "monitoring", "oracle", "client")]
    [string]$Role,

    [Parameter()]
    [string]$ClientSubnet = "192.168.10.0/24",

    [Parameter()]
    [string]$AdminSubnet = "192.168.10.0/24"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$ruleGroup = "ChatDistribuidoP1"

# Limpiar reglas previas del proyecto
Get-NetFirewallRule -DisplayGroup $ruleGroup -ErrorAction SilentlyContinue | Remove-NetFirewallRule

function Add-ChatInboundRule {
    param(
        [string]$Name,
        [int]$Port,
        [string[]]$RemoteAddresses
    )
    New-NetFirewallRule -DisplayName $Name `
        -DisplayGroup $ruleGroup `
        -Direction Inbound `
        -Action Allow `
        -Protocol TCP `
        -LocalPort $Port `
        -RemoteAddress $RemoteAddresses `
        -Profile Any | Out-Null
    Write-Host "[+] Regla inbound agregada: $Name (TCP/$Port <- $($RemoteAddresses -join ','))" -ForegroundColor Green
}

switch ($Role) {
    "client" {
        # El cliente GUI solo necesita trafico saliente hacia Gateway 192.168.10.10:8000
        New-NetFirewallRule -DisplayName "ChatP1-Client-Allow-Gateway-Out" `
            -DisplayGroup $ruleGroup `
            -Direction Outbound `
            -Action Allow `
            -Protocol TCP `
            -RemoteAddress "192.168.10.10" `
            -RemotePort 8000 `
            -Profile Any | Out-Null
        Write-Host "[+] Regla saliente del cliente GUI hacia 192.168.10.10:8000 creada." -ForegroundColor Green
    }
    "gateway" {
        Add-ChatInboundRule -Name "ChatP1-Gateway-Client" -Port 8000 -RemoteAddresses @($ClientSubnet, "192.168.10.18")
    }
    "authentication" {
        Add-ChatInboundRule -Name "ChatP1-Auth-Internal" -Port 8001 -RemoteAddresses @("192.168.10.10", "192.168.10.12", "192.168.10.13", "192.168.10.14", "192.168.10.18")
    }
    "user" {
        Add-ChatInboundRule -Name "ChatP1-User-Internal" -Port 8002 -RemoteAddresses @("192.168.10.10", "192.168.10.13", "192.168.10.14", "192.168.10.18")
    }
    "message" {
        Add-ChatInboundRule -Name "ChatP1-Message-Internal" -Port 8003 -RemoteAddresses @("192.168.10.10", "192.168.10.18")
    }
    "history" {
        Add-ChatInboundRule -Name "ChatP1-History-Internal" -Port 8004 -RemoteAddresses @("192.168.10.10", "192.168.10.13", "192.168.10.18")
    }
    "encryption" {
        Add-ChatInboundRule -Name "ChatP1-Encryption-Internal" -Port 8006 -RemoteAddresses @("192.168.10.13", "192.168.10.14", "192.168.10.18")
    }
    "audit" {
        Add-ChatInboundRule -Name "ChatP1-Audit-Internal" -Port 8005 -RemoteAddresses @("192.168.10.10", "192.168.10.11", "192.168.10.12", "192.168.10.13", "192.168.10.14", "192.168.10.16", "192.168.10.18")
    }
    "database" {
        Add-ChatInboundRule -Name "ChatP1-Database-Internal" -Port 8007 -RemoteAddresses @("192.168.10.11", "192.168.10.12", "192.168.10.13", "192.168.10.14", "192.168.10.15", "192.168.10.16", "192.168.10.18")
    }
    "monitoring" {
        Add-ChatInboundRule -Name "ChatP1-Monitoring-API" -Port 9090 -RemoteAddresses @($AdminSubnet)
        Add-ChatInboundRule -Name "ChatP1-Prometheus" -Port 9091 -RemoteAddresses @($AdminSubnet)
        Add-ChatInboundRule -Name "ChatP1-Grafana" -Port 3000 -RemoteAddresses @($AdminSubnet)
    }
    "oracle" {
        Add-ChatInboundRule -Name "ChatP1-Oracle-DB-Only" -Port 1521 -RemoteAddresses @("192.168.10.17")
    }
}

Write-Host "[+] Politica Windows Firewall aplicada para el rol '$Role'." -ForegroundColor Green
