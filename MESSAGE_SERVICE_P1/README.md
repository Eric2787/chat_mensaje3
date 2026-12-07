# MESSAGE_SERVICE_P1

Microservicio encargado de la gestion de conversaciones, validacion, cifrado delegado, persistencia idempotente de mensajes, confirmaciones de entrega/lectura y mensajeria en tiempo real sobre WebSocket (`/ws/chat`) para `chat_distribuido_p1`.

## Responsabilidades principales
- Creacion y listado de conversaciones (`DIRECT` y `GROUP`).
- Validacion de membresia activa en la conversacion (anti-IDOR) y verificacion de bloqueos entre usuarios.
- Idempotencia por `(conversation_id, sender_id, client_message_id)` y limite `MAX_MESSAGE_SIZE_BYTES`.
- Cifrado delegado AES-256-GCM via `ENCRYPTION_SERVICE_P1` (`/internal/v1/encryption/encrypt`) con AAD canonico `conversation_id|sender_id|key_version|message_payload`.
- Persistencia delegada exclusivamente via `DATABASE_SERVICE_P1` (`/internal/v1/db/...`, sin acceso directo a Oracle).
- Auditoria append-only via `AUDIT_SERVICE_P1` (`/api/v1/audit/events`).
- Canal WebSocket `/ws/chat` con autenticacion JWT, heartbeat periodico, reconexion y difusion en tiempo real.
- Observabilidad con logs JSON estructurados (`RotatingFileHandler`, 14 campos obligatorios y enmascaramiento de secretos), `/health/live`, `/health/ready` y `/metrics` (`messages_processed_total`, `messages_rejected_total`, `active_websockets`).

## Configuracion y ejecucion local (sin contenedores)
1. Copie `.env.example` a `.env` y complete los valores reales de certificados, URLs y `SERVICE_AUTH_TOKEN`.
2. Prepare el entorno virtual:
   - Linux: `./scripts/setup_linux.sh`
   - Windows: `.\scripts\setup_windows.ps1`
3. Valide e inicie el servicio:
   - Linux: `./scripts/start_linux.sh`
   - Windows: `.\scripts\start_windows.ps1`
4. Verifique salud:
   - `python scripts/health_check.py`

## Endpoints expuestos
- `POST /api/v1/conversations`
- `GET /api/v1/conversations`
- `POST /api/v1/messages`
- `POST /api/v1/messages/{message_id}/delivered`
- `POST /api/v1/messages/{message_id}/read`
- `WS /ws/chat`
- `GET /health/live`
- `GET /health/ready`
- `GET /metrics`
