# Configuración TLS, mTLS y CA Interna — `chat_distribuido_p1`

Este documento detalla la infraestructura de clave pública (PKI) interna, la configuración de **TLS 1.3 / 1.2** para el borde (`GUI_CLIENT_P1` <-> `GATEWAY_SERVICE_P1`) y **mTLS** para la malla de microservicios.

---

## 1. Estándares Criptográficos de Transporte

- **Protocolos permitidos:** TLS 1.3 (preferido) y TLS 1.2 (mínimo). Prohibidos SSLv3, TLS 1.0 y TLS 1.1.
- **Suites de cifrado recomendadas (TLS 1.2):** `ECDHE-ECDSA-AES256-GCM-SHA384:ECDHE-RSA-AES256-GCM-SHA384:ECDHE-RSA-CHACHA20-POLY1305`.
- **Verificación de certificados:** `verify=False` está estrictamente prohibido en todos los clientes `httpx`, `websockets`, `GUI_CLIENT_P1` y colectores Prometheus.
- **Jerarquía PKI:**
  1. **Root CA interna (`ca-root`)** — offline o protegida en nodo PKI, vigencia 10 años, clave RSA 4096 o ECDSA P-384.
  2. **Certificados de servidor + cliente mTLS por servicio** — vigencia 365 días, clave ECDSA P-256 o RSA 2048/3072, con `extendedKeyUsage = serverAuth, clientAuth` y SAN con IP + DNS interno (`*.chat.internal`).

---

## 2. Generación de la CA Interna y Certificados (OpenSSL)

Ejecutar en una estación PKI segura (fuera del repositorio Git; nunca subir `.key` al repo):

```bash
mkdir -p ~/chat-pki/{ca,certs,csr}
chmod 700 ~/chat-pki/ca ~/chat-pki/certs

# 1. Crear llave privada y certificado Root CA
openssl genrsa -aes256 -out ~/chat-pki/ca/chat-ca.key 4096
openssl req -x509 -new -nodes -key ~/chat-pki/ca/chat-ca.key -sha256 -days 3650 \
  -subj "/C=MX/O=ChatDistribuidoP1/OU=Security/CN=ChatDistribuidoP1-Internal-Root-CA" \
  -out ~/chat-pki/ca/chat-ca.crt
```

### Script para Emitir Certificado de un Microservicio con SAN (IP + DNS)

Ejemplo para `DATABASE_SERVICE_P1` (`vm-database-p1`, `192.168.10.17`):

```bash
SVC="database-service"
DNS_NAME="database.chat.internal"
IP_ADDR="192.168.10.17"

cat > ~/chat-pki/csr/${SVC}.ext <<EOF
authorityKeyIdentifier=keyid,issuer
basicConstraints=CA:FALSE
keyUsage = digitalSignature, keyEncipherment
extendedKeyUsage = serverAuth, clientAuth
subjectAltName = @alt_names

[alt_names]
DNS.1 = ${DNS_NAME}
DNS.2 = vm-database-p1
DNS.3 = localhost
IP.1 = ${IP_ADDR}
IP.2 = 127.0.0.1
EOF

openssl genrsa -out ~/chat-pki/certs/${SVC}.key 2048
chmod 600 ~/chat-pki/certs/${SVC}.key

openssl req -new -key ~/chat-pki/certs/${SVC}.key \
  -subj "/C=MX/O=ChatDistribuidoP1/OU=Microservices/CN=${DNS_NAME}" \
  -out ~/chat-pki/csr/${SVC}.csr

openssl x509 -req -in ~/chat-pki/csr/${SVC}.csr \
  -CA ~/chat-pki/ca/chat-ca.crt -CAkey ~/chat-pki/ca/chat-ca.key -CAcreateserial \
  -out ~/chat-pki/certs/${SVC}.crt -days 365 -sha256 \
  -extfile ~/chat-pki/csr/${SVC}.ext
```

