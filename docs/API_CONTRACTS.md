# Contratos de API REST y WebSocket — `chat_distribuido_p1`

Este documento define los contratos de comunicación externos e internos de los **10 componentes** del sistema (`GATEWAY_SERVICE_P1`, `AUTHENTICATION_SERVICE_P1`, `USER_SERVICE_P1`, `MESSAGE_SERVICE_P1`, `HISTORY_SERVICE_P1`, `AUDIT_SERVICE_P1`, `ENCRYPTION_SERVICE_P1`, `DATABASE_SERVICE_P1`, `MONITORING_SERVICE_P1` y `GUI_CLIENT_P1`).

---

## 1. Convenciones Generales

### Encabezados Estándar
- `Authorization: Bearer <access_jwt>` — Requerido en rutas públicas protegidas de `GATEWAY_SERVICE_P1`.
- `X-Correlation-ID: <uuid-v4>` — Propagado extremo a extremo entre cliente y todos los microservicios; si el cliente no lo envía, `GATEWAY_SERVICE_P1` genera uno nuevo.
- `X-Request-ID: <uuid-v4>` — Identificador único de salto HTTP.
- `X-Idempotency-Key: <string>` / `client_message_id` — Requerido para creación idempotente de mensajes.
- `Content-Type: application/json; charset=utf-8`.

### Formato Normalizado de Errores (Todos los Servicios HTTP)
Toda respuesta `4xx` o `5xx` debe cumplir exactamente esta estructura JSON:

```json
{
  "error": {
    "code": "AUTH_INVALID_CREDENTIALS",
    "message": "Credenciales inválidas.",
    "correlation_id": "9f8b2d3a-1b4c-4e6f-8a2d-112233445566",
    "details": []
  }
}
```

Códigos estándar de error frecuentes:
- `VALIDATION_ERROR` (`422`)
- `AUTH_INVALID_CREDENTIALS` (`401`)
- `AUTH_TOKEN_EXPIRED` (`401`)
- `TOKEN_REUSE_DETECTED` (`401`)
- `AUTH_ACCOUNT_LOCKED` (`423`)
- `FORBIDDEN` (`403`)
- `NOT_FOUND` (`404`)
- `CONFLICT` (`409`)
- `RATE_LIMIT_EXCEEDED` (`429`)
- `UPSTREAM_UNAVAILABLE` (`503`)
- `INTERNAL_ERROR` (`500`)

### Endpoints Comunes de Salud y Observabilidad (Los 9 Servicios HTTP)
| Método | Ruta | Respuesta Exitosa | Descripción |
|---|---|---|---|
| `GET` | `/health/live` | `200 OK` | Proceso Python/ASGI activo (`{"status": "alive", "service": "..."}`) |
| `GET` | `/health/ready` | `200 OK` / `503` | Verificación de dependencias críticas (pool Oracle, claves cargadas, upstreams) |
| `GET` | `/metrics` | `200 OK` (`text/plain`) | Métricas en formato Prometheus (`http_requests_total`, `http_request_duration_seconds`, etc.) |

---

## 2. `GATEWAY_SERVICE_P1` (`192.168.10.10:8000`, TLS 1.3/1.2)

Único punto de entrada para `GUI_CLIENT_P1`. Enruta con mTLS hacia los servicios internos tras validar rate limit, CORS restringido y JWT RS256 (cuando aplica).

