"""Comandos de escritura de la capa de aplicacion."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.domain.value_objects import ConversationType, DeliveryReceiptStatus


@dataclass(frozen=True, slots=True)
class CreateConversationCommand:
    """Comando para crear una conversacion directa o grupal."""

    creator_user_id: str
    conversation_type: ConversationType
    participant_ids: list[str]
    title: str | None
    retention_days: int | None
    correlation_id: str
    source_ip: str


@dataclass(frozen=True, slots=True)
class SendMessageCommand:
    """Comando para cifrar, persistir y difundir un mensaje."""

    sender_id: str
    conversation_id: str
    client_message_id: str
    plaintext_content: str
    created_at: datetime | None
    correlation_id: str
    source_ip: str
    transport: str = "http"


@dataclass(frozen=True, slots=True)
class UpdateDeliveryStatusCommand:
    """Comando para registrar entrega o lectura de un mensaje por un destinatario."""

    message_id: str
    recipient_user_id: str
    status: DeliveryReceiptStatus
    correlation_id: str
    source_ip: str
    transport: str = "http"
