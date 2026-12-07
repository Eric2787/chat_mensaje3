# AUTHENTICATION_SERVICE_P1

Microservicio de autenticacion y gestion de sesiones para **chat_distribuido_p1** (despliegue nativo en Python 3.14, sin contenedores).

## Capacidades principales

- **Argon2id** (`argon2-cffi`, `time_cost=3`, `memory_cost=65536`, `parallelism=4`) para hashing seguro de contrasenas.
- **JWT asimetricos RS256** (`PyJWT` + `cryptography`) con claims `iss`, `aud`, `sub`, `role`, `jti`, `sid`, `exp`, `iat` y expiracion corta configurable (15 minutos por defecto).
- **Refresh tokens rotativos** opacos almacenados como digest SHA-256 via `DATABASE_SERVICE_P1`, con deteccion de reuso y revocacion inmediata de toda la familia (`token_family_id`, HTTP 401 `REFRESH_TOKEN_REUSE_DETECTED`).
- **Lockout temporal y rate limiting** por ventana deslizante (`MAX_FAILED_ATTEMPTS=5`, `LOCKOUT_MINUTES=15`).
- **Observabilidad**: logs JSON estructurados con 14 campos, enmascaramiento de secretos, `RotatingFileHandler`, `/health/live`, `/health/ready` y `/metrics` (`auth_login_attempts_total`).

## Endpoints

- `POST /api/v1/auth/register`
- `POST /api/v1/auth/login`
- `POST /api/v1/auth/refresh`
- `POST /api/v1/auth/logout`
- `POST /api/v1/auth/logout-all`
- `POST /api/v1/auth/change-password`
- `POST /api/v1/auth/introspect` (requiere cabecera `X-Service-Token`)
- `GET /health/live`
- `GET /health/ready`
- `GET /metrics`

## Configuracion y ejecucion

1. Ejecute `scripts/setup_windows.ps1` o `scripts/setup_linux.sh`.
2. Configure `.env` a partir de `.env.example` o `config/service.env.example` y coloque las llaves RSA en `certs/`.
3. Valide el entorno con `python scripts/validate_environment.py`.
4. Inicie con `scripts/start_windows.ps1` o `scripts/start_linux.sh` (puerto por defecto `8001`).
