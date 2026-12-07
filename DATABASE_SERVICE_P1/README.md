# DATABASE_SERVICE_P1

Microservicio interno de persistencia de dominio sobre Oracle Database 19c (Thin Mode) para `chat_distribuido_p1`.

## Responsabilidades
- Centralizar el acceso a datos mediante endpoints REST de dominio bajo `/internal/v1/db/...`.
- Usar exclusivamente `oracledb` en modo Thin con pool de conexiones, `call_timeout`, bind variables y transacciones explícitas (`commit`/`rollback`).
- Proveer `InMemoryDatabaseBackend` (`DB_BACKEND=memory`) para pruebas aisladas sin instancia Oracle.
- Exigir autenticación servicio-a-servicio RS256 (`X-Service-Token`) con validación `iss`, `aud`, `exp`, `iat` y caché anti-replay `jti`.
- Prohibir explícitamente cualquier endpoint de SQL crudo o ejecución de comandos.

## Configuración
1. Copie `.env.example` a `.env` y complete las variables reales.
2. Verifique el entorno con `python scripts/validate_environment.py`.
3. Ejecute `python run.py` (puerto por defecto `8007`).

## Endpoints principales
- Usuarios: `/internal/v1/db/users`, `/internal/v1/db/users/search`, `/internal/v1/db/users/by-username/{username}`, `/internal/v1/db/users/{user_id}`
- Contactos y bloqueos: `/internal/v1/db/contacts`, `/internal/v1/db/blocks`
- Autenticación: `/internal/v1/db/auth/credentials`, `/internal/v1/db/auth/sessions`, `/internal/v1/db/auth/refresh-tokens`
- Conversaciones y mensajes: `/internal/v1/db/conversations`, `/internal/v1/db/messages`, `/internal/v1/db/history/conversations/{conversation_id}/messages`
- Auditoría y metadatos de cifrado: `/internal/v1/db/audit/events`, `/internal/v1/db/audit/latest-hash`, `/internal/v1/db/encryption/keys`
- Salud y métricas: `/health/live`, `/health/ready`, `/metrics`
