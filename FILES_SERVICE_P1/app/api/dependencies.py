"""Inyeccion de dependencias y contenedor de servicios de FILES_SERVICE_P1."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fastapi import Depends, Header, Request

from app.application.services.file_service import FileApplicationService
from app.domain.exceptions import AuthenticationError
from app.domain.repositories import (
    AuditGateway,
    ConversationAccessRepository,
    EncryptedBlobStorage,
    FileMetadataRepository,
    KeyWrappingGateway,
)
from app.infrastructure.clients.audit_client import AuditServiceClient
from app.infrastructure.clients.database_client import DatabaseServiceClient
from app.infrastructure.clients.encryption_client import EncryptionServiceClient
from app.infrastructure.repositories import (
    HttpConversationAccessRepository,
    HttpFileMetadataRepository,
)
from app.infrastructure.storage.local_encrypted_storage import LocalEncryptedBlobStorage
from app.security.file_crypto import FileCryptoEngine
from app.security.jwt_auth import AuthenticatedUser, JwtTokenVerifier
from app.utils.correlation import actor_id_ctx, get_correlation_id, get_source_ip
from settings import Settings


@dataclass(slots=True)
class ServiceContainer:
    """Contenedor de clientes, repositorios, almacenamiento y servicio de aplicacion."""

    settings: Settings
    jwt_verifier: JwtTokenVerifier | None
    blob_storage: EncryptedBlobStorage
    file_service: FileApplicationService
    db_client: Any | None = None
    encryption_client: Any | None = None
    audit_client: Any | None = None

    @classmethod
    def build(cls, settings: Settings) -> ServiceContainer:
        """Instancia el grafo completo de dependencias del microservicio."""
        has_jwt_key = (
            bool(settings.jwt_public_key_pem and settings.jwt_public_key_pem.strip())
            or (settings.jwt_public_key_path is not None)
            or (settings.jwt_secret_key is not None)
        )
        jwt_verifier = JwtTokenVerifier(settings) if has_jwt_key else None
        db_client = DatabaseServiceClient(settings)
        encryption_client = EncryptionServiceClient(settings)
        audit_client = AuditServiceClient(settings)
        blob_storage = LocalEncryptedBlobStorage(settings.files_storage_dir)

        conversation_repo = HttpConversationAccessRepository(db_client)
        file_repo = HttpFileMetadataRepository(db_client)

        file_service = FileApplicationService(
            conversation_repo=conversation_repo,
            file_repo=file_repo,
            blob_storage=blob_storage,
            key_gateway=encryption_client,
            audit_gateway=audit_client,
            crypto_engine=FileCryptoEngine(),
            settings=settings,
        )

        return cls(
            settings=settings,
            jwt_verifier=jwt_verifier,
            blob_storage=blob_storage,
            file_service=file_service,
            db_client=db_client,
            encryption_client=encryption_client,
            audit_client=audit_client,
        )

    @classmethod
    def build_custom(
        cls,
        *,
        settings: Settings,
        conversation_repo: ConversationAccessRepository,
        file_repo: FileMetadataRepository,
        blob_storage: EncryptedBlobStorage,
        key_gateway: KeyWrappingGateway,
        audit_gateway: AuditGateway,
        db_client: Any | None = None,
        encryption_client: Any | None = None,
        audit_client: Any | None = None,
    ) -> ServiceContainer:
        """Construye contenedor con adaptadores inyectados (util para pruebas aisladas)."""
        has_jwt_key = (
            bool(settings.jwt_public_key_pem and settings.jwt_public_key_pem.strip())
            or (settings.jwt_public_key_path is not None)
            or (settings.jwt_secret_key is not None)
        )
        jwt_verifier = JwtTokenVerifier(settings) if has_jwt_key else None
        file_service = FileApplicationService(
            conversation_repo=conversation_repo,
            file_repo=file_repo,
            blob_storage=blob_storage,
            key_gateway=key_gateway,
            audit_gateway=audit_gateway,
            crypto_engine=FileCryptoEngine(),
            settings=settings,
        )
        return cls(
            settings=settings,
            jwt_verifier=jwt_verifier,
            blob_storage=blob_storage,
            file_service=file_service,
            db_client=db_client,
            encryption_client=encryption_client,
            audit_client=audit_client,
        )

    async def close(self) -> None:
        """Libera los clientes HTTPX al apagar la aplicacion."""
        for client in (self.db_client, self.encryption_client, self.audit_client):
            if client is not None and hasattr(client, "close"):
                await client.close()


def get_container(request: Request) -> ServiceContainer:
    """Obtiene el contenedor desde app.state."""
    return request.app.state.container


def get_current_user(
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_actor_id: str | None = Header(default=None, alias="X-Actor-ID"),
    x_actor_role: str = Header(default="USER", alias="X-Actor-Role"),
    container: ServiceContainer = Depends(get_container),
) -> AuthenticatedUser:
    """Resuelve identidad via Bearer JWT (si esta activo) o cabeceras confiables del Gateway."""
    if container.jwt_verifier is not None and authorization and authorization.startswith("Bearer "):
        user = container.jwt_verifier.verify_bearer_header(authorization)
        actor_id_ctx.set(user.user_id)
        return user

    actor_id = (x_actor_id or "").strip()
    if not actor_id:
        raise AuthenticationError("Cabecera X-Actor-ID requerida.")
    role_value = (x_actor_role or "USER").strip().upper() or "USER"
    actor_id_ctx.set(actor_id)
    return AuthenticatedUser(user_id=actor_id, roles=(role_value,), permissions=())


def get_file_service(
    container: ServiceContainer = Depends(get_container),
) -> FileApplicationService:
    """Provee el servicio de archivos."""
    return container.file_service


def get_request_trace_context() -> tuple[str, str]:
    """Devuelve (correlation_id, source_ip) del contexto actual."""
    return get_correlation_id(), get_source_ip()
