# AUDIT_SERVICE_P1

Microservicio de auditoría inmutable append-only con cadena criptográfica HMAC-SHA-256 para `chat_distribuido_p1`.

## Responsabilidades
- Registrar eventos de auditoría encadenados mediante `previous_hash` y `event_hash` (`HMAC-SHA-256` sobre JSON canónico).
- Rechazar eventos que incluyan claves o patrones sensibles (contraseñas, tokens JWT, llaves privadas, secretos Oracle o mensajes en claro).
- Verificar la integridad completa de la cadena de auditoría en `GET /api/v1/audit/integrity`.
- Persistir eventos en `DATABASE_SERVICE_P1` (`AUDIT_STORAGE_BACKEND=database_service`) o en memoria aislada (`AUDIT_STORAGE_BACKEND=memory`).

## Endpoints
- `POST /api/v1/audit/events`
- `GET /api/v1/audit/events`
- `GET /api/v1/audit/integrity`
- `GET /health/live`, `GET /health/ready`, `GET /metrics`
