"""Inyeccion de dependencias y contenedor de servicios de HISTORY_SERVICE_P1."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, Header, Request

from app.application.services.history_service import HistoryApplicationService
from app.infrastructure.clients.audit_client import AuditServiceClient
from app.infrastructure.clients.database_client import DatabaseServiceClient
from app.infrastructure.clients.encryption_client import EncryptionServiceClient
from app.infrastructure.repositories import HttpHistoryRepository
from app.security.jwt_auth import AuthenticatedUser, JwtTokenVerifier
from app.utils.correlation import actor_id_ctx, get_correlation_id, get_source_ip
from app.utils.cursor import CursorCodec
from settings import Settings


@dataclass(slots=True)
class ServiceContainer:
    """Contenedor de clientes HTTPX, repositorios y servicio de historial."""

    settings: Settings
    jwt_verifier: JwtTokenVerifier
    db_client: DatabaseServiceClient
    encryption_client: EncryptionServiceClient
    audit_client: AuditServiceClient
    cursor_codec: CursorCodec
    history_service: HistoryApplicationService

    @classmethod
    def build(cls, settings: Settings) -> ServiceContainer:
        """Instancia el grafo completo de dependencias del microservicio."""
        jwt_verifier = JwtTokenVerifier(settings)
        db_client = DatabaseServiceClient(settings)
        encryption_client = EncryptionServiceClient(settings)
        audit_client = AuditServiceClient(settings)
        cursor_codec = CursorCodec(settings.cursor_hmac_secret.get_secret_value())

        history_repo = HttpHistoryRepository(db_client)
        history_service = HistoryApplicationService(
            history_repo=history_repo,
            encryption_client=encryption_client,
            audit_client=audit_client,
            cursor_codec=cursor_codec,
            settings=settings,
        )

        return cls(
            settings=settings,
            jwt_verifier=jwt_verifier,
            db_client=db_client,
            encryption_client=encryption_client,
            audit_client=audit_client,
            cursor_codec=cursor_codec,
            history_service=history_service,
        )

    async def close(self) -> None:
        """Cierra los clientes HTTPX al finalizar la aplicacion."""
        await self.db_client.close()
        await self.encryption_client.close()
        await self.audit_client.close()


def get_container(request: Request) -> ServiceContainer:
    """Obtiene el contenedor desde app.state."""
    return request.app.state.container


def get_current_user(
    authorization: str | None = Header(default=None, alias="Authorization"),
    container: ServiceContainer = Depends(get_container),
) -> AuthenticatedUser:
    """Autentica al usuario mediante JWT Bearer y registra actor_id en contexto."""
    user = container.jwt_verifier.verify_bearer_header(authorization)
    actor_id_ctx.set(user.user_id)
    return user


def get_history_service(
    container: ServiceContainer = Depends(get_container),
) -> HistoryApplicationService:
    """Provee el servicio de aplicacion de historial."""
    return container.history_service


def get_request_trace_context() -> tuple[str, str]:
    """Devuelve (correlation_id, source_ip) del contexto actual."""
    return get_correlation_id(), get_source_ip()
