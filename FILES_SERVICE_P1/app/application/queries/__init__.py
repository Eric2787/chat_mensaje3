"""Objetos consulta de lectura para FILES_SERVICE_P1."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class GetFileQuery:
    """Consulta de metadatos de un archivo adjunto."""

    file_id: str
    actor_id: str
    correlation_id: str
    source_ip: str


@dataclass(frozen=True, slots=True)
class DownloadFileQuery:
    """Consulta para descargar y descifrar un archivo autorizado."""

    file_id: str
    actor_id: str
    correlation_id: str
    source_ip: str


@dataclass(frozen=True, slots=True)
class ListConversationFilesQuery:
    """Consulta paginada de archivos activos en una conversacion."""

    conversation_id: str
    actor_id: str
    limit: int
    offset: int
    correlation_id: str
    source_ip: str
