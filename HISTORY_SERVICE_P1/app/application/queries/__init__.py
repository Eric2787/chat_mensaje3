"""Consultas (queries) de la capa de aplicacion de HISTORY_SERVICE_P1."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class ListUserConversationsQuery:
    """Consulta de conversaciones del usuario autenticado."""

    user_id: str
    limit: int
    offset: int
    correlation_id: str
    source_ip: str


@dataclass(frozen=True, slots=True)
class GetConversationDetailQuery:
    """Consulta de detalle de conversacion protegida por anti-IDOR."""

    conversation_id: str
    user_id: str
    correlation_id: str
    source_ip: str


@dataclass(frozen=True, slots=True)
class GetConversationMessagesQuery:
    """Consulta de mensajes historicos con filtro temporal y cursor opaco."""

    conversation_id: str
    user_id: str
    from_utc: datetime | None
    to_utc: datetime | None
    cursor: str | None
    limit: int
    correlation_id: str
    source_ip: str
