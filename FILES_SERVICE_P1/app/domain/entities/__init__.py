"""Entidades de dominio de FILES_SERVICE_P1."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from app.domain.value_objects import ConversationType, FileStatus


@dataclass(frozen=True, slots=True)
class ConversationParticipant:
    """Participante de una conversacion con indicador de membresia activa."""

    user_id: str
    role: str
    is_active: bool


@dataclass(frozen=True, slots=True)
class Conversation:
    """Conversacion autorizada para adjuntar o descargar archivos."""

    conversation_id: str
    conversation_type: ConversationType
    participants: list[ConversationParticipant] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class WrappedDekEnvelope:
    """Clave de datos (DEK) envuelta por ENCRYPTION_SERVICE_P1."""

    ciphertext_b64: str
    nonce_b64: str
    encryption_key_version: str


@dataclass(frozen=True, slots=True)
class EncryptedFilePayload:
    """Resultado de cifrar un archivo en memoria antes de persistirlo."""

    ciphertext_bytes: bytes
    file_nonce_b64: str
    dek_b64: str
    sha256_plaintext: str


@dataclass(frozen=True, slots=True)
class ChatFile:
    """Metadatos de un archivo cifrado adjunto en una conversacion."""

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
    status: FileStatus
    is_deleted: bool
    correlation_id: str
    created_at_utc: datetime
    deleted_at_utc: datetime | None = None


@dataclass(frozen=True, slots=True)
class FileDownloadBundle:
    """Archivo descifrado y verificado listo para entrega binaria."""

    metadata: ChatFile
    plaintext_bytes: bytes
    safe_download_filename: str
