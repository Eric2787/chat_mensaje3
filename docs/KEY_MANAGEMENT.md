# Gestión de Claves Criptográficas — `chat_distribuido_p1`

Este documento especifica las primitivas criptográficas, ubicación de llaves, derivación de claves y controles de separación de funciones en `chat_distribuido_p1`.

---

## 1. Inventario de Claves del Sistema

| Clave | Algoritmo | Tamaño | Servicio Propietario Único | Uso |
|---|---|---|---|---|
| `MASTER_ENCRYPTION_KEY` | Material maestro -> `HKDF-SHA-256` -> `AES-256-GCM` | 256 bits (32 bytes base64/hex) | `ENCRYPTION_SERVICE_P1` (`vm-encryption-p1`) | Cifrado y descifrado autenticado de `CHAT_MESSAGES.ENCRYPTED_PAYLOAD` |
| `JWT_PRIVATE_KEY` | `RS256` (RSA PSS/PKCS#1 v1.5) | 2048 o 4096 bits PEM | `AUTHENTICATION_SERVICE_P1` (`vm-auth-p1`) | Firma de Access Tokens JWT |
| `JWT_PUBLIC_KEY` | `RS256` (Clave pública PEM / JWKS) | Par público RSA | `GATEWAY_SERVICE_P1` (y servicios verificadores) | Verificación de Access Tokens sin acceso a la clave privada |
| `AUDIT_HMAC_KEY` | `HMAC-SHA-256` | 256 bits (32+ bytes) | `AUDIT_SERVICE_P1` (`vm-audit-p1`) | Encadenamiento `EVENT_HASH` en `AUDIT_EVENTS` |
| Certificados TLS / mTLS | RSA 2048+ / ECDSA P-256 | Por servicio | Cada VM respectiva | Confidencialidad e identidad mutua en transporte |

---

## 2. Cifrado de Mensajes (`ENCRYPTION_SERVICE_P1`)

### Flujo Criptográfico
1. `ENCRYPTION_SERVICE_P1` mantiene un mapa de versiones en memoria cargado desde secretos locales (`ENCRYPTION_KEYS_JSON` o variables `MASTER_KEY_V1`, `MASTER_KEY_V2`, ...) y sincroniza el catálogo de estado (`ACTIVE`, `DECRYPT_ONLY`, `RETIRED`) en Oracle (`ENCRYPTION_KEY_METADATA` vía `DATABASE_SERVICE_P1`).
2. Para cada mensaje:
   - Se genera un **salt único** de 16 bytes (`secrets.token_bytes(16)`).
   - Se deriva una clave de datos efímera de 256 bits mediante **HKDF-SHA-256**:
     - `IKM`: clave maestra correspondiente a `key_version`.
     - `salt`: salt único de 16 bytes del mensaje.
     - `info`: `b"chat_distribuido_p1:msg:" + key_version.encode("utf-8")`.
   - Se genera un **nonce único** de 96 bits (`secrets.token_bytes(12)`).
   - Se cifra con **AES-256-GCM** incluyendo **AAD** (*Associated Authenticated Data*) vinculando `conversation_id:sender_id` para evitar trasplante de ciphertexts entre conversaciones o remitentes.
3. Formato de almacenamiento en `CHAT_MESSAGES.ENCRYPTED_PAYLOAD`:
   `v1:<key_version>:<base64(salt)>:<base64(nonce)>:<base64(ciphertext_with_tag)>`

### Garantía Anti-Reuso de Nonce
Al combinar derivación **HKDF-SHA-256 con salt aleatorio de 128 bits por mensaje** + **nonce aleatorio de 96 bits por operación**, cada mensaje utiliza una subclave distinta y un nonce distinto, eliminando el riesgo de colisión de nonce en AES-GCM incluso bajo millones de mensajes.

---

## 3. Claves JWT RS256 (`AUTHENTICATION_SERVICE_P1`)

Generación de par de llaves RS256 fuera de Git:
```bash
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -out jwt_private.pem
openssl rsa -pubout -in jwt_private.pem -out jwt_public.pem
chmod 0600 jwt_private.pem
chmod 0644 jwt_public.pem
```

- `jwt_private.pem` se instala **exclusivamente** en `vm-auth-p1` (`AUTHENTICATION_SERVICE_P1`).
- `jwt_public.pem` (o endpoint interno mTLS `/.well-known/jwks.json` / `/internal/v1/auth/public-key`) es consumido por `GATEWAY_SERVICE_P1`.
- Cada JWT emitido incluye `kid` (Key ID), `iss`, `aud`, `sub`, `role`, `jti`, `iat` y `exp`.

---

## 4. Clave HMAC de Auditoría (`AUDIT_SERVICE_P1`)

Generación de clave aleatoria criptográfica (256 bits en hex):
```bash
python3.14 -c "import secrets; print(secrets.token_hex(32))"
```

Cálculo de cada eslabón en `AUDIT_EVENTS`:
```text
canonical = f"{sequence_hint}|{timestamp_utc}|{service_name}|{actor_id}|{action}|{resource_type}|{resource_id}|{result}|{correlation_id}|{previous_hash}"
event_hash = HMAC_SHA256(AUDIT_HMAC_KEY, canonical.encode("utf-8")).hexdigest()
```
Ningún otro servicio posee `AUDIT_HMAC_KEY`, por lo que ni un atacante con acceso de lectura a Oracle puede fabricar eventos falsos válidos en la cadena.

---

## 5. Reglas de Almacenamiento Seguro

- Todos los secretos se cargan mediante `pydantic_settings.SecretStr`.
- Nunca imprimir `.get_secret_value()` en logs, excepciones, respuestas HTTP ni métricas.
- Respaldar las claves de forma cifrada fuera de línea (consultar [docs/BACKUP_AND_RESTORE.md](docs/BACKUP_AND_RESTORE.md)); sin `MASTER_ENCRYPTION_KEY` las versiones históricas de mensajes son irrecuperables.
