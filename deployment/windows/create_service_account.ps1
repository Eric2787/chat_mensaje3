#Requires -RunAsAdministrator
<#
.SYNOPSIS
    Crea una cuenta de servicio local dedicada para ejecutar los microservicios de chat_distribuido_p1 en Windows.
.DESCRIPTION
    Solicita la contraseña de forma interactiva mediante Read-Host -AsSecureString (nunca hardcodeada),
    crea el usuario local, configura la membresia minima y asigna el derecho "Log on as a service" (SeServiceLogonRight).
#>
[CmdletBinding()]
param(
    [Parameter()]
    [string]$AccountName = "chat-svc",

    [Parameter()]
    [string]$Description = "Cuenta de servicio sin privilegios para chat_distribuido_p1",

    [Parameter()]
    [string]$LogRoot = "C:\ProgramData\chat-distribuido\logs",

    [Parameter()]
    [string]$InstallRoot = "C:\opt\chat-distribuido"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

Write-Host "[*] Configurando cuenta de servicio '$AccountName'..." -ForegroundColor Cyan

$password = Read-Host -Prompt "Ingrese la contrasena fuerte para la cuenta de servicio '$AccountName'" -AsSecureString
$confirmPassword = Read-Host -Prompt "Confirme la contrasena para '$AccountName'" -AsSecureString

$bstr1 = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($password)
$bstr2 = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($confirmPassword)
try {
    $plain1 = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr1)
    $plain2 = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr2)
    if ([string]::IsNullOrWhiteSpace($plain1) -or $plain1.Length -lt 14) {
        throw "La contrasena debe tener al menos 14 caracteres."
    }
    if ($plain1 -cne $plain2) {
        throw "Las contrasenas ingresadas no coinciden."
    }
}
finally {
    if ($bstr1 -ne [IntPtr]::Zero) { [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr1) }
    if ($bstr2 -ne [IntPtr]::Zero) { [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr2) }
    $plain1 = $null
    $plain2 = $null
}

$existing = Get-LocalUser -Name $AccountName -ErrorAction SilentlyContinue
if ($null -eq $existing) {
    New-LocalUser -Name $AccountName `
        -Password $password `
        -FullName "Chat Distribuido Service Account" `
        -Description $Description `
        -PasswordNeverExpires $true `
        -UserMayNotChangePassword $true | Out-Null
    Write-Host "[+] Usuario local '$AccountName' creado." -ForegroundColor Green
} else {
    Set-LocalUser -Name $AccountName -Password $password -PasswordNeverExpires $true -UserMayNotChangePassword $true
    Write-Host "[*] Usuario local '$AccountName' actualizado." -ForegroundColor Yellow
}

# Otorgar derecho SeServiceLogonRight mediante secedit
$tempCfg = Join-Path $env:TEMP "chat_svc_secpol.inf"
$tempDb = Join-Path $env:TEMP "chat_svc_secpol.sdb"
try {
    secedit /export /cfg $tempCfg /quiet
    $content = Get-Content -Path $tempCfg -Raw
    $sid = (New-Object System.Security.Principal.NTAccount($AccountName)).Translate([System.Security.Principal.SecurityIdentifier]).Value

    if ($content -match "SeServiceLogonRight\s*=\s*(.*)") {
        $current = $Matches[1].Trim()
        if ($current -notmatch [regex]::Escape("*$sid") -and $current -notmatch [regex]::Escape($AccountName)) {
            $updated = if ([string]::IsNullOrWhiteSpace($current)) { "*$sid" } else { "$current,*$sid" }
            $content = $content -replace "SeServiceLogonRight\s*=.*", "SeServiceLogonRight = $updated"
        }
    } else {
        $content = $content -replace "\[Privilege Rights\]", "[Privilege Rights]`r`nSeServiceLogonRight = *$sid"
    }

    Set-Content -Path $tempCfg -Value $content -Encoding Unicode
    secedit /configure /db $tempDb /cfg $tempCfg /areas USER_RIGHTS /quiet
    Write-Host "[+] Privilegio SeServiceLogonRight otorgado a '$AccountName'." -ForegroundColor Green
}
finally {
    Remove-Item -Path $tempCfg, $tempDb -Force -ErrorAction SilentlyContinue
}

# Crear directorios y asignar permisos NTFS minimos
foreach ($dir in @($LogRoot, $InstallRoot)) {
    if (-not (Test-Path $dir)) {
        New-Item -Path $dir -ItemType Directory -Force | Out-Null
    }
    icacls $dir /grant "${AccountName}:(OI)(CI)M" /T /Q | Out-Null
}

Write-Host "[+] Cuenta de servicio '$AccountName' lista." -ForegroundColor Green
