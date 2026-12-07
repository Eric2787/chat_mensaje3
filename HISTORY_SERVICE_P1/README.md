# HISTORY_SERVICE_P1

Microservicio encargado de la consulta segura del historial de conversaciones y mensajes cifrados, aplicando control de acceso anti-IDOR, politicas de retencion (`DEFAULT_RETENTION_DAYS`), paginacion opaca por cursor (`(created_at, message_id)` firmado con HMAC-SHA256) y descifrado bajo demanda via `ENCRYPTION_SERVICE_P1` para `chat_distribuido_p1`.

## Responsabilidades principales
- Listado y detalle de conversaciones autorizadas.
- Validacion estricta de membresia activa en la conversacion (`FORBIDDEN_CONVERSATION_ACCESS` 403 anti-IDOR).
- Paginacion determinista mediante cursor opaco Base64 URL-safe firmado con HMAC-SHA256.
- Aplicacion de ventana de retencion (`DEFAULT_RETENTION_DAYS` y `conversation.retention_days`).
- Descifrado autenticado via `ENCRYPTION_SERVICE_P1` (`/internal/v1/encryption/decrypt`) con AAD `conversation_id|sender_id|key_version|message_payload`.
- Auditoria de consultas y denegaciones en `AUDIT_SERVICE_P1` (`/api/v1/audit/events`).
- Observabilidad completa: logs JSON estructurados (`RotatingFileHandler`, 14 campos obligatorios y enmascaramiento), `/health/live`, `/health/ready` y `/metrics`.

## Configuracion y ejecucion local (sin contenedores)
1. Copie `.env.example` a `.env` y configure certificados TLS/mTLS, URLs internas, `SERVICE_AUTH_TOKEN` y `CURSOR_HMAC_SECRET`.
2. Prepare el entorno virtual:
   - Linux: `./scripts/setup_linux.sh`
   - Windows: `.\scripts\setup_windows.ps1`
3. Valide e inicie el servicio:
   - Linux: `./scripts/start_linux.sh`
   - Windows: `.\scripts\start_windows.ps1`
4. Verifique salud:
   - `python scripts/health_check.py`

## Endpoints expuestos
- `GET /api/v1/history/conversations`
- `GET /api/v1/history/conversations/{conversation_id}`
- `GET /api/v1/history/conversations/{conversation_id}/messages`
- `GET /health/live`
- `GET /health/ready`
- `GET /metrics`
