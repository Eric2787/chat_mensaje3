"""Entidades del dominio de mensajeria y conversaciones."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from app.domain.value_objects import (
    ConversationType,
    DeliveryReceiptStatus,
    MessageStatus,
    ParticipantRole,
)


@dataclass(slots=True)
class Participant:
    """Representa un participante dentro de una conversacion."""

    conversation_id: str
    user_id: str
    participant_role: ParticipantRole = ParticipantRole.MEMBER
    is_active: bool = True
    joined_at_utc: datetime | None = None


@dataclass(slots=True)
class Conversation:
    """Entidad de conversacion directa o grupal."""

    conversation_id: str
    conversation_type: ConversationType
    created_by: str
    title: str | None
    retention_days: int
    created_at_utc: datetime
    updated_at_utc: datetime
    participants: list[Participant] = field(default_factory=list)


@dataclass(slots=True)
class ChatMessage:
    """Entidad de mensaje persistido con todos los campos obligatorios."""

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
    payload_size_bytes: int = 0


@dataclass(slots=True)
class MessageDeliveryReceipt:
    """Confirmacion de entrega o lectura para un destinatario concreto."""

    message_id: str
    recipient_user_id: str
    status: DeliveryReceiptStatus
    delivered_at_utc: datetime | None = None
    read_at_utc: datetime | None = None
    updated_at_utc: datetime | None = None
