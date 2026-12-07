"""Enumeraciones de propositos y estados de claves HKDF/AES-GCM."""

from __future__ import annotations

from enum import StrEnum


class KeyPurpose(StrEnum):
    """Propositos soportados para derivacion HKDF-SHA-256."""

    MESSAGE_PAYLOAD = "message_payload"
    AUDIT_METADATA = "audit_metadata"
    TOKEN_BINDING = "token_binding"
    FILE_KEY = "file_key"


class KeyStatus(StrEnum):
    """Estados del ciclo de vida de una version de clave."""

    ACTIVE = "ACTIVE"
    DECRYPT_ONLY = "DECRYPT_ONLY"
    RETIRED = "RETIRED"
