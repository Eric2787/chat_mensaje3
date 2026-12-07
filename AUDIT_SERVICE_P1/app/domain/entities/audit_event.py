"""Entidades de evento encadenado y reporte de integridad."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass
class AuditEventEntity:
    """Evento inmutable de auditoria con enlace HMAC-SHA-256."""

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


@dataclass(frozen=True)
class IntegrityVerificationReport:
    """Resultado de verificacion completa de la cadena HMAC de auditoria."""

    status: str
    valid: bool
    total_events: int
    verified_events: int
    latest_hash: str
    first_tampered_index: int | None = None
    first_tampered_event_id: str | None = None
    reason: str | None = None
