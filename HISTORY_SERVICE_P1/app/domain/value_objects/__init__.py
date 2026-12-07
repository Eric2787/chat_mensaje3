"""Objetos de valor del dominio de historial."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class ConversationType(StrEnum):
    """Tipos de conversacion soportados."""

    DIRECT = "DIRECT"
    GROUP = "GROUP"


class ParticipantRole(StrEnum):
    """Roles permitidos en conversaciones."""

    OWNER = "OWNER"
    MEMBER = "MEMBER"


class MessageStatus(StrEnum):
    """Estados posibles de un mensaje."""

    SENT = "SENT"
    DELIVERED = "DELIVERED"
    READ = "READ"
    FAILED = "FAILED"


@dataclass(frozen=True, slots=True)
class CursorPosition:
    """Posicion compuesta (created_at, message_id) para paginacion por keyset."""

    created_at: datetime
    message_id: str


def build_message_aad(
    conversation_id: str,
    sender_id: str,
    key_version: str,
) -> str:
    """Construye AAD canonico coincidente con MESSAGE_SERVICE_P1 para descifrado."""
    return f"{conversation_id}|{sender_id}|{key_version}|message_payload"
