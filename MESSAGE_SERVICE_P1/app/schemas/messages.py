"""Esquemas Pydantic para envio de mensajes y confirmaciones de entrega/lectura."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.domain.value_objects import DeliveryReceiptStatus, MessageStatus


class SendMessageRequest(BaseModel):
    """Solicitud REST para enviar un mensaje cifrado."""

    conversation_id: str = Field(min_length=1, max_length=36)
    client_message_id: str = Field(min_length=1, max_length=64)
    content: str = Field(min_length=1, max_length=65536)
    created_at: datetime | None = None


class MessageObject(BaseModel):
    """Objeto mensaje canonico con los 10 campos obligatorios."""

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


class SendMessageResponse(BaseModel):
    """Respuesta de envio de mensaje incluyendo indicador de replay idempotente."""

    message: MessageObject
    idempotent_replay: bool = False


class DeliveryAckRequest(BaseModel):
    """Cuerpo opcional para confirmar entrega o lectura."""

    conversation_id: str | None = Field(default=None, max_length=36)


class DeliveryAckResponse(BaseModel):
    """Confirmacion normalizada de entrega o lectura de mensaje."""

    message_id: str
    recipient_user_id: str
    status: DeliveryReceiptStatus
    delivered_at_utc: datetime | None = None
    read_at_utc: datetime | None = None
    updated_at_utc: datetime | None = None
