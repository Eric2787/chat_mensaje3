"""Objetos comando de escritura para FILES_SERVICE_P1."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class UploadFileCommand:
    """Comando para validar, cifrar y almacenar un archivo en una conversacion."""

    sender_id: str
    conversation_id: str
    client_file_id: str
    original_filename: str
    declared_content_type: str | None
    raw_bytes: bytes
    message_id: str | None
    correlation_id: str
    source_ip: str


@dataclass(frozen=True, slots=True)
class DeleteFileCommand:
    """Comando para eliminar logicamente un archivo y su blob cifrado."""

    file_id: str
    actor_id: str
    actor_roles: tuple[str, ...]
    correlation_id: str
    source_ip: str
