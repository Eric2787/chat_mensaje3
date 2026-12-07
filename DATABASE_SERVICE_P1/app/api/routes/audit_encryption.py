"""Rutas de dominio para auditoria append-only y metadatos de cifrado."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import get_database_service
from app.application.queries.db_queries import AuditEventsQuery
from app.application.services.database_service import DatabaseApplicationService
from app.schemas.db_schemas import (
    AuditEventCreateRequest,
    AuditEventResponse,
    EncryptionKeyMetadataResponse,
    EncryptionKeyRotateRequest,
    LatestAuditHashResponse,
)
from app.security.service_auth import ServiceIdentity, require_service_auth

router = APIRouter(prefix="/internal/v1/db", tags=["audit_encryption"])


@router.post("/audit/events", response_model=AuditEventResponse, status_code=201)
async def append_audit_event(
    payload: AuditEventCreateRequest,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> AuditEventResponse:
    """Inserta un evento de auditoria append-only."""
    entity = service.append_audit_event(payload.model_dump())
    return AuditEventResponse.model_validate(entity)


@router.get("/audit/events", response_model=list[AuditEventResponse])
async def list_audit_events(
    service_name: str | None = Query(default=None, max_length=64),
    actor_id: str | None = Query(default=None, max_length=64),
    action: str | None = Query(default=None, max_length=64),
    resource_type: str | None = Query(default=None, max_length=64),
    result: str | None = Query(default=None, max_length=32),
    correlation_id: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=100, ge=1, le=5000),
    offset: int = Query(default=0, ge=0),
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> list[AuditEventResponse]:
    """Consulta eventos de auditoria ordenados por secuencia."""
    items = service.list_audit_events(
        AuditEventsQuery(
            service_name=service_name,
            actor_id=actor_id,
            action=action,
            resource_type=resource_type,
            result=result,
            correlation_id=correlation_id,
            limit=limit,
            offset=offset,
        )
    )
    return [AuditEventResponse.model_validate(item) for item in items]


@router.get("/audit/latest-hash", response_model=LatestAuditHashResponse)
async def get_latest_audit_hash(
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> LatestAuditHashResponse:
    """Obtiene el hash mas reciente de la cadena de auditoria."""
    return LatestAuditHashResponse(latest_hash=service.get_latest_audit_hash())


@router.get("/encryption/keys", response_model=list[EncryptionKeyMetadataResponse])
async def list_encryption_keys(
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> list[EncryptionKeyMetadataResponse]:
    """Lista metadatos de versiones de claves (sin secretos)."""
    items = service.list_encryption_keys()
    return [EncryptionKeyMetadataResponse.model_validate(item) for item in items]


@router.post(
    "/encryption/keys/rotate",
    response_model=list[EncryptionKeyMetadataResponse],
    status_code=201,
)
async def rotate_encryption_keys(
    payload: EncryptionKeyRotateRequest,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> list[EncryptionKeyMetadataResponse]:
    """Registra una nueva version de clave activa marcando las anteriores como DECRYPT_ONLY."""
    items = service.rotate_encryption_keys(payload.new_key_version, payload.purposes)
    return [EncryptionKeyMetadataResponse.model_validate(item) for item in items]
