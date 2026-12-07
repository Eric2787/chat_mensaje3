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


def get_jwt_verifier(request: Request) -> RS256JwtVerifier:
    """Retorna el verificador RS256 de llave publica."""
    return request.app.state.jwt_verifier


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
    verifier: RS256JwtVerifier = Depends(get_jwt_verifier),
) -> AuthenticatedPrincipal:
    """Extrae y verifica el JWT RS256 Bearer del usuario autenticado."""
    if not authorization or not authorization.startswith("Bearer "):
        raise TokenInvalidError("Cabecera Authorization Bearer requerida.")
    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        raise TokenInvalidError("Token Bearer vacio.")
    principal = verifier.verify_token(token)
    request.state.actor_id = principal.user_id
    return principal


def get_user_or_service_caller(
    request: Request,
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_service_token: str | None = Header(default=None, alias="X-Service-Token"),
    verifier: RS256JwtVerifier = Depends(get_jwt_verifier),
    settings: Settings = Depends(get_app_settings),
) -> CallerContext:
    """Autoriza creacion de perfil por servicio interno autenticado o usuario con JWT."""
    if x_service_token is not None:
        expected = settings.SERVICE_CLIENT_SECRET.get_secret_value()
        if verify_service_token(x_service_token, expected):
            request.state.actor_id = "internal-service"
            return CallerContext(
                actor_id="internal-service",
                role=None,
                is_internal_service=True,
            )
        raise TokenInvalidError("X-Service-Token invalido.")

    principal = get_current_principal(
        request=request,
        authorization=authorization,
        verifier=verifier,
    )
    return CallerContext(
        actor_id=principal.user_id,
        role=principal.role,
        is_internal_service=False,
    )
