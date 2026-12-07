"""Adaptadores de AuditRepository para modo memory y database_service."""

from __future__ import annotations

from app.domain.entities.audit_event import AuditEventEntity
from app.domain.repositories.audit_repository import AuditRepository
from app.infrastructure.clients.database_client import DatabaseAuditClient
from app.infrastructure.database.in_memory_audit_store import InMemoryAuditStore


class InMemoryAuditRepository(AuditRepository):
    """Repositorio append-only en memoria para pruebas aisladas."""

    def __init__(self, store: InMemoryAuditStore) -> None:
        """Inicializa con instancia de InMemoryAuditStore."""
        self._store = store

    def health_check(self) -> bool:
        """Retorna True indicando disponibilidad del almacenamiento en memoria."""
        return True

    def get_latest_hash(self) -> str:
        """Obtiene ultimo hash."""
        return self._store.get_latest_hash()

    def append_event(self, event: AuditEventEntity) -> AuditEventEntity:
        """Inserta evento append-only."""
        return self._store.append(event)

    def list_events(
        self,
        *,
        service_name: str | None = None,
        actor_id: str | None = None,
        action: str | None = None,
        resource_type: str | None = None,
        result: str | None = None,
        correlation_id: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[AuditEventEntity]:
        """Lista eventos filtrados."""
        return self._store.list_events(
            service_name=service_name,
            actor_id=actor_id,
            action=action,
            resource_type=resource_type,
            result=result,
            correlation_id=correlation_id,
            limit=limit,
            offset=offset,
        )


class RemoteDatabaseAuditRepository(AuditRepository):
    """Repositorio remoto respaldado por DATABASE_SERVICE_P1."""

    def __init__(self, client: DatabaseAuditClient) -> None:
        """Inicializa con cliente HTTP autenticado."""
        self._client = client

    def health_check(self) -> bool:
        """Verifica disponibilidad de DATABASE_SERVICE_P1."""
        return self._client.health_check()

    def get_latest_hash(self) -> str:
        """Consulta el ultimo hash en DATABASE_SERVICE_P1."""
        return self._client.get_latest_hash()

    def append_event(self, event: AuditEventEntity) -> AuditEventEntity:
        """Envia evento append-only a DATABASE_SERVICE_P1."""
        return self._client.append_event(event)

    def list_events(
        self,
        *,
        service_name: str | None = None,
        actor_id: str | None = None,
        action: str | None = None,
        resource_type: str | None = None,
        result: str | None = None,
        correlation_id: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[AuditEventEntity]:
        """Consulta eventos desde DATABASE_SERVICE_P1."""
        return self._client.list_events(
            service_name=service_name,
            actor_id=actor_id,
            action=action,
            resource_type=resource_type,
            result=result,
            correlation_id=correlation_id,
            limit=limit,
            offset=offset,
        )
