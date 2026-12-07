"""Enumeraciones y objetos de valor alineados al esquema Oracle 19c."""

from __future__ import annotations

from enum import StrEnum


class RoleName(StrEnum):
    """Roles autorizados en AUTH_ROLES."""

    USER = "USER"
    MODERATOR = "MODERATOR"
    AUDITOR = "AUDITOR"
    ADMIN = "ADMIN"


class ConversationType(StrEnum):
    """Tipos de conversacion soportados."""

    DIRECT = "DIRECT"
    GROUP = "GROUP"


class ParticipantRole(StrEnum):
    """Roles dentro de una conversacion."""

    OWNER = "OWNER"
    MEMBER = "MEMBER"


class MessageStatus(StrEnum):
    """Estados permitidos para mensajes y entregas."""

    SENT = "SENT"
    DELIVERED = "DELIVERED"
    READ = "READ"
    FAILED = "FAILED"


class AuditResult(StrEnum):
    """Resultados permitidos en AUDIT_EVENTS."""

    SUCCESS = "SUCCESS"
    FAILURE = "FAILURE"
    DENIED = "DENIED"
    ERROR = "ERROR"


class KeyPurpose(StrEnum):
    """Propositos de derivacion HKDF en ENCRYPTION_KEY_METADATA."""

    MESSAGE_PAYLOAD = "message_payload"
    AUDIT_METADATA = "audit_metadata"
    TOKEN_BINDING = "token_binding"
    FILE_KEY = "file_key"


class FileStatus(StrEnum):
    """Estados permitidos para archivos adjuntos en CHAT_FILES."""

    AVAILABLE = "AVAILABLE"
    DELETED = "DELETED"


class KeyStatus(StrEnum):
    """Estados de ciclo de vida de claves."""

    ACTIVE = "ACTIVE"
    DECRYPT_ONLY = "DECRYPT_ONLY"
    RETIRED = "RETIRED"
