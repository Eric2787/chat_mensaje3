"""Dependencias FastAPI inyectables de AUTHENTICATION_SERVICE_P1."""

from __future__ import annotations

from fastapi import Depends, Header, Request

from app.application.services.auth_service import AuthenticationService
from app.domain.exceptions.auth_exceptions import (
    TokenExpiredOrInvalidError,
    UnauthorizedServiceError,
)
from app.domain.repositories.auth_repository import AuthRepository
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


def get_jwt_provider(request: Request) -> RS256JwtProvider:
    """Obtiene el proveedor JWT RS256."""
    return request.app.state.jwt_provider


def get_rate_limiter(request: Request) -> SlidingWindowRateLimiter:
    """Obtiene el limitador de tasa deslizante."""
    return request.app.state.rate_limiter


def get_auth_service(
    settings: Settings = Depends(get_app_settings),
    repository: AuthRepository = Depends(get_auth_repository),
    audit_client: AuditServiceClient = Depends(get_audit_client),
    password_hasher: Argon2PasswordService = Depends(get_password_hasher),
    jwt_provider: RS256JwtProvider = Depends(get_jwt_provider),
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
    jwt_provider: RS256JwtProvider = Depends(get_jwt_provider),
    repository: AuthRepository = Depends(get_auth_repository),
) -> AccessTokenClaims:
    """Valida Bearer JWT RS256 y comprueba que la sesion no haya sido revocada."""
    if not authorization or not authorization.startswith("Bearer "):
        raise TokenExpiredOrInvalidError("Cabecera Authorization Bearer requerida.")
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


def verify_internal_service_caller(
    x_service_token: str | None = Header(default=None, alias="X-Service-Token"),
    settings: Settings = Depends(get_app_settings),
) -> None:
    """Autentica llamadas entre servicios mediante X-Service-Token."""
    expected = settings.SERVICE_CLIENT_SECRET.get_secret_value()
    if not verify_service_token(x_service_token, expected):
        raise UnauthorizedServiceError("X-Service-Token ausente o invalido.")
