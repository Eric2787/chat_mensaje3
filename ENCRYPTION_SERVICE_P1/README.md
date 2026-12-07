# ENCRYPTION_SERVICE_P1

Microservicio criptográfico interno (`AES-256-GCM` + `HKDF-SHA-256`) para `chat_distribuido_p1`.

## Responsabilidades
- Derivar subclaves separadas por propósito (`message_payload`, `audit_metadata`, `token_binding`) y versión de clave mediante `HKDF(SHA256)`.
- Cifrar payloads usando `AESGCM` con nonce aleatorio único de 12 bytes (`os.urandom(12)`) y AAD vinculada al contexto.
- Detectar manipulación de `ciphertext`, `nonce` o `AAD` (`InvalidTag` -> HTTP 422 `CRYPTO_TAMPER_DETECTED`).
- Soportar rotación de versiones de clave manteniendo versiones previas en estado `DECRYPT_ONLY`.
- Exponer únicamente metadatos no sensibles en `GET /internal/v1/encryption/keys`.

## Endpoints
- `POST /internal/v1/encryption/encrypt`
- `POST /internal/v1/encryption/decrypt`
- `POST /internal/v1/encryption/rotate`
- `GET /internal/v1/encryption/keys`
- `GET /health/live`, `GET /health/ready`, `GET /metrics`