### 2.1 Rutas Públicas REST (`/api/v1/*`)
| Método | Ruta Pública | Servicio Destino | Auth JWT |
|---|---|---|---|
| `POST` | `/api/v1/auth/register` | `AUTHENTICATION_SERVICE_P1` | No |
| `POST` | `/api/v1/auth/login` | `AUTHENTICATION_SERVICE_P1` | No |
| `POST` | `/api/v1/auth/refresh` | `AUTHENTICATION_SERVICE_P1` | No (usa `refresh_token`) |
| `POST` | `/api/v1/auth/logout` | `AUTHENTICATION_SERVICE_P1` | Sí |
| `GET` | `/api/v1/users/me` | `USER_SERVICE_P1` | Sí |
| `PATCH` | `/api/v1/users/me` | `USER_SERVICE_P1` | Sí |
| `GET` | `/api/v1/users/search?q=...` | `USER_SERVICE_P1` | Sí |
| `GET` | `/api/v1/contacts` | `USER_SERVICE_P1` | Sí |
| `POST` | `/api/v1/contacts` | `USER_SERVICE_P1` | Sí |
| `DELETE` | `/api/v1/contacts/{contact_user_id}` | `USER_SERVICE_P1` | Sí |
| `POST` | `/api/v1/contacts/blocks` | `USER_SERVICE_P1` | Sí |
| `DELETE` | `/api/v1/contacts/blocks/{blocked_user_id}` | `USER_SERVICE_P1` | Sí |
| `GET` | `/api/v1/conversations` | `MESSAGE_SERVICE_P1` | Sí |
| `POST` | `/api/v1/conversations` | `MESSAGE_SERVICE_P1` | Sí |
| `POST` | `/api/v1/messages` | `MESSAGE_SERVICE_P1` | Sí |
| `POST` | `/api/v1/messages/{message_id}/status` | `MESSAGE_SERVICE_P1` | Sí |
| `GET` | `/api/v1/history/conversations/{conversation_id}` | `HISTORY_SERVICE_P1` | Sí |
| `GET` | `/api/v1/audit/events` | `AUDIT_SERVICE_P1` | Sí (rol `AUDITOR` o `ADMIN`) |

### 2.2 Contrato WebSocket (`WSS /ws`)
- **Conexión:** `wss://gateway.chat.internal:8000/ws` enviando `Authorization: Bearer <access_jwt>` (o parámetro `?token=` solo si el cliente no permite headers en handshake).
- **Tramas Servidor -> Cliente:**
  - `connection.ack`:
    ```json
    {"type": "connection.ack", "session_id": "...", "user_id": "...", "heartbeat_interval_s": 25}
    ```
  - `message.new`:
    ```json
    {
      "type": "message.new",
      "data": {
        "message_id": "uuid",
        "client_message_id": "uuid",
        "conversation_id": "uuid",
        "sender_id": "uuid",
        "content": "Hola equipo",
        "created_at_utc": "2026-12-06T08:00:00Z",
        "status": "SENT"
      }
    }
    ```
  - `message.status`:
    ```json
    {"type": "message.status", "data": {"message_id": "uuid", "recipient_user_id": "uuid", "status": "READ", "updated_at_utc": "..."}}
    ```
  - `pong`: `{"type": "pong", "timestamp_utc": "..."}`
- **Tramas Cliente -> Servidor:**
  - `ping`: `{"type": "ping"}`
  - `delivery.ack`: `{"type": "delivery.ack", "message_id": "uuid", "status": "DELIVERED"}`

### 2.3 Endpoint Interno de Push WebSocket
- `POST /internal/v1/ws/dispatch` (mTLS, llamado únicamente por `MESSAGE_SERVICE_P1`):
  ```json
  {
    "target_user_ids": ["uuid-1", "uuid-2"],
    "event_type": "message.new",
    "payload": { "message_id": "..." }
  }
  ```

---

## 3. `AUTHENTICATION_SERVICE_P1` (`192.168.10.11:8001`, mTLS)

- **`POST /internal/v1/auth/register`** -> `201 Created`
  - Request: `{"username": "ana_g", "display_name": "Ana Gomez", "email": "ana@example.com", "password": "ContrasenaSegura123!"}`
  - Response: `{"user_id": "uuid", "username": "ana_g", "role": "USER"}`
- **`POST /internal/v1/auth/login`** -> `200 OK`
  - Request: `{"username": "ana_g", "password": "...", "source_ip": "192.168.10.50", "user_agent": "GUI_CLIENT_P1/1.0"}`
  - Response:
    ```json
    {
      "access_token": "eyJhbG...",
      "refresh_token": "opaque_base64_token",
      "token_type": "Bearer",
      "expires_in": 900,
      "user": {"user_id": "uuid", "username": "ana_g", "display_name": "Ana Gomez", "role": "USER"}
    }
    ```
