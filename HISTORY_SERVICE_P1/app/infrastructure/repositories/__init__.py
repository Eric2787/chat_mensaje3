"""Implementacion HTTP del repositorio de historial sobre DATABASE_SERVICE_P1."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from app.domain.entities import (
    Conversation,
    EncryptedHistoryMessage,
    Participant,
)
from app.domain.repositories import HistoryRepository
from app.domain.value_objects import (
    ConversationType,
    CursorPosition,
    MessageStatus,
    ParticipantRole,
)
from app.infrastructure.clients.database_client import DatabaseServiceClient
from app.utils.time_utils import format_utc_iso, parse_utc_iso, utc_now


def _parse_conversation(data: dict[str, Any]) -> Conversation:
    """Convierte diccionario JSON de DATABASE_SERVICE_P1 a entidad Conversation."""
    raw_participants = data.get("participants", [])
    participants = [
        Participant(
            conversation_id=str(data["conversation_id"]),
            user_id=str(item["user_id"]),
            participant_role=ParticipantRole(str(item.get("participant_role", "MEMBER"))),
            is_active=bool(item.get("is_active", True)),
            joined_at_utc=(
                parse_utc_iso(str(item["joined_at_utc"]))
                if item.get("joined_at_utc")
                else None
            ),
        )
        for item in raw_participants
        if isinstance(item, dict)
    ]
    now_iso = format_utc_iso(utc_now())
    return Conversation(
        conversation_id=str(data["conversation_id"]),
        conversation_type=ConversationType(str(data.get("conversation_type", "DIRECT"))),
        created_by=str(data["created_by"]),
        title=str(data["title"]) if data.get("title") is not None else None,
        retention_days=int(data.get("retention_days", 365)),
        created_at_utc=parse_utc_iso(str(data.get("created_at_utc") or data.get("created_at") or now_iso)),
        updated_at_utc=parse_utc_iso(str(data.get("updated_at_utc") or data.get("updated_at") or now_iso)),
        participants=participants,
    )


def _parse_encrypted_message(data: dict[str, Any]) -> EncryptedHistoryMessage:
    """Convierte diccionario JSON de mensaje historico cifrado a entidad."""
    now_iso = format_utc_iso(utc_now())
    return EncryptedHistoryMessage(
        message_id=str(data["message_id"]),
        client_message_id=str(data["client_message_id"]),
        conversation_id=str(data["conversation_id"]),
        sender_id=str(data["sender_id"]),
        encrypted_payload=str(data["encrypted_payload"]),
        encryption_key_version=str(data["encryption_key_version"]),
        created_at=parse_utc_iso(str(data.get("created_at") or data.get("created_at_utc") or now_iso)),
        server_received_at=parse_utc_iso(
            str(data.get("server_received_at") or data.get("server_received_at_utc") or now_iso)
        ),
        status=MessageStatus(str(data.get("status", "SENT"))),
        correlation_id=str(data["correlation_id"]),
    )


class HttpHistoryRepository(HistoryRepository):
    """Repositorio de historial respaldado por DATABASE_SERVICE_P1."""

    def __init__(self, db_client: DatabaseServiceClient) -> None:
        """Inicializa repositorio con cliente HTTPX."""
        self._db_client = db_client

    async def list_user_conversations(
        self,
        user_id: str,
        limit: int,
        offset: int,
        correlation_id: str,
    ) -> list[Conversation]:
        """Recupera las conversaciones activas del usuario."""
        data = await self._db_client.list_conversations(
            user_id=user_id,
            limit=limit,
            offset=offset,
            correlation_id=correlation_id,
        )
        items = data.get("conversations") or data.get("items") or []
        return [_parse_conversation(item) for item in items if isinstance(item, dict)]

    async def get_conversation(
        self,
        conversation_id: str,
        correlation_id: str,
    ) -> Conversation | None:
        """Recupera metadatos y participantes de una conversacion."""
        data = await self._db_client.get_conversation(
            conversation_id=conversation_id,
            correlation_id=correlation_id,
        )
        return _parse_conversation(data) if data is not None else None

    async def query_conversation_messages(
        self,
        *,
        conversation_id: str,
        from_utc: datetime | None,
        to_utc: datetime | None,
        cursor: CursorPosition | None,
        limit: int,
        correlation_id: str,
    ) -> list[EncryptedHistoryMessage]:
        """Consulta mensajes cifrados aplicando filtros temporales y cursor keyset."""
        data = await self._db_client.query_messages(
            conversation_id=conversation_id,
            from_utc=format_utc_iso(from_utc) if from_utc is not None else None,
            to_utc=format_utc_iso(to_utc) if to_utc is not None else None,
            cursor_created_at=format_utc_iso(cursor.created_at) if cursor is not None else None,
            cursor_message_id=cursor.message_id if cursor is not None else None,
            limit=limit,
            correlation_id=correlation_id,
        )
        items = data.get("messages") or data.get("items") or []
        return [_parse_encrypted_message(item) for item in items if isinstance(item, dict)]
