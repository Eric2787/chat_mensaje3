"""Esquemas Pydantic para creacion y listado de conversaciones."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.domain.value_objects import ConversationType, ParticipantRole


class CreateConversationRequest(BaseModel):
    """Solicitud para crear una conversacion DIRECT o GROUP."""

    conversation_type: ConversationType = Field(default=ConversationType.DIRECT)
    participant_ids: list[str] = Field(min_length=1, max_length=100)
    title: str | None = Field(default=None, max_length=120)
    retention_days: int | None = Field(default=None, ge=1, le=3650)

    @field_validator("participant_ids")
    @classmethod
    def validate_unique_participants(cls, values: list[str]) -> list[str]:
        """Normaliza y elimina duplicados preservando orden."""
        cleaned: list[str] = []
        seen: set[str] = set()
        for item in values:
            uid = item.strip()
            if uid and uid not in seen:
                seen.add(uid)
                cleaned.append(uid)
        if not cleaned:
            raise ValueError("Debe especificar al menos un participante valido.")
        return cleaned


class ParticipantResponse(BaseModel):
    """Representacion publica de participante de conversacion."""

    user_id: str
    participant_role: ParticipantRole
    is_active: bool
    joined_at_utc: datetime | None = None


class ConversationResponse(BaseModel):
    """Metadatos de conversacion."""

    conversation_id: str
    conversation_type: ConversationType
    title: str | None = None
    created_by: str
    retention_days: int
    created_at_utc: datetime
    updated_at_utc: datetime
    participants: list[ParticipantResponse] = Field(default_factory=list)


class ConversationListResponse(BaseModel):
    """Respuesta paginada de conversaciones del usuario."""

    conversations: list[ConversationResponse]
    limit: int
    offset: int
    count: int
