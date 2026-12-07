"""Esquemas Pydantic de respuesta para conversaciones y mensajes historicos descifrados."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.domain.value_objects import ConversationType, MessageStatus, ParticipantRole


class ParticipantResponse(BaseModel):
    """Participante de conversacion."""

    user_id: str
    participant_role: ParticipantRole
    is_active: bool
    joined_at_utc: datetime | None = None


class ConversationHistoryResponse(BaseModel):
    """Metadatos de conversacion autorizada."""

    conversation_id: str
    conversation_type: ConversationType
    title: str | None = None
    created_by: str
    retention_days: int
    created_at_utc: datetime
    updated_at_utc: datetime
    participants: list[ParticipantResponse] = Field(default_factory=list)


class ConversationHistoryListResponse(BaseModel):
    """Listado paginado de conversaciones historicas."""

    conversations: list[ConversationHistoryResponse]
    limit: int
    offset: int
    count: int


class DecryptedMessageResponse(BaseModel):
    """Mensaje historico autorizado y descifrado bajo demanda."""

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


class HistoryMessagesPageResponse(BaseModel):
    """Pagina de mensajes historicos con cursor opaco y politica de retencion."""

    conversation_id: str
    messages: list[DecryptedMessageResponse]
    next_cursor: str | None = None
    has_more: bool
    count: int
    retention_cutoff_utc: datetime
