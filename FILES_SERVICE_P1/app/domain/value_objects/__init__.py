"""Objetos de valor e invariantes criptograficas de FILES_SERVICE_P1."""

from __future__ import annotations

from enum import StrEnum


class FileStatus(StrEnum):
    """Estados del ciclo de vida de un archivo adjunto."""

    AVAILABLE = "AVAILABLE"
    DELETED = "DELETED"


class ConversationType(StrEnum):
    """Tipos de conversacion soportados."""

    DIRECT = "DIRECT"
    GROUP = "GROUP"


def build_file_aad(
    *,
    file_id: str,
    conversation_id: str,
    sender_id: str,
    sha256_plaintext: str,
    content_type: str,
) -> bytes:
    """Construye AAD canonica para autenticar el cifrado AES-256-GCM del archivo."""
    canonical = (
        f"file_id={file_id}|"
        f"conversation_id={conversation_id}|"
        f"sender_id={sender_id}|"
        f"sha256={sha256_plaintext}|"
        f"content_type={content_type}"
    )
    return canonical.encode("utf-8")
