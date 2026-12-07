"""Objetos de valor y enumeraciones del dominio de mensajeria."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class ConversationType(StrEnum):
    """Tipos de conversacion soportados por Oracle CHAT_CONVERSATIONS."""

    DIRECT = "DIRECT"
    GROUP = "GROUP"


class ParticipantRole(StrEnum):
    """Roles permitidos dentro de una conversacion."""

    OWNER = "OWNER"
    MEMBER = "MEMBER"


class MessageStatus(StrEnum):
    """Estados del ciclo de vida de un mensaje."""

    SENT = "SENT"
    DELIVERED = "DELIVERED"
    READ = "READ"
    FAILED = "FAILED"


class DeliveryReceiptStatus(StrEnum):
    """Estados validos de confirmacion por destinatario."""

    SENT = "SENT"
    DELIVERED = "DELIVERED"
    READ = "READ"


@dataclass(frozen=True, slots=True)
class EncryptedMessageBlob:
    """Resultado cifrado devuelto por ENCRYPTION_SERVICE_P1."""

    encrypted_payload: str
    encryption_key_version: str
    algorithm: str = "AES-256-GCM"


def build_message_aad(
    conversation_id: str,
    sender_id: str,
    key_version: str,
) -> str:
    """Construye AAD canonico compartido con HISTORY_SERVICE_P1 para AES-256-GCM."""
    return f"{conversation_id}|{sender_id}|{key_version}|message_payload"
