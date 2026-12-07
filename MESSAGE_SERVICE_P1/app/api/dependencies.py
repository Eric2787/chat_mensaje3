"""Inyeccion de dependencias y contenedor de servicios de MESSAGE_SERVICE_P1."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, Header, Request

from app.application.services.conversation_service import ConversationApplicationService
from app.application.services.message_service import MessageApplicationService
from app.application.services.websocket_manager import WebSocketConnectionManager
from app.infrastructure.clients.audit_client import AuditServiceClient
from app.infrastructure.clients.database_client import DatabaseServiceClient
from app.infrastructure.clients.encryption_client import EncryptionServiceClient
from app.infrastructure.repositories import (
    HttpConversationRepository,
    HttpMessageRepository,
)
from app.security.jwt_auth import AuthenticatedUser, JwtTokenVerifier
from app.utils.correlation import actor_id_ctx, get_correlation_id, get_source_ip
from settings import Settings


@dataclass(slots=True)
class ServiceContainer:
    """Contenedor de clientes HTTPX, repositorios y servicios de aplicacion."""

    settings: Settings
    jwt_verifier: JwtTokenVerifier
    db_client: DatabaseServiceClient
    encryption_client: EncryptionServiceClient
    audit_client: AuditServiceClient
    ws_manager: WebSocketConnectionManager
    conversation_service: ConversationApplicationService
    message_service: MessageApplicationService

    @classmethod
    def build(cls, settings: Settings) -> ServiceContainer:
        """Instancia el grafo completo de dependencias del microservicio."""
        jwt_verifier = JwtTokenVerifier(settings)
        db_client = DatabaseServiceClient(settings)
        encryption_client = EncryptionServiceClient(settings)
        audit_client = AuditServiceClient(settings)
        ws_manager = WebSocketConnectionManager(
            max_connections_per_user=settings.ws_max_connections_per_user
        )

        conversation_repo = HttpConversationRepository(db_client)
        message_repo = HttpMessageRepository(db_client)

        conversation_service = ConversationApplicationService(
            conversation_repo=conversation_repo,
            audit_client=audit_client,
            settings=settings,
        )
        message_service = MessageApplicationService(
            conversation_repo=conversation_repo,
            message_repo=message_repo,
            encryption_client=encryption_client,
            audit_client=audit_client,
            ws_manager=ws_manager,
            settings=settings,
        )

        return cls(
            settings=settings,
            jwt_verifier=jwt_verifier,
            db_client=db_client,
            encryption_client=encryption_client,
            audit_client=audit_client,
            ws_manager=ws_manager,
            conversation_service=conversation_service,
            message_service=message_service,
        )

    async def close(self) -> None:
        """Libera los clientes HTTPX al apagar la aplicacion."""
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
    """Autentica al usuario mediante JWT Bearer y actualiza actor_id en contexto."""
    user = container.jwt_verifier.verify_bearer_header(authorization)
    actor_id_ctx.set(user.user_id)
    return user


def get_conversation_service(
    container: ServiceContainer = Depends(get_container),
) -> ConversationApplicationService:
    """Provee el servicio de conversaciones."""
    return container.conversation_service


def get_message_service(
    container: ServiceContainer = Depends(get_container),
) -> MessageApplicationService:
    """Provee el servicio de mensajeria."""
    return container.message_service


def get_ws_manager(
    container: ServiceContainer = Depends(get_container),
) -> WebSocketConnectionManager:
    """Provee el gestor de conexiones WebSocket."""
    return container.ws_manager


def get_request_trace_context() -> tuple[str, str]:
    """Devuelve (correlation_id, source_ip) del contexto actual."""
    return get_correlation_id(), get_source_ip()
