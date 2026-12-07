"""Clientes HTTP hacia servicios internos dependientes."""

from app.infrastructure.clients.audit_client import AuditEventPayload, AuditHttpClient, AuditServiceClient
from app.infrastructure.clients.circuit_breaker import CircuitBreaker, CircuitState
from app.infrastructure.clients.database_client import DatabaseHttpClient

__all__ = [
    "AuditEventPayload",
    "AuditHttpClient",
    "AuditServiceClient",
    "CircuitBreaker",
    "CircuitState",
    "DatabaseHttpClient",
]
