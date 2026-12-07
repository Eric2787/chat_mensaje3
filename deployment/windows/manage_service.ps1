<#
.SYNOPSIS
    Administra el ciclo de vida (start, stop, restart, status) de los servicios Windows de chat_distribuido_p1.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("start", "stop", "restart", "status")]
    [string]$Action,

    [Parameter()]
    [ValidateSet("NSSM", "TaskScheduler")]
    [string]$Mode = "NSSM",

    [Parameter()]
    [string]$ServiceName = "ALL"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$allNames = @(
    "ChatDistribuido-DatabaseP1",
    "ChatDistribuido-EncryptionP1",
    "ChatDistribuido-AuditP1",
    "ChatDistribuido-AuthenticationP1",
    "ChatDistribuido-UserP1",
    "ChatDistribuido-MessageP1",
    "ChatDistribuido-FilesP1",
    "ChatDistribuido-HistoryP1",
    "ChatDistribuido-GatewayP1",
    "ChatDistribuido-MonitoringP1"
)

$targets = if ($ServiceName -eq "ALL") { $allNames } else { @($ServiceName) }

foreach ($name in $targets) {
    if ($Mode -eq "NSSM") {
        $svc = Get-Service -Name $name -ErrorAction SilentlyContinue
        if ($null -eq $svc) {
            Write-Warning "Servicio no encontrado: $name"
            continue
        }
        switch ($Action) {
            "start"   { Start-Service -Name $name; Write-Host "[+] Iniciado: $name" -ForegroundColor Green }
            "stop"    { Stop-Service -Name $name -Force; Write-Host "[*] Detenido: $name" -ForegroundColor Yellow }
            "restart" { Restart-Service -Name $name -Force; Write-Host "[+] Reiniciado: $name" -ForegroundColor Green }
            "status"  { Write-Host ("{0,-36} {1}" -f $svc.Name, $svc.Status) }
        }
    } else {
        $task = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
        if ($null -eq $task) {
            Write-Warning "Tarea programada no encontrada: $name"
            continue
        }
        switch ($Action) {
            "start"   { Start-ScheduledTask -TaskName $name; Write-Host "[+] Iniciada tarea: $name" -ForegroundColor Green }
            "stop"    { Stop-ScheduledTask -TaskName $name; Write-Host "[*] Detenida tarea: $name" -ForegroundColor Yellow }
            "restart" { Stop-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue; Start-ScheduledTask -TaskName $name; Write-Host "[+] Reiniciada tarea: $name" -ForegroundColor Green }
            "status"  { Write-Host ("{0,-36} {1}" -f $task.TaskName, $task.State) }
        }
    }
}
