"""Entidades de conversaciones y mensajes del dominio de historial."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from app.domain.value_objects import ConversationType, MessageStatus, ParticipantRole


@dataclass(slots=True)
class Participant:
    """Participante de una conversacion."""

    conversation_id: str
    user_id: str
    participant_role: ParticipantRole = ParticipantRole.MEMBER
    is_active: bool = True
    joined_at_utc: datetime | None = None


@dataclass(slots=True)
class Conversation:
    """Entidad de conversacion consultada en el historial."""

    conversation_id: str
    conversation_type: ConversationType
    created_by: str
    title: str | None
    retention_days: int
    created_at_utc: datetime
    updated_at_utc: datetime
    participants: list[Participant] = field(default_factory=list)


@dataclass(slots=True)
class EncryptedHistoryMessage:
    """Registro cifrado recuperado desde DATABASE_SERVICE_P1."""

    message_id: str
    client_message_id: str
    conversation_id: str
    sender_id: str
    encrypted_payload: str
    encryption_key_version: str
    created_at: datetime
    server_received_at: datetime
    status: MessageStatus
    correlation_id: str


@dataclass(slots=True)
class DecryptedHistoryMessage:
    """Mensaje autorizado y descifrado para entrega al cliente autenticado."""

    message_id: str
    client_message_id: str
    conversation_id: str
    sender_id: str
    content: str
    encryption_key_version: str
    created_at: datetime
    server_received_at: datetime
    status: MessageStatus
    correlation_id: str
