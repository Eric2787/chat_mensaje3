"""Interfaces abstractas (puertos) de persistencia, almacenamiento, KMS y auditoria."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from app.domain.entities import ChatFile, Conversation, WrappedDekEnvelope


class ConversationAccessRepository(ABC):
    """Puerto para validar membresia en conversaciones y bloqueos via DATABASE_SERVICE_P1."""

    @abstractmethod
    async def get_conversation(
        self,
        conversation_id: str,
        correlation_id: str,
    ) -> Conversation | None:
        """Obtiene conversacion y participantes activos."""
        raise NotImplementedError("get_conversation debe implementarse.")

    @abstractmethod
    async def is_user_blocked(
        self,
        sender_id: str,
        recipient_id: str,
        correlation_id: str,
    ) -> bool:
        """Verifica bloqueo bidireccional entre usuarios."""
        raise NotImplementedError("is_user_blocked debe implementarse.")


class FileMetadataRepository(ABC):
    """Puerto para persistencia de metadatos de archivos en DATABASE_SERVICE_P1."""

    @abstractmethod
    async def find_by_idempotency_key(
        self,
        *,
        conversation_id: str,
        sender_id: str,
        client_file_id: str,
        correlation_id: str,
    ) -> ChatFile | None:
        """Busca un archivo por su clave logica de idempotencia."""
        raise NotImplementedError("find_by_idempotency_key debe implementarse.")

    @abstractmethod
    async def save_file(
        self,
        *,
        file_record: ChatFile,
        correlation_id: str,
    ) -> tuple[ChatFile, bool]:
        """Persiste metadatos de archivo y retorna (registro, es_duplicado_idempotente)."""
        raise NotImplementedError("save_file debe implementarse.")

    @abstractmethod
    async def get_file(
        self,
        *,
        file_id: str,
        correlation_id: str,
    ) -> ChatFile | None:
        """Obtiene metadatos de archivo activo por FILE_ID."""
        raise NotImplementedError("get_file debe implementarse.")

    @abstractmethod
    async def list_conversation_files(
        self,
        *,
        conversation_id: str,
        limit: int,
        offset: int,
        correlation_id: str,
    ) -> list[ChatFile]:
        """Lista archivos activos de una conversacion."""
        raise NotImplementedError("list_conversation_files debe implementarse.")

    @abstractmethod
    async def soft_delete_file(
        self,
        *,
        file_id: str,
        correlation_id: str,
    ) -> ChatFile:
        """Marca el archivo como eliminado logicamente."""
        raise NotImplementedError("soft_delete_file debe implementarse.")


class EncryptedBlobStorage(ABC):
    """Puerto de almacenamiento binario cifrado aislado del sistema."""

    @abstractmethod
    async def put_blob(self, storage_key: str, encrypted_bytes: bytes) -> None:
        """Guarda bytes cifrados de forma atomica."""
        raise NotImplementedError("put_blob debe implementarse.")

    @abstractmethod
    async def get_blob(self, storage_key: str) -> bytes:
        """Lee bytes cifrados desde el almacen."""
        raise NotImplementedError("get_blob debe implementarse.")

    @abstractmethod
    async def delete_blob(self, storage_key: str) -> bool:
        """Elimina un blob cifrado si existe."""
        raise NotImplementedError("delete_blob debe implementarse.")

    @abstractmethod
    async def health_check(self) -> bool:
        """Verifica que el almacenamiento sea accesible y escribible."""
        raise NotImplementedError("health_check debe implementarse.")


class KeyWrappingGateway(ABC):
    """Puerto hacia ENCRYPTION_SERVICE_P1 para envolver/desenvolver DEKs por archivo."""

    @abstractmethod
    async def wrap_dek(
        self,
        *,
        dek_b64: str,
        file_id: str,
        conversation_id: str,
        sender_id: str,
        sha256_plaintext: str,
        correlation_id: str,
    ) -> WrappedDekEnvelope:
        """Cifra una DEK efimera usando ENCRYPTION_SERVICE_P1."""
        raise NotImplementedError("wrap_dek debe implementarse.")

    @abstractmethod
    async def unwrap_dek(
        self,
        *,
        wrapped_dek_ciphertext: str,
        wrapped_dek_nonce: str,
        encryption_key_version: str,
        file_id: str,
        conversation_id: str,
        sender_id: str,
        sha256_plaintext: str,
        correlation_id: str,
    ) -> str:
        """Descifra y retorna la DEK en Base64 usando ENCRYPTION_SERVICE_P1."""
        raise NotImplementedError("unwrap_dek debe implementarse.")


class AuditGateway(ABC):
    """Puerto para registrar eventos de auditoria sin exponer secretos."""

    @abstractmethod
    async def record_event(
        self,
        *,
        actor_id: str,
        actor_type: str,
        action: str,
        resource_type: str,
        resource_id: str,
        source_ip: str,
        result: str,
        correlation_id: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Envia un evento append-only hacia AUDIT_SERVICE_P1."""
        raise NotImplementedError("record_event debe implementarse.")