Repetir sustituyendo `SVC`, `DNS_NAME` e `IP_ADDR` para cada servicio:
- `gateway-service` (`gateway.chat.internal`, `192.168.10.11`)
- `authentication-service` (`auth.chat.internal`, `192.168.10.12`)
- `user-service` (`user.chat.internal`, `192.168.10.13`)
- `message-service` (`message.chat.internal`, `192.168.10.14`)
- `history-service` (`history.chat.internal`, `192.168.10.15`)
- `audit-service` (`audit.chat.internal`, `192.168.10.16`)
- `encryption-service` (`encryption.chat.internal`, `192.168.10.18`)
- `monitoring-service` (`monitoring.chat.internal`, `192.168.10.18`)
- `prometheus-scraper` (`observability.chat.internal`, `192.168.10.18`)

---

## 3. Distribución y Permisos en Cada VM

En cada VM Linux copiar únicamente su certificado, su llave privada y el certificado público de la CA (`chat-ca.crt`, nunca `chat-ca.key`):

```bash
sudo mkdir -p /etc/chat_distribuido_p1/certs
sudo cp chat-ca.crt /etc/chat_distribuido_p1/certs/ca.crt
sudo cp <svc>.crt /etc/chat_distribuido_p1/certs/service.crt
sudo cp <svc>.key /etc/chat_distribuido_p1/certs/service.key

sudo chown -R root:svc-chat-<svc> /etc/chat_distribuido_p1/certs
sudo chmod 0750 /etc/chat_distribuido_p1/certs
sudo chmod 0644 /etc/chat_distribuido_p1/certs/ca.crt
sudo chmod 0644 /etc/chat_distribuido_p1/certs/service.crt
sudo chmod 0640 /etc/chat_distribuido_p1/certs/service.key
```

Variables esperadas en el archivo `.env` de cada servicio HTTP:

```ini
TLS_ENABLED=true
MTLS_REQUIRED=true
TLS_CA_CERT_PATH=/etc/chat_distribuido_p1/certs/ca.crt
TLS_CERT_PATH=/etc/chat_distribuido_p1/certs/service.crt
TLS_KEY_PATH=/etc/chat_distribuido_p1/certs/service.key
```

Para `GATEWAY_SERVICE_P1` en el borde hacia `GUI_CLIENT_P1`, `MTLS_REQUIRED=false` (los clientes finales autentican mediante JWT RS256 sobre TLS 1.3), mientras su cliente `httpx` saliente hacia los microservicios internos sí presenta `service.crt` + `service.key` para completar **mTLS**.

---

## 4. Validación de TLS y mTLS

### Verificar TLS 1.3 y rechazo de TLS 1.0/1.1
```bash
openssl s_client -connect gateway.chat.internal:8000 -CAfile /etc/chat_distribuido_p1/certs/ca.crt -tls1_3
openssl s_client -connect gateway.chat.internal:8000 -tls1_1   # Debe fallar handshake
```

### Verificar mTLS obligatorio en servicio interno
```bash
# Sin certificado cliente -> debe ser rechazado
openssl s_client -connect database.chat.internal:8007 -CAfile ca.crt

# Con certificado cliente valido -> debe establecer sesion
openssl s_client -connect database.chat.internal:8007 \
  -CAfile ca.crt -cert message-service.crt -key message-service.key
```

---

## 5. Renovación de Certificados

1. Emitir nuevo certificado con 30 días de anticipación al vencimiento (monitoreado por alertas Prometheus sobre fecha de expiración).
2. Reemplazar `service.crt` y `service.key` manteniendo los permisos `0640`.
3. Ejecutar `sudo systemctl reload-or-restart chat-<servicio>.service` de forma escalonada.
4. En `GUI_CLIENT_P1`, distribuir `ca.crt` actualizado si se renueva la CA raíz (con periodo de solapamiento incluyendo ambas CAs en el bundle PEM).
