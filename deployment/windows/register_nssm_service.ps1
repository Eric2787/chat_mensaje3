#Requires -RunAsAdministrator
<#
.SYNOPSIS
    Registra un microservicio Python de chat_distribuido_p1 como servicio Windows nativo usando NSSM.
.DESCRIPTION
    Configura WorkingDirectory, AppStdout/AppStderr con rotacion, recuperacion ante fallos (restart),
    variables de entorno desde archivo .env y cuenta de servicio dedicada.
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
    [string]$ServiceName,

    [Parameter()]
    [string]$InstallRoot = "C:\opt\chat-distribuido",

    [Parameter()]
    [string]$EnvRoot = "C:\ProgramData\chat-distribuido\env",

    [Parameter()]
    [string]$LogRoot = "C:\ProgramData\chat-distribuido\logs",

    [Parameter()]
    [string]$NssmPath = "C:\Program Files\nssm\nssm.exe",

    [Parameter()]
    [string]$ServiceAccount = ".\chat-svc",

    [Parameter()]
    [System.Management.Automation.PSCredential]$Credential
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

if (-not (Test-Path $NssmPath)) {
    throw "No se encontro NSSM en '$NssmPath'. Instale NSSM antes de registrar servicios."
}

$servicePath = Join-Path $InstallRoot $ServiceDirName
$pythonExe = Join-Path $servicePath ".venv\Scripts\python.exe"
$runPy = Join-Path $servicePath "run.py"

if (-not (Test-Path $pythonExe)) {
    throw "No se encontro el interprete del entorno virtual: $pythonExe"
}
if (-not (Test-Path $runPy)) {
    throw "No se encontro el punto de entrada: $runPy"
}

$shortKey = $ServiceDirName.Replace("_SERVICE_P1", "").ToLowerInvariant()
$envFile = Join-Path $EnvRoot "$shortKey.env"
$serviceLogDir = Join-Path $LogRoot $shortKey
if (-not (Test-Path $serviceLogDir)) {
    New-Item -Path $serviceLogDir -ItemType Directory -Force | Out-Null
}

$stdoutLog = Join-Path $serviceLogDir "$ServiceName.stdout.log"
$stderrLog = Join-Path $serviceLogDir "$ServiceName.stderr.log"

$existing = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
if ($null -ne $existing) {
    Write-Host "[*] Eliminando registro previo de '$ServiceName'..." -ForegroundColor Yellow
    if ($existing.Status -ne "Stopped") {
        Stop-Service -Name $ServiceName -Force
    }
    & $NssmPath remove $ServiceName confirm | Out-Null
}

& $NssmPath install $ServiceName $pythonExe $runPy | Out-Null
& $NssmPath set $ServiceName AppDirectory $servicePath | Out-Null
& $NssmPath set $ServiceName DisplayName "Chat Distribuido P1 - $ServiceDirName" | Out-Null
& $NssmPath set $ServiceName Description "Microservicio nativo Windows para $ServiceDirName" | Out-Null
& $NssmPath set $ServiceName Start SERVICE_AUTO_START | Out-Null

# Logs stdout / stderr y rotacion
& $NssmPath set $ServiceName AppStdout $stdoutLog | Out-Null
& $NssmPath set $ServiceName AppStderr $stderrLog | Out-Null
& $NssmPath set $ServiceName AppRotateFiles 1 | Out-Null
& $NssmPath set $ServiceName AppRotateOnline 1 | Out-Null
& $NssmPath set $ServiceName AppRotateSeconds 86400 | Out-Null
& $NssmPath set $ServiceName AppRotateBytes 52428800 | Out-Null

# Politica de reinicio y apagado ordenado
& $NssmPath set $ServiceName AppExit Default Restart | Out-Null
& $NssmPath set $ServiceName AppRestartDelay 5000 | Out-Null
& $NssmPath set $ServiceName AppStopMethodConsole 15000 | Out-Null
& $NssmPath set $ServiceName AppStopMethodWindow 5000 | Out-Null
& $NssmPath set $ServiceName AppStopMethodThreads 5000 | Out-Null

# Cargar variables de entorno desde archivo .env si existe
if (Test-Path $envFile) {
    $envLines = Get-Content -Path $envFile | Where-Object {
        $line = $_.Trim()
        $line -and -not $line.StartsWith("#") -and $line.Contains("=")
    }
    if ($envLines.Count -gt 0) {
        & $NssmPath set $ServiceName AppEnvironmentExtra $envLines | Out-Null
    }
}

# Configurar cuenta de servicio si se proporciono credencial
if ($null -ne $Credential) {
    $bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($Credential.Password)
    try {
        $plainPwd = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
        & $NssmPath set $ServiceName ObjectName $Credential.UserName $plainPwd | Out-Null
    }
    finally {
        if ($bstr -ne [IntPtr]::Zero) { [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
        $plainPwd = $null
    }
} elseif (-not [string]::IsNullOrWhiteSpace($ServiceAccount)) {
    Write-Host "[!] Ejecute 'sc.exe config $ServiceName obj= $ServiceAccount password= ...' o pase -Credential para vincular la cuenta dedicada." -ForegroundColor Yellow
}

# Configuracion de recuperacion del SCM de Windows (reiniciar a los 5s tras fallo)
sc.exe failure $ServiceName reset= 86400 actions= restart/5000/restart/5000/restart/10000 | Out-Null

Write-Host "[+] Servicio NSSM '$ServiceName' registrado correctamente." -ForegroundColor Green
