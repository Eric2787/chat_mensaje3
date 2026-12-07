#Requires -RunAsAdministrator
<#
.SYNOPSIS
    Registra un microservicio de chat_distribuido_p1 en Windows Task Scheduler como alternativa a NSSM.
.DESCRIPTION
    Crea una tarea programada ejecutada al iniciar el sistema con reinicio automatico ante fallos
    (RestartCount = 999, RestartInterval = PT1M) y redireccion de salida a archivo de log.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet(
        "GATEWAY_SERVICE_P1",
        "AUTHENTICATION_SERVICE_P1",
        "USER_SERVICE_P1",
        "MESSAGE_SERVICE_P1",
        "HISTORY_SERVICE_P1",
        "ENCRYPTION_SERVICE_P1",
        "AUDIT_SERVICE_P1",
        "DATABASE_SERVICE_P1",
        "MONITORING_SERVICE_P1"
    )]
    [string]$ServiceDirName,

    [Parameter(Mandatory = $true)]
    [string]$TaskName,

    [Parameter()]
    [string]$InstallRoot = "C:\opt\chat-distribuido",

    [Parameter()]
    [string]$LogRoot = "C:\ProgramData\chat-distribuido\logs",

    [Parameter()]
    [string]$ServiceAccount = "chat-svc",

    [Parameter()]
    [System.Management.Automation.PSCredential]$Credential
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$servicePath = Join-Path $InstallRoot $ServiceDirName
$pythonExe = Join-Path $servicePath ".venv\Scripts\python.exe"
$runPy = Join-Path $servicePath "run.py"

if (-not (Test-Path $pythonExe)) {
    throw "No se encontro el interprete Python: $pythonExe"
}
if (-not (Test-Path $runPy)) {
    throw "No se encontro run.py: $runPy"
}

$shortKey = $ServiceDirName.Replace("_SERVICE_P1", "").ToLowerInvariant()
$serviceLogDir = Join-Path $LogRoot $shortKey
if (-not (Test-Path $serviceLogDir)) {
    New-Item -Path $serviceLogDir -ItemType Directory -Force | Out-Null
}

$wrapperScript = Join-Path $servicePath "start_task.ps1"
$logFile = Join-Path $serviceLogDir "$TaskName.task.log"
$wrapperContent = @"
Set-Location -Path '$servicePath'
& '$pythonExe' '$runPy' *>> '$logFile'
"@
Set-Content -Path $wrapperScript -Value $wrapperContent -Encoding UTF8

$action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$wrapperScript`"" `
    -WorkingDirectory $servicePath

$trigger = New-ScheduledTaskTrigger -AtStartup

$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Seconds 0) `
    -RestartCount 999 `
    -RestartInterval (New-TimeSpan -Minutes 1) `
    -MultipleInstances IgnoreNew `
    -StartWhenAvailable

$existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($null -ne $existing) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}

if ($null -ne $Credential) {
    $bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($Credential.Password)
    try {
        $plainPwd = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
        Register-ScheduledTask -TaskName $TaskName `
            -Action $action `
            -Trigger $trigger `
            -Settings $settings `
            -User $Credential.UserName `
            -Password $plainPwd `
            -RunLevel Limited | Out-Null
    }
    finally {
        if ($bstr -ne [IntPtr]::Zero) { [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
        $plainPwd = $null
    }
} else {
    $principal = New-ScheduledTaskPrincipal -UserId $ServiceAccount -LogonType S4U -RunLevel Limited
    Register-ScheduledTask -TaskName $TaskName `
        -Action $action `
        -Trigger $trigger `
        -Settings $settings `
        -Principal $principal | Out-Null
}

Write-Host "[+] Tarea programada '$TaskName' registrada con reinicio automatico ante fallos." -ForegroundColor Green
