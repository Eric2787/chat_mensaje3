"""Rutas de auditoria inmutable (/api/v1/audit/events, /api/v1/audit/integrity)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import get_audit_service
from app.application.commands.audit_commands import AppendAuditEventCommand
from app.application.queries.audit_queries import ListAuditEventsQuery
from app.application.services.audit_service import AuditApplicationService
from app.schemas.audit_schemas import (
    AuditEventIngestRequest,
    AuditEventResponse,
    AuditIntegrityResponse,
)
from app.security.service_auth import ServiceIdentity, require_service_auth

router = APIRouter(prefix="/api/v1/audit", tags=["audit"])


@router.post("/events", response_model=AuditEventResponse, status_code=201)
async def ingest_audit_event(
    payload: AuditEventIngestRequest,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: AuditApplicationService = Depends(get_audit_service),
) -> AuditEventResponse:
    """Registra un evento de auditoria append-only encadenado con HMAC-SHA-256."""
    entity = service.append_event(
        AppendAuditEventCommand(
            event_id=payload.event_id or str(uuid.uuid4()),
            timestamp_utc=payload.timestamp_utc or datetime.now(UTC),
            service_name=payload.service_name,
            service_instance_id=payload.service_instance_id,
            actor_id=payload.actor_id,
            actor_type=payload.actor_type.value,
            action=payload.action,
            resource_type=payload.resource_type,
            resource_id=payload.resource_id,
            source_ip=payload.source_ip,
            result=payload.result.value,
            correlation_id=payload.correlation_id,
            metadata=payload.metadata,
        )
    )
    return AuditEventResponse.model_validate(entity)


@router.get("/events", response_model=list[AuditEventResponse])
async def list_audit_events(
    service_name: str | None = Query(default=None, max_length=64),
    actor_id: str | None = Query(default=None, max_length=64),
    action: str | None = Query(default=None, max_length=64),
    resource_type: str | None = Query(default=None, max_length=64),
    result: str | None = Query(default=None, max_length=32),
    correlation_id: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: AuditApplicationService = Depends(get_audit_service),
) -> list[AuditEventResponse]:
    """Consulta eventos de auditoria con filtros opcionales."""
    events = service.list_events(
        ListAuditEventsQuery(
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
    return [AuditEventResponse.model_validate(item) for item in events]


@router.get("/integrity", response_model=AuditIntegrityResponse)
async def verify_audit_integrity(
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: AuditApplicationService = Depends(get_audit_service),
) -> AuditIntegrityResponse:
    """Recalcula la cadena HMAC-SHA-256 completa y reporta cualquier manipulacion."""
    report = service.verify_integrity()
    return AuditIntegrityResponse.model_validate(report)
