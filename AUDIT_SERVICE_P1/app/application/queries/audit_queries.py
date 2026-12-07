"""Objetos consulta para eventos de auditoria e integridad."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ListAuditEventsQuery:
    """Consulta filtrada y paginada de eventos de auditoria."""

    service_name: str | None = None
    actor_id: str | None = None
    action: str | None = None
    resource_type: str | None = None
    result: str | None = None
    correlation_id: str | None = None
    limit: int = 100
    offset: int = 0
