"""Objetos consulta para operaciones de lectura en DATABASE_SERVICE_P1."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SearchUsersQuery:
    """Consulta paginada de busqueda de usuarios."""

    query: str
    limit: int
    offset: int


@dataclass(frozen=True)
class AuditEventsQuery:
    """Consulta filtrada de eventos de auditoria."""

    service_name: str | None = None
    actor_id: str | None = None
    action: str | None = None
    resource_type: str | None = None
    result: str | None = None
    correlation_id: str | None = None
    limit: int = 100
    offset: int = 0
