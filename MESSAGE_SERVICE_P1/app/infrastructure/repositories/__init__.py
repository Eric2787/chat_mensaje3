"""Implementaciones HTTP de los repositorios de dominio respaldadas por DATABASE_SERVICE_P1."""

from __future__ import annotations

from typing import Any

from app.domain.entities import (
    ChatMessage,
    Conversation,
    MessageDeliveryReceipt,
    Participant,
)
from app.domain.repositories import ConversationRepository, MessageRepository
from app.domain.value_objects import (
    ConversationType,
    DeliveryReceiptStatus,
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
    return Conversation(
        conversation_id=str(data["conversation_id"]),
        conversation_type=ConversationType(str(data.get("conversation_type", "DIRECT"))),
        created_by=str(data["created_by"]),
        title=str(data["title"]) if data.get("title") is not None else None,
        retention_days=int(data.get("retention_days", 365)),
        created_at_utc=parse_utc_iso(str(data.get("created_at_utc") or data.get("created_at") or format_utc_iso(utc_now()))),
        updated_at_utc=parse_utc_iso(str(data.get("updated_at_utc") or data.get("updated_at") or format_utc_iso(utc_now()))),
        participants=participants,
    )


def _parse_message(data: dict[str, Any]) -> ChatMessage:
    """Convierte diccionario JSON de DATABASE_SERVICE_P1 a entidad ChatMessage."""
    now_iso = format_utc_iso(utc_now())
    created_raw = str(data.get("created_at") or data.get("created_at_utc") or now_iso)
    received_raw = str(data.get("server_received_at") or data.get("server_received_at_utc") or now_iso)
    return ChatMessage(
        message_id=str(data["message_id"]),
        client_message_id=str(data["client_message_id"]),
        conversation_id=str(data["conversation_id"]),
        sender_id=str(data["sender_id"]),
        encrypted_payload=str(data["encrypted_payload"]),
        encryption_key_version=str(data["encryption_key_version"]),
        created_at=parse_utc_iso(created_raw),
        server_received_at=parse_utc_iso(received_raw),
        status=MessageStatus(str(data.get("status", "SENT"))),
        correlation_id=str(data["correlation_id"]),
        payload_size_bytes=int(data.get("payload_size_bytes", 0)),
    )


class HttpConversationRepository(ConversationRepository):
    """Repositorio de conversaciones respaldado por DATABASE_SERVICE_P1."""

    def __init__(self, db_client: DatabaseServiceClient) -> None:
        """Inicializa el repositorio con el cliente HTTP interno."""
        self._db_client = db_client

    async def create_conversation(
        self,
        conversation_id: str,
        conversation_type: ConversationType,
        created_by: str,
        participant_ids: list[str],
        title: str | None,
        retention_days: int,
        correlation_id: str,
    ) -> Conversation:
        """Crea una conversacion invocando DATABASE_SERVICE_P1."""
        data = await self._db_client.create_conversation(
            payload={
                "conversation_id": conversation_id,
                "conversation_type": conversation_type.value,
                "created_by": created_by,
                "participant_ids": participant_ids,
                "title": title,
                "retention_days": retention_days,
            },
            correlation_id=correlation_id,
        )
        return _parse_conversation(data)

    async def list_user_conversations(
        self,
        user_id: str,
        limit: int,
        offset: int,
        correlation_id: str,
    ) -> list[Conversation]:
        """Lista conversaciones activas del usuario desde DATABASE_SERVICE_P1."""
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
        """Recupera conversacion y participantes desde DATABASE_SERVICE_P1."""
        data = await self._db_client.get_conversation(
            conversation_id=conversation_id,
            correlation_id=correlation_id,
        )
        if data is None or not data.get("conversation_id"):
            return None
        return _parse_conversation(data)

    async def is_user_blocked(
        self,
        sender_id: str,
        recipient_id: str,
        correlation_id: str,
    ) -> bool:
        """Verifica bloqueo mutuo consultando DATABASE_SERVICE_P1."""
        return await self._db_client.check_user_block(
            sender_id=sender_id,
            recipient_id=recipient_id,
            correlation_id=correlation_id,
        )


class HttpMessageRepository(MessageRepository):
    """Repositorio de mensajes respaldado por DATABASE_SERVICE_P1."""

    def __init__(self, db_client: DatabaseServiceClient) -> None:
        """Inicializa el repositorio con el cliente HTTP interno."""
        self._db_client = db_client

    async def find_by_idempotency_key(
        self,
        conversation_id: str,
        sender_id: str,
        client_message_id: str,
        correlation_id: str,
    ) -> ChatMessage | None:
        """Consulta mensaje duplicado por clave idempotente."""
        data = await self._db_client.get_message_by_idempotency(
            conversation_id=conversation_id,
            sender_id=sender_id,
            client_message_id=client_message_id,
            correlation_id=correlation_id,
        )
        return _parse_message(data) if data is not None else None

    async def save_message(
        self,
        message: ChatMessage,
        correlation_id: str,
    ) -> tuple[ChatMessage, bool]:
        """Persiste el mensaje cifrado e indica si fue replay idempotente."""
        payload = {
            "message_id": message.message_id,
            "client_message_id": message.client_message_id,
            "conversation_id": message.conversation_id,
            "sender_id": message.sender_id,
            "encrypted_payload": message.encrypted_payload,
            "encryption_key_version": message.encryption_key_version,
            "created_at": format_utc_iso(message.created_at),
            "server_received_at": format_utc_iso(message.server_received_at),
            "status": message.status.value,
            "correlation_id": message.correlation_id,
            "payload_size_bytes": message.payload_size_bytes,
        }
        status_code, data = await self._db_client.create_message(
            payload=payload,
            correlation_id=correlation_id,
        )
        is_duplicate = bool(data.get("idempotent_replay", status_code == 200))
        return _parse_message(data), is_duplicate

    async def get_message(
        self,
        message_id: str,
        correlation_id: str,
    ) -> ChatMessage | None:
        """Obtiene un mensaje por ID desde DATABASE_SERVICE_P1."""
        data = await self._db_client.get_message(
            message_id=message_id,
            correlation_id=correlation_id,
        )
        return _parse_message(data) if data is not None else None

    async def update_delivery_status(
        self,
        message_id: str,
        recipient_user_id: str,
        status: DeliveryReceiptStatus,
        correlation_id: str,
    ) -> MessageDeliveryReceipt:
        """Actualiza estado DELIVERED o READ en DATABASE_SERVICE_P1."""
        data = await self._db_client.update_delivery_status(
            message_id=message_id,
            payload={
                "recipient_user_id": recipient_user_id,
                "status": status.value,
            },
            correlation_id=correlation_id,
        )
        return MessageDeliveryReceipt(
            message_id=str(data.get("message_id", message_id)),
            recipient_user_id=str(data.get("recipient_user_id", recipient_user_id)),
            status=DeliveryReceiptStatus(str(data.get("status", status.value))),
            delivered_at_utc=(
                parse_utc_iso(str(data["delivered_at_utc"]))
                if data.get("delivered_at_utc")
                else None
            ),
            read_at_utc=(
                parse_utc_iso(str(data["read_at_utc"]))
                if data.get("read_at_utc")
                else None
            ),
            updated_at_utc=(
                parse_utc_iso(str(data["updated_at_utc"]))
                if data.get("updated_at_utc")
                else None
            ),
        )