- **`POST /internal/v1/auth/refresh`** -> `200 OK` (rotación obligatoria; revoca familia si detecta reuso).
- **`POST /internal/v1/auth/logout`** -> `200 OK` (revoca sesión y refresh tokens asociados).
- **`GET /internal/v1/auth/jwks`** -> `200 OK` (claves públicas RS256 activas por `kid`).

---

## 4. `USER_SERVICE_P1` (`192.168.10.12:8002`, mTLS)

- **`GET /internal/v1/users/me`** (header/query `actor_id`) -> `200 OK` (`user_id`, `username`, `display_name`, `email`, `bio`, `privacy_searchable`, `privacy_show_status`).
- **`PATCH /internal/v1/users/me`** -> `200 OK` (actualiza `display_name`, `bio`, `privacy_searchable`, `privacy_show_status`; prohíbe cambiar `role`).
- **`GET /internal/v1/users/search?q=...&requester_id=...`** -> `200 OK` (filtra únicamente usuarios con `IS_ACTIVE=1`, `PRIVACY_SEARCHABLE=1` y sin bloqueo mutuo).
- **`GET /internal/v1/contacts?owner_id=...`** / **`POST /internal/v1/contacts`** / **`DELETE /internal/v1/contacts/{contact_user_id}`**.
- **`POST /internal/v1/contacts/blocks`** / **`DELETE /internal/v1/contacts/blocks/{blocked_user_id}`**.

---

## 5. `MESSAGE_SERVICE_P1` (`192.168.10.13:8003`, mTLS)

- **`POST /internal/v1/conversations`** -> `201 Created` / `200 OK` (directa existente)
  - Request: `{"creator_id": "uuid", "conversation_type": "DIRECT|GROUP", "title": null, "participant_ids": ["uuid-2"]}`
- **`GET /internal/v1/conversations?user_id=...`** -> `200 OK` (lista conversaciones activas del usuario).
- **`POST /internal/v1/messages`** -> `201 Created` (nuevo) / `200 OK` (reintento idempotente)
  - Request:
    ```json
    {
      "sender_id": "uuid",
      "conversation_id": "uuid",
      "client_message_id": "uuid-cliente-unico",
      "content": "Texto plano validado (<= 4096 chars)"
    }
    ```
  - Response:
    ```json
    {
      "message_id": "uuid",
      "client_message_id": "uuid-cliente-unico",
      "conversation_id": "uuid",
      "sender_id": "uuid",
      "status": "SENT",
      "created_at_utc": "2026-12-06T08:00:00Z"
    }
    ```
- **`POST /internal/v1/messages/{message_id}/status`** -> `200 OK` (`DELIVERED` o `READ`).

---

## 6. `HISTORY_SERVICE_P1` (`192.168.10.14:8004`, mTLS)

- **`GET /internal/v1/history/conversations/{conversation_id}`**
  - Query params: `requester_id` (obligatorio), `cursor` (opcional, timestamp/id base64), `limit` (`1..100`, default `50`).
  - Verifica membresía en `CONVERSATION_PARTICIPANTS`, consulta cifrados en `DATABASE_SERVICE_P1`, descifra en lote vía `ENCRYPTION_SERVICE_P1` y retorna:
    ```json
    {
      "conversation_id": "uuid",
      "items": [
        {
          "message_id": "uuid",
          "sender_id": "uuid",
          "content": "Mensaje descifrado",
          "status": "READ",
          "created_at_utc": "2026-12-06T08:00:00Z"
        }
      ],
      "next_cursor": "base64_cursor_o_null",
      "has_more": false
    }
    ```

---

## 7. `ENCRYPTION_SERVICE_P1` (`192.168.10.16:8006`, mTLS)

