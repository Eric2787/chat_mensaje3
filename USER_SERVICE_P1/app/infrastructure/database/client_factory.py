"""Fabrica de ciclo de vida para clientes HTTP de infraestructura."""

from __future__ import annotations

from dataclasses import dataclass

from app.infrastructure.clients.audit_client import AuditHttpClient
from app.infrastructure.clients.circuit_breaker import CircuitBreaker
from app.infrastructure.clients.database_client import DatabaseHttpClient
from app.infrastructure.logging.logger import StructuredLogger
from settings import Settings


@dataclass(slots=True)
class InfrastructureClients:
    """Agrupa los clientes HTTP compartidos por la aplicacion."""

    database_client: DatabaseHttpClient
    audit_client: AuditHttpClient

    async def close(self) -> None:
        """Cierra ordenadamente las sesiones HTTPX."""
        await self.database_client.close()
        await self.audit_client.close()


def create_infrastructure_clients(
    *,
    settings: Settings,
    logger: StructuredLogger,
) -> InfrastructureClients:
    """Inicializa clientes HTTPX con TLS/mTLS y circuit breakers configurados."""
    internal_token = settings.INTERNAL_SERVICE_TOKEN.get_secret_value()
    database_client = DatabaseHttpClient(
        base_url=str(settings.DATABASE_SERVICE_URL),
        service_token=internal_token,
        timeout_seconds=settings.HTTP_CLIENT_TIMEOUT_SECONDS,
        max_retries=settings.HTTP_CLIENT_MAX_RETRIES,
        ca_cert_path=settings.HTTP_CLIENT_CA_CERT_PATH,
        client_cert_path=settings.HTTP_CLIENT_CERT_PATH,
        client_key_path=settings.HTTP_CLIENT_KEY_PATH,
        circuit_breaker=CircuitBreaker(
            name="DATABASE_SERVICE_P1",
            failure_threshold=settings.CIRCUIT_BREAKER_FAILURE_THRESHOLD,
            recovery_timeout_seconds=settings.CIRCUIT_BREAKER_RECOVERY_SECONDS,
        ),
    )
    audit_client = AuditHttpClient(
        base_url=str(settings.AUDIT_SERVICE_URL),
        service_name=settings.SERVICE_NAME,
        service_instance_id=settings.SERVICE_INSTANCE_ID,
        service_token=internal_token,
        logger=logger,
        timeout_seconds=settings.HTTP_CLIENT_TIMEOUT_SECONDS,
        ca_cert_path=settings.HTTP_CLIENT_CA_CERT_PATH,
        client_cert_path=settings.HTTP_CLIENT_CERT_PATH,
        client_key_path=settings.HTTP_CLIENT_KEY_PATH,
        circuit_breaker=CircuitBreaker(
            name="AUDIT_SERVICE_P1",
            failure_threshold=settings.CIRCUIT_BREAKER_FAILURE_THRESHOLD,
            recovery_timeout_seconds=settings.CIRCUIT_BREAKER_RECOVERY_SECONDS,
        ),
    )
    return InfrastructureClients(database_client=database_client, audit_client=audit_client)
