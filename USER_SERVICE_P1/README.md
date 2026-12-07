# USER_SERVICE_P1

Microservicio de perfiles, busqueda, contactos, bloqueos y controles de privacidad para **chat_distribuido_p1** (despliegue nativo en Python 3.14, sin contenedores).

## Principios de diseno

- **Sin credenciales ni tokens propios**: nunca almacena contrasenas ni emite JWT; valida access tokens RS256 con la llave publica de `AUTHENTICATION_SERVICE_P1`.
- **Anti-IDOR estricto**: cada usuario solo modifica `/api/v1/users/me`, gestiona sus propios contactos y bloqueos, y respeta `privacy_searchable` y `privacy_show_status`.
- **Orden critico de rutas**: `/api/v1/users/me` y `/api/v1/users/search` se registran antes de `/api/v1/users/{user_id}`.
- **Persistencia delegada**: toda operacion se comunica con `DATABASE_SERVICE_P1` por HTTPX con TLS/mTLS, `X-Service-Token`, timeouts, reintentos idempotentes y circuit breaker, emitiendo eventos a `AUDIT_SERVICE_P1`.

## Endpoints

- `POST /api/v1/users`
- `GET /api/v1/users/me`
- `PATCH /api/v1/users/me`
- `GET /api/v1/users/search`
- `GET /api/v1/users/{user_id}`
- `PATCH /api/v1/users/{user_id}/activation`
- `POST /api/v1/contacts/{user_id}`
- `DELETE /api/v1/contacts/{user_id}`
- `GET /api/v1/contacts`
- `POST /api/v1/blocked-users/{user_id}`
- `DELETE /api/v1/blocked-users/{user_id}`
- `GET /health/live`
- `GET /health/ready`
- `GET /metrics`

## Configuracion y ejecucion

1. Ejecute `scripts/setup_windows.ps1` o `scripts/setup_linux.sh`.
2. Configure `.env` desde `.env.example` o `config/service.env.example` y coloque `jwt_public.pem` en `certs/`.
3. Valide con `python scripts/validate_environment.py`.
4. Inicie con `scripts/start_windows.ps1` o `scripts/start_linux.sh` (puerto por defecto `8002`).
