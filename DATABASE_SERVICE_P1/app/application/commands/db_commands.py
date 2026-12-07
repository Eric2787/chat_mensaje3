"""Objetos comando para operaciones de escritura en DATABASE_SERVICE_P1."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class CreateUserCommand:
    """Comando para crear usuario."""

    user_id: str
    username: str
    display_name: str
    email: str
    bio: str | None
    privacy_searchable: bool
    privacy_show_status: bool


@dataclass(frozen=True)
class CreateMessageCommand:
    """Comando para persistir mensaje cifrado de forma idempotente."""

    message_id: str
    client_message_id: str
    conversation_id: str
    sender_id: str
    encrypted_payload: str
    encryption_key_version: str
    created_at_utc: datetime
    correlation_id: str
    payload_size_bytes: int


@dataclass(frozen=True)
class CreateFileCommand:
    """Comando para persistir metadatos de archivo cifrado de forma idempotente."""

    file_id: str
    client_file_id: str
    conversation_id: str
    sender_id: str
    message_id: str | None
    original_filename: str
    content_type: str
    size_bytes: int
    encrypted_size_bytes: int
    sha256_plaintext: str
    storage_key: str
    wrapped_dek_ciphertext: str
    wrapped_dek_nonce: str
    file_nonce: str
    encryption_key_version: str
    correlation_id: str