- **`POST /internal/v1/encrypt`** -> `200 OK`
  - Request: `{"plaintext": "...", "aad": "conv_uuid:sender_uuid"}`
  - Response: `{"encrypted_payload": "v1:v1:salt_b64:nonce_b64:cipher_b64", "key_version": "v1"}`
- **`POST /internal/v1/decrypt`** -> `200 OK`
  - Request: `{"encrypted_payload": "...", "aad": "conv_uuid:sender_uuid"}`
  - Response: `{"plaintext": "..."}`
- **`POST /internal/v1/decrypt/batch`** -> `200 OK` (descifra hasta 100 mensajes en una sola llamada mTLS).
- **`GET /internal/v1/keys/status`** -> `200 OK` (versiones y estados `ACTIVE`/`DECRYPT_ONLY`/`RETIRED`, **nunca material de clave**).
- **`POST /internal/v1/keys/rotate`** -> `200 OK` (promueve nueva versión cargada y marca la anterior `DECRYPT_ONLY`).

---

## 8. `AUDIT_SERVICE_P1` (`192.168.10.15:8005`, mTLS)

- **`POST /internal/v1/audit/events`** -> `201 Created`
  - Request: `service_name`, `service_instance_id`, `actor_id`, `actor_type`, `action`, `resource_type`, `resource_id`, `source_ip`, `result` (`SUCCESS|FAILURE|DENIED|ERROR`), `correlation_id`, `metadata`.
  - Calcula `EVENT_HASH = HMAC_SHA256(AUDIT_HMAC_KEY, previous_hash + canonical_payload)` y persiste en `DATABASE_SERVICE_P1`.
- **`GET /internal/v1/audit/events`** -> `200 OK` (paginado por fecha/actor/acción; requiere rol `AUDITOR` o `ADMIN` validado).
- **`GET /internal/v1/audit/verify-chain`** -> `200 OK` (`{"valid": true, "checked_events": 1420, "broken_sequence_no": null}`).

---

## 9. `DATABASE_SERVICE_P1` (`192.168.10.17:8007`, mTLS)

Único servicio con conectividad hacia Oracle 19c (`CHAT_DB_SVC`). Expone operaciones internas parametrizadas y acotadas por dominio:
- `/internal/v1/db/users/*` (registro transaccional, consulta perfil, actualización, búsqueda, contactos, bloqueos)
- `/internal/v1/db/auth/*` (credenciales, incremento fallos/lockout, sesiones, refresh tokens, revocación de familia)
- `/internal/v1/db/conversations/*` (crear, listar, validar participación)
- `/internal/v1/db/messages/*` (insertar mensaje idempotente, actualizar `MESSAGE_DELIVERY_STATUS`, paginar historial por cursor)
- `/internal/v1/db/audit/*` (`latest-hash`, insertar `AUDIT_EVENTS`, listar eventos, leer cadena para verificación)
- `/internal/v1/db/encryption-keys/*` (leer/registrar versiones en `ENCRYPTION_KEY_METADATA`)

---

## 10. `MONITORING_SERVICE_P1` (`192.168.10.18:9090`, mTLS)

- **`GET /api/v1/monitoring/overview`** -> `200 OK`
  - Consulta `/health/live` y `/health/ready` de los otros 8 servicios HTTP y devuelve estado consolidado (`healthy`, `degraded`, `unhealthy`), latencia de chequeo y versión.
- **`GET /api/v1/monitoring/services/{service_name}`** -> `200 OK` (detalle de salud del servicio solicitado).

---

## 11. `GUI_CLIENT_P1` (Cliente Escritorio PySide6)

Consume exclusivamente `GATEWAY_SERVICE_P1` (`https://gateway.chat.internal:8000` y `wss://gateway.chat.internal:8000/ws`) verificando la CA interna (`TLS_CA_CERT_PATH`), manteniendo tokens únicamente en memoria y ejecutando renovación automática mediante `/api/v1/auth/refresh` antes de la expiración del Access JWT.
