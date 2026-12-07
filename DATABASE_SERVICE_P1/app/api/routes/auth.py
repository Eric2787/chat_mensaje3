"""Rutas de dominio para credenciales, sesiones y refresh tokens (/internal/v1/db/auth/...)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.dependencies import get_database_service
from app.application.services.database_service import DatabaseApplicationService
from app.schemas.db_schemas import (
    CredentialCreateRequest,
    CredentialLoginStateRequest,
    CredentialPasswordUpdateRequest,
    CredentialResponse,
    OperationCountResponse,
    RefreshTokenCreateRequest,
    RefreshTokenResponse,
    SessionCreateRequest,
    SessionResponse,
    SessionRevokeRequest,
)
from app.security.service_auth import ServiceIdentity, require_service_auth

router = APIRouter(prefix="/internal/v1/db/auth", tags=["auth"])


@router.post("/credentials", response_model=CredentialResponse, status_code=201)
async def create_credentials(
    payload: CredentialCreateRequest,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> CredentialResponse:
    """Registra hash de contrasena y rol de usuario."""
    entity = service.create_credentials(
        user_id=payload.user_id,
        password_hash=payload.password_hash,
        role_name=payload.role_name,
        is_enabled=payload.is_enabled,
    )
    return CredentialResponse.model_validate(entity)


@router.get("/credentials/by-username/{username}", response_model=CredentialResponse)
async def get_credentials_by_username(
    username: str,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> CredentialResponse:
    """Consulta credenciales por username."""
    entity = service.get_credentials_by_username(username)
    return CredentialResponse.model_validate(entity)


@router.get("/credentials/{user_id}", response_model=CredentialResponse)
async def get_credentials_by_user_id(
    user_id: str,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> CredentialResponse:
    """Consulta credenciales por user_id."""
    entity = service.get_credentials_by_user_id(user_id)
    return CredentialResponse.model_validate(entity)


@router.patch("/credentials/{user_id}/login-state", response_model=CredentialResponse)
async def update_login_state(
    user_id: str,
    payload: CredentialLoginStateRequest,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> CredentialResponse:
    """Actualiza intentos fallidos y bloqueo temporal."""
    entity = service.update_login_state(
        user_id,
        failed_attempts=payload.failed_attempts,
        locked_until_utc=payload.locked_until_utc,
        is_enabled=payload.is_enabled,
    )
    return CredentialResponse.model_validate(entity)


@router.patch("/credentials/{user_id}/password", response_model=CredentialResponse)
async def update_password(
    user_id: str,
    payload: CredentialPasswordUpdateRequest,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> CredentialResponse:
    """Actualiza el password_hash de un usuario."""
    entity = service.update_password_hash(user_id, payload.password_hash)
    return CredentialResponse.model_validate(entity)


@router.post("/sessions", response_model=SessionResponse, status_code=201)
async def create_session(
    payload: SessionCreateRequest,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> SessionResponse:
    """Crea una nueva sesion autenticada."""
    entity = service.create_session(
        session_id=payload.session_id,
        user_id=payload.user_id,
        token_family_id=payload.token_family_id,
        source_ip=payload.source_ip,
        user_agent=payload.user_agent,
        expires_at_utc=payload.expires_at_utc,
    )
    return SessionResponse.model_validate(entity)


@router.get("/sessions/{session_id}", response_model=SessionResponse)
async def get_session(
    session_id: str,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> SessionResponse:
    """Consulta una sesion por SESSION_ID."""
    entity = service.get_session(session_id)
    return SessionResponse.model_validate(entity)


@router.post("/sessions/{session_id}/revoke", response_model=SessionResponse)
async def revoke_session(
    session_id: str,
    payload: SessionRevokeRequest | None = None,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> SessionResponse:
    """Revoca una sesion especifica."""
    reason = payload.reason if payload else "REVOKED"
    entity = service.revoke_session(session_id, reason)
    return SessionResponse.model_validate(entity)


@router.post("/sessions/revoke-all/{user_id}", response_model=OperationCountResponse)
async def revoke_all_sessions(
    user_id: str,
    payload: SessionRevokeRequest | None = None,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> OperationCountResponse:
    """Revoca todas las sesiones activas de un usuario."""
    reason = payload.reason if payload else "REVOKE_ALL"
    count = service.revoke_all_sessions(user_id, reason)
    return OperationCountResponse(affected_count=count)


@router.post("/refresh-tokens", response_model=RefreshTokenResponse, status_code=201)
async def create_refresh_token(
    payload: RefreshTokenCreateRequest,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> RefreshTokenResponse:
    """Registra un nuevo refresh token rotativo."""
    entity = service.create_refresh_token(
        token_id=payload.token_id,
        session_id=payload.session_id,
        user_id=payload.user_id,
        token_family_id=payload.token_family_id,
        token_hash_sha256=payload.token_hash_sha256,
        parent_token_id=payload.parent_token_id,
        expires_at_utc=payload.expires_at_utc,
    )
    return RefreshTokenResponse.model_validate(entity)


@router.get("/refresh-tokens/by-hash/{token_hash}", response_model=RefreshTokenResponse)
async def get_refresh_token_by_hash(
    token_hash: str,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> RefreshTokenResponse:
    """Consulta un refresh token por su hash SHA-256."""
    entity = service.get_refresh_token_by_hash(token_hash)
    return RefreshTokenResponse.model_validate(entity)


@router.post("/refresh-tokens/{token_id}/mark-used", response_model=RefreshTokenResponse)
async def mark_refresh_token_used(
    token_id: str,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> RefreshTokenResponse:
    """Marca un refresh token como utilizado."""
    entity = service.mark_refresh_token_used(token_id)
    return RefreshTokenResponse.model_validate(entity)


@router.post(
    "/refresh-tokens/revoke-family/{token_family_id}",
    response_model=OperationCountResponse,
)
async def revoke_refresh_token_family(
    token_family_id: str,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> OperationCountResponse:
    """Revoca todos los refresh tokens asociados a una familia."""
    count = service.revoke_refresh_token_family(token_family_id)
    return OperationCountResponse(affected_count=count)
