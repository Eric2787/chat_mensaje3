"""Dependencias FastAPI inyectables de USER_SERVICE_P1."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, Header, Request

from app.application.services.user_service import UserApplicationService
from app.domain.exceptions.user_exceptions import TokenInvalidError
from app.domain.repositories.user_repository import UserRepository
from app.domain.value_objects.role import Role
from app.infrastructure.clients.audit_client import AuditServiceClient
from app.security.jwt_verifier import AuthenticatedPrincipal, RS256JwtVerifier
from app.security.service_auth import verify_service_token
from settings import Settings


@dataclass(frozen=True, slots=True)
class CallerContext:
    """Contexto de invocacion para creacion de usuario (JWT de usuario o servicio interno)."""

    actor_id: str
    role: Role | None
    is_internal_service: bool


def get_app_settings(request: Request) -> Settings:
    """Retorna la configuracion del servicio."""
    return request.app.state.settings


def get_user_repository(request: Request) -> UserRepository:
    """Retorna el repositorio de usuarios (inyectable en pruebas)."""
    return request.app.state.user_repository


def get_audit_client(request: Request) -> AuditServiceClient:
    """Retorna el cliente de auditoria."""
    return request.app.state.audit_client


def get_jwt_verifier(request: Request) -> RS256JwtVerifier | None:
    """Retorna el verificador RS256 si esta habilitado."""
    return getattr(request.app.state, "jwt_verifier", None)


def get_user_service(
    settings: Settings = Depends(get_app_settings),
    repository: UserRepository = Depends(get_user_repository),
    audit_client: AuditServiceClient = Depends(get_audit_client),
) -> UserApplicationService:
    """Construye UserApplicationService con sus dependencias."""
    return UserApplicationService(
        repository=repository,
        audit_client=audit_client,
        search_max_limit=settings.SEARCH_MAX_LIMIT,
    )


def get_current_principal(
    request: Request,
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_actor_id: str | None = Header(default=None, alias="X-Actor-ID"),
    x_actor_role: str = Header(default="USER", alias="X-Actor-Role"),
    x_session_id: str = Header(default="direct-session", alias="X-Session-ID"),
    verifier: RS256JwtVerifier | None = Depends(get_jwt_verifier),
) -> AuthenticatedPrincipal:
    """Extrae identidad via Bearer JWT (si esta activo) o cabeceras confiables del Gateway."""
    if verifier is not None and authorization and authorization.startswith("Bearer "):
        token = authorization.removeprefix("Bearer ").strip()
        if not token:
            raise TokenInvalidError("Token Bearer vacio.")
        principal = verifier.verify_token(token)
        request.state.actor_id = principal.user_id
        return principal

    actor_id = (x_actor_id or "").strip() if isinstance(x_actor_id, str) else ""
    if not actor_id:
        raise TokenInvalidError("Cabecera X-Actor-ID requerida.")
    raw_role = x_actor_role if isinstance(x_actor_role, str) else "USER"
    try:
        role_val = Role(raw_role.strip().upper())
    except ValueError:
        role_val = Role.USER
    session_id = (
        (x_session_id.strip() or "direct-session")
        if isinstance(x_session_id, str)
        else "direct-session"
    )
    request.state.actor_id = actor_id
    return AuthenticatedPrincipal(
        user_id=actor_id,
        role=role_val,
        session_id=session_id,
        jti="tokenless",
    )


def get_user_or_service_caller(
    request: Request,
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_actor_id: str | None = Header(default=None, alias="X-Actor-ID"),
    x_actor_role: str = Header(default="USER", alias="X-Actor-Role"),
    x_session_id: str = Header(default="direct-session", alias="X-Session-ID"),
    x_source_service: str | None = Header(default=None, alias="X-Source-Service"),
    x_service_token: str | None = Header(default=None, alias="X-Service-Token"),
    verifier: RS256JwtVerifier | None = Depends(get_jwt_verifier),
    settings: Settings = Depends(get_app_settings),
) -> CallerContext:
    """Autoriza creacion de perfil por servicio interno o actor propagado por Gateway."""
    expected = settings.SERVICE_CLIENT_SECRET.get_secret_value().strip()
    if x_service_token is not None and expected:
        if verify_service_token(x_service_token, expected):
            request.state.actor_id = "internal-service"
            return CallerContext(
                actor_id="internal-service",
                role=None,
                is_internal_service=True,
            )
        raise TokenInvalidError("X-Service-Token invalido.")

    if x_source_service and not (x_actor_id or "").strip():
        caller = x_source_service.strip()
        request.state.actor_id = caller
        return CallerContext(
            actor_id=caller,
            role=None,
            is_internal_service=True,
        )

    principal = get_current_principal(
        request=request,
        authorization=authorization,
        x_actor_id=x_actor_id,
        x_actor_role=x_actor_role,
        x_session_id=x_session_id,
        verifier=verifier,
    )
    return CallerContext(
        actor_id=principal.user_id,
        role=principal.role,
        is_internal_service=False,
    )
