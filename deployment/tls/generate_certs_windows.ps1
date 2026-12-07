<#
.SYNOPSIS
    Genera en Windows la CA interna, certificados TLS por servicio, pares RSA por servicio para X-Service-Token
    y el par de claves RSA para JWT de usuario usando OpenSSL.
#>
[CmdletBinding()]
param(
    [Parameter()]
    [string]$BaseOutDir = "C:\ProgramData\chat-distribuido\pki",

    [Parameter()]
    [string]$OpenSslExe = "openssl.exe",

    [Parameter()]
    [int]$CertDays = 825
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$cnfPath = Join-Path $scriptDir "openssl_service.cnf"

if (-not (Get-Command $OpenSslExe -ErrorAction SilentlyContinue)) {
    throw "No se encontro '$OpenSslExe'. Instale OpenSSL o agreguelo al PATH."
}

$caDir = Join-Path $BaseOutDir "certs\ca"
$svcCertRoot = Join-Path $BaseOutDir "certs\services"
$svcKeyDir = Join-Path $BaseOutDir "keys\services"
$userJwtDir = Join-Path $BaseOutDir "keys\user_jwt"

foreach ($d in @($caDir, $svcCertRoot, $svcKeyDir, $userJwtDir)) {
    if (-not (Test-Path $d)) { New-Item -Path $d -ItemType Directory -Force | Out-Null }
}

$caKey = Join-Path $caDir "ca.key"
$caCrt = Join-Path $caDir "ca.crt"

if (-not (Test-Path $caKey)) {
    & $OpenSslExe genrsa -out $caKey 4096
    & $OpenSslExe req -x509 -new -nodes -key $caKey -sha256 -days 3650 `
        -subj "/C=ES/ST=Madrid/L=Madrid/O=ChatDistribuidoP1/OU=SecurityCA/CN=ChatDistribuidoP1-Internal-CA" `
        -extensions v3_ca -config $cnfPath -out $caCrt
    Write-Host "[+] CA interna creada en $caDir" -ForegroundColor Green
}

$services = [ordered]@{
    "gateway"        = "192.168.10.10"
    "authentication" = "192.168.10.11"
    "user"           = "192.168.10.12"
    "message"        = "192.168.10.13"
    "history"        = "192.168.10.14"
    "encryption"     = "192.168.10.15"
    "audit"          = "192.168.10.16"
    "database"       = "192.168.10.17"
    "monitoring"     = "192.168.10.18"
}

foreach ($svc in $services.Keys) {
    $ip = $services[$svc]
    $sDir = Join-Path $svcCertRoot $svc
    if (-not (Test-Path $sDir)) { New-Item -Path $sDir -ItemType Directory -Force | Out-Null }

    $keyFile = Join-Path $sDir "$svc.key"
    $csrFile = Join-Path $sDir "$svc.csr"
    $crtFile = Join-Path $sDir "$svc.crt"
    $extFile = Join-Path $sDir "${svc}_ext.cnf"

    $extContent = @"
basicConstraints = CA:FALSE
keyUsage = critical, digitalSignature, keyEncipherment
extendedKeyUsage = serverAuth, clientAuth
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid,issuer
subjectAltName = @alt_names

[alt_names]
DNS.1 = $svc.chat-distribuido.local
DNS.2 = $svc-service-p1
DNS.3 = localhost
IP.1 = $ip
IP.2 = 127.0.0.1
"@
    Set-Content -Path $extFile -Value $extContent -Encoding ASCII

    & $OpenSslExe genrsa -out $keyFile 2048
    & $OpenSslExe req -new -key $keyFile `
        -subj "/C=ES/ST=Madrid/L=Madrid/O=ChatDistribuidoP1/OU=$svc/CN=$svc.chat-distribuido.local" `
        -out $csrFile
    & $OpenSslExe x509 -req -in $csrFile -CA $caCrt -CAkey $caKey -CAcreateserial `
        -out $crtFile -days $CertDays -sha256 -extfile $extFile
    Remove-Item -Path $csrFile, $extFile -Force

    # Par RSA independiente para X-Service-Token
    $tokPriv = Join-Path $svcKeyDir "${svc}_service_token_private.pem"
    $tokPub = Join-Path $svcKeyDir "${svc}_service_token_public.pem"
    & $OpenSslExe genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out $tokPriv
    & $OpenSslExe pkey -in $tokPriv -pubout -out $tokPub

    Write-Host "[+] Certificado TLS y par RSA X-Service-Token generados para $svc ($ip)" -ForegroundColor Green
}

$userPriv = Join-Path $userJwtDir "user_jwt_private.pem"
$userPub = Join-Path $userJwtDir "user_jwt_public.pem"
& $OpenSslExe genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out $userPriv
& $OpenSslExe pkey -in $userPriv -pubout -out $userPub

Write-Host "[+] Par RSA JWT de usuario generado en $userJwtDir" -ForegroundColor Green
