"""Dependencias FastAPI inyectables de AUTHENTICATION_SERVICE_P1."""

from __future__ import annotations

from fastapi import Depends, Header, Request

from app.application.services.auth_service import AuthenticationService
from app.domain.exceptions.auth_exceptions import (
    TokenExpiredOrInvalidError,
    UnauthorizedServiceError,
)
from app.domain.repositories.auth_repository import AuthRepository
from app.domain.value_objects.role import Role
from app.infrastructure.clients.audit_client import AuditServiceClient
from app.security.jwt_provider import AccessTokenClaims, RS256JwtProvider
from app.security.password_hasher import Argon2PasswordService
from app.security.rate_limiter import SlidingWindowRateLimiter
from app.security.service_auth import verify_service_token
from app.utils.datetime_utils import utc_now
from settings import Settings


def get_app_settings(request: Request) -> Settings:
    """Obtiene la configuracion asociada al estado de la aplicacion."""
    return request.app.state.settings


def get_auth_repository(request: Request) -> AuthRepository:
    """Obtiene el repositorio de autenticacion (inyectable/mockeable en tests)."""
    return request.app.state.auth_repository


def get_audit_client(request: Request) -> AuditServiceClient:
    """Obtiene el cliente de auditoria."""
    return request.app.state.audit_client


def get_password_hasher(request: Request) -> Argon2PasswordService:
    """Obtiene el servicio Argon2id."""
    return request.app.state.password_hasher


def get_jwt_provider(request: Request) -> RS256JwtProvider | None:
    """Obtiene el proveedor JWT RS256 si esta habilitado."""
    return getattr(request.app.state, "jwt_provider", None)


def get_rate_limiter(request: Request) -> SlidingWindowRateLimiter:
    """Obtiene el limitador de tasa deslizante."""
    return request.app.state.rate_limiter


def get_auth_service(
    settings: Settings = Depends(get_app_settings),
    repository: AuthRepository = Depends(get_auth_repository),
    audit_client: AuditServiceClient = Depends(get_audit_client),
    password_hasher: Argon2PasswordService = Depends(get_password_hasher),
    jwt_provider: RS256JwtProvider | None = Depends(get_jwt_provider),
    rate_limiter: SlidingWindowRateLimiter = Depends(get_rate_limiter),
) -> AuthenticationService:
    """Construye AuthenticationService con dependencias inyectadas."""
    return AuthenticationService(
        repository=repository,
        audit_client=audit_client,
        password_hasher=password_hasher,
        jwt_provider=jwt_provider,
        rate_limiter=rate_limiter,
        max_failed_attempts=settings.MAX_FAILED_ATTEMPTS,
        lockout_minutes=settings.LOCKOUT_MINUTES,
        refresh_token_expire_days=settings.REFRESH_TOKEN_EXPIRE_DAYS,
    )


async def get_current_claims(
    request: Request,
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_actor_id: str | None = Header(default=None, alias="X-Actor-ID"),
    x_actor_role: str = Header(default="USER", alias="X-Actor-Role"),
    x_session_id: str = Header(default="direct-session", alias="X-Session-ID"),
    x_source_service: str = Header(default="GATEWAY_SERVICE_P1", alias="X-Source-Service"),
    jwt_provider: RS256JwtProvider | None = Depends(get_jwt_provider),
    repository: AuthRepository = Depends(get_auth_repository),
) -> AccessTokenClaims:
    """Resuelve identidad via Bearer JWT (si esta activo) o cabeceras confiables del Gateway."""
    if jwt_provider is not None and authorization and authorization.startswith("Bearer "):
        token = authorization.removeprefix("Bearer ").strip()
        if not token:
            raise TokenExpiredOrInvalidError("Token Bearer vacio.")

        claims = jwt_provider.verify_access_token(token)
        correlation_id = getattr(request.state, "correlation_id", "none")
        session = await repository.get_session(
            session_id=claims.sid,
            correlation_id=correlation_id,
        )
        if session is None or session.revoked or session.expires_at_utc <= utc_now():
            raise TokenExpiredOrInvalidError("La sesion del token ha sido revocada o expiro.")

        request.state.actor_id = claims.sub
        return claims

    actor_id = (x_actor_id or "").strip()
    if not actor_id:
        raise TokenExpiredOrInvalidError("Cabecera X-Actor-ID requerida.")
    try:
        role_val = Role(x_actor_role.strip().upper())
    except ValueError:
        role_val = Role.USER
    now_ts = int(utc_now().timestamp())
    request.state.actor_id = actor_id
    return AccessTokenClaims(
        sub=actor_id,
        role=role_val,
        sid=(x_session_id or "direct-session").strip() or "direct-session",
        jti="tokenless",
        iss=x_source_service,
        aud="chat_distribuido_p1",
        iat=now_ts,
        exp=now_ts + 3600,
    )


def verify_internal_service_caller(
    x_service_token: str | None = Header(default=None, alias="X-Service-Token"),
    settings: Settings = Depends(get_app_settings),
) -> None:
    """Autentica llamadas entre servicios; en modo sin tokens permite el trafico interno."""
    expected = settings.SERVICE_CLIENT_SECRET.get_secret_value().strip()
    if not expected:
        return None
    if not verify_service_token(x_service_token, expected):
        raise UnauthorizedServiceError("X-Service-Token ausente o invalido.")
    return None
