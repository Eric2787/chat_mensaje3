"""Adaptadores HTTP de repositorios hacia DATABASE_SERVICE_P1."""

from __future__ import annotations

from typing import Any

from app.domain.entities import ChatFile, Conversation, ConversationParticipant
from app.domain.repositories import ConversationAccessRepository, FileMetadataRepository
from app.domain.value_objects import ConversationType, FileStatus
from app.infrastructure.clients.database_client import DatabaseServiceClient
from app.utils.time_utils import parse_utc_iso, utc_now


def _parse_chat_file(item: dict[str, Any]) -> ChatFile:
    """Mapea respuesta JSON de DATABASE_SERVICE_P1 a entidad ChatFile."""
    created_raw = item.get("created_at_utc")
    deleted_raw = item.get("deleted_at_utc")
    return ChatFile(
        file_id=str(item["file_id"]),
        client_file_id=str(item["client_file_id"]),
        conversation_id=str(item["conversation_id"]),
        sender_id=str(item["sender_id"]),
        message_id=str(item["message_id"]) if item.get("message_id") else None,
        original_filename=str(item["original_filename"]),
        content_type=str(item["content_type"]),
        size_bytes=int(item["size_bytes"]),
        encrypted_size_bytes=int(item["encrypted_size_bytes"]),
        sha256_plaintext=str(item["sha256_plaintext"]),
        storage_key=str(item["storage_key"]),
        wrapped_dek_ciphertext=str(item["wrapped_dek_ciphertext"]),
        wrapped_dek_nonce=str(item["wrapped_dek_nonce"]),
        file_nonce=str(item["file_nonce"]),
        encryption_key_version=str(item["encryption_key_version"]),
        status=FileStatus(str(item.get("status", FileStatus.AVAILABLE.value))),
        is_deleted=bool(item.get("is_deleted", False)),
        correlation_id=str(item.get("correlation_id", "-")),
        created_at_utc=parse_utc_iso(str(created_raw)) if created_raw else utc_now(),
        deleted_at_utc=parse_utc_iso(str(deleted_raw)) if deleted_raw else None,
    )


class HttpConversationAccessRepository(ConversationAccessRepository):
    """Implementacion HTTP de ConversationAccessRepository sobre DATABASE_SERVICE_P1."""

    def __init__(self, db_client: DatabaseServiceClient) -> None:
        """Inicializa el repositorio con el cliente de base de datos."""
        self._db = db_client

    async def get_conversation(
        self,
        conversation_id: str,
        correlation_id: str,
    ) -> Conversation | None:
        """Obtiene conversacion y participantes activos desde DATABASE_SERVICE_P1."""
        data = await self._db.get_conversation(conversation_id, correlation_id)
        if data is None:
            return None

        raw_participants = data.get("participants", [])
        participants = [
            ConversationParticipant(
                user_id=str(p["user_id"]),
                role=str(p.get("participant_role") or p.get("role") or "MEMBER"),
                is_active=bool(p.get("is_active", True)),
            )
            for p in raw_participants
            if isinstance(p, dict) and p.get("user_id")
        ]
        conv_type_raw = str(data.get("conversation_type", ConversationType.DIRECT.value)).upper()
        conv_type = (
            ConversationType.GROUP
            if conv_type_raw == ConversationType.GROUP.value
            else ConversationType.DIRECT
        )
        return Conversation(
            conversation_id=str(data.get("conversation_id") or conversation_id),
            conversation_type=conv_type,
            participants=participants,
        )

    async def is_user_blocked(
        self,
        sender_id: str,
        recipient_id: str,
        correlation_id: str,
    ) -> bool:
        """Verifica bloqueo bidireccional entre dos usuarios."""
        return await self._db.check_user_block(sender_id, recipient_id, correlation_id)


class HttpFileMetadataRepository(FileMetadataRepository):
    """Implementacion HTTP de FileMetadataRepository sobre DATABASE_SERVICE_P1."""

    def __init__(self, db_client: DatabaseServiceClient) -> None:
        """Inicializa el repositorio con el cliente de base de datos."""
        self._db = db_client

    async def find_by_idempotency_key(
        self,
        *,
        conversation_id: str,
        sender_id: str,
        client_file_id: str,
        correlation_id: str,
    ) -> ChatFile | None:
        """Busca archivo existente por clave logica de idempotencia."""
        data = await self._db.get_file_by_idempotency(
            conversation_id=conversation_id,
            sender_id=sender_id,
            client_file_id=client_file_id,
            correlation_id=correlation_id,
        )
        return _parse_chat_file(data) if data is not None else None

    async def save_file(
        self,
        *,
        file_record: ChatFile,
        correlation_id: str,
    ) -> tuple[ChatFile, bool]:
        """Persiste metadatos de archivo y detecta replay idempotente."""
        payload = {
            "file_id": file_record.file_id,
            "client_file_id": file_record.client_file_id,
            "conversation_id": file_record.conversation_id,
            "sender_id": file_record.sender_id,
            "message_id": file_record.message_id,
            "original_filename": file_record.original_filename,
            "content_type": file_record.content_type,
            "size_bytes": file_record.size_bytes,
            "encrypted_size_bytes": file_record.encrypted_size_bytes,
            "sha256_plaintext": file_record.sha256_plaintext,
            "storage_key": file_record.storage_key,
            "wrapped_dek_ciphertext": file_record.wrapped_dek_ciphertext,
            "wrapped_dek_nonce": file_record.wrapped_dek_nonce,
            "file_nonce": file_record.file_nonce,
            "encryption_key_version": file_record.encryption_key_version,
            "correlation_id": file_record.correlation_id,
        }
        status_code, data = await self._db.create_file(payload, correlation_id)
        is_duplicate = status_code == 200 or bool(data.get("idempotent_replay", False))
        return _parse_chat_file(data), is_duplicate

    async def get_file(
        self,
        *,
        file_id: str,
        correlation_id: str,
    ) -> ChatFile | None:
        """Obtiene metadatos de archivo activo por FILE_ID."""
        data = await self._db.get_file(file_id, correlation_id)
        return _parse_chat_file(data) if data is not None else None

    async def list_conversation_files(
        self,
        *,
        conversation_id: str,
        limit: int,
        offset: int,
        correlation_id: str,
    ) -> list[ChatFile]:
        """Lista archivos activos de una conversacion."""
        rows = await self._db.list_conversation_files(
            conversation_id=conversation_id,
            limit=limit,
            offset=offset,
            correlation_id=correlation_id,
        )
        return [_parse_chat_file(item) for item in rows]

    async def soft_delete_file(
        self,
        *,
        file_id: str,
        correlation_id: str,
    ) -> ChatFile:
        """Marca un archivo como eliminado logicamente."""
        deleted = await self._db.delete_file(file_id, correlation_id)
        deleted_raw = deleted.get("deleted_at_utc")
        deleted_at = parse_utc_iso(str(deleted_raw)) if deleted_raw else utc_now()
        return ChatFile(
            file_id=str(deleted.get("file_id") or file_id),
            client_file_id="-",
            conversation_id="-",
            sender_id="-",
            message_id=None,
            original_filename="deleted",
            content_type="application/octet-stream",
            size_bytes=1,
            encrypted_size_bytes=1,
            sha256_plaintext="0" * 64,
            storage_key="",
            wrapped_dek_ciphertext="",
            wrapped_dek_nonce="",
            file_nonce="",
            encryption_key_version="v1",
            status=FileStatus.DELETED,
            is_deleted=True,
            correlation_id=correlation_id,
            created_at_utc=deleted_at,
            deleted_at_utc=deleted_at,
        )
