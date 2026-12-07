"""Contratos Pydantic para eventos de auditoria y verificacion de integridad."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.domain.value_objects.audit_types import ActorType, AuditResult


class AuditEventIngestRequest(BaseModel):
    """Peticion para registrar un evento de auditoria append-only."""

    event_id: str | None = Field(default=None, min_length=3, max_length=36)
    timestamp_utc: datetime | None = None
    service_name: str = Field(min_length=2, max_length=64)
    service_instance_id: str = Field(min_length=2, max_length=64)
    actor_id: str = Field(min_length=1, max_length=64)
    actor_type: ActorType = ActorType.USER
    action: str = Field(min_length=2, max_length=64)
    resource_type: str = Field(min_length=2, max_length=64)
    resource_id: str = Field(min_length=1, max_length=64)
    source_ip: str = Field(min_length=1, max_length=64)
    result: AuditResult
    correlation_id: str = Field(min_length=1, max_length=64)
    metadata: dict[str, Any] = Field(default_factory=dict)


class AuditEventResponse(BaseModel):
    """Respuesta de evento de auditoria encadenado con HMAC-SHA-256."""

    model_config = ConfigDict(from_attributes=True)

    sequence_no: int
    event_id: str
    timestamp_utc: datetime
    service_name: str
    service_instance_id: str
    actor_id: str
    actor_type: str
    action: str
    resource_type: str
    resource_id: str
    source_ip: str
    result: str
    correlation_id: str
    previous_hash: str
    event_hash: str
    metadata: dict[str, Any]


class AuditIntegrityResponse(BaseModel):
    """Reporte de verificacion completa de integridad de la cadena HMAC."""

    model_config = ConfigDict(from_attributes=True)

    status: str
    valid: bool
    total_events: int
    verified_events: int
    latest_hash: str
    first_tampered_index: int | None = None
    first_tampered_event_id: str | None = None
    reason: str | None = None
