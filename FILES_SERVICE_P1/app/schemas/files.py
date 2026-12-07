"""Contratos Pydantic para subida, listado, metadatos y borrado de archivos."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class FileMetadataObject(BaseModel):
    """Metadatos publicos seguros de un archivo cifrado (sin DEKs ni rutas fisicas)."""

    file_id: str
    client_file_id: str
    conversation_id: str
    sender_id: str
    message_id: str | None = None
    original_filename: str
    content_type: str
    size_bytes: int
    encrypted_size_bytes: int
    sha256_plaintext: str
    encryption_key_version: str
    status: str
    correlation_id: str
    created_at_utc: datetime


class UploadFileJsonRequest(BaseModel):
    """Peticion JSON alternativa para subida idempotente de archivos codificados en Base64."""

    conversation_id: str = Field(min_length=1, max_length=36)
    client_file_id: str = Field(min_length=1, max_length=64)
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=3, max_length=128)
    content_b64: str = Field(min_length=1)
    message_id: str | None = Field(default=None, min_length=1, max_length=36)


class UploadFileResponse(BaseModel):
    """Respuesta tras subir o reproducir idempotentemente un archivo cifrado."""

    file: FileMetadataObject
    idempotent_replay: bool = False


class ListFilesResponse(BaseModel):
    """Respuesta paginada de archivos activos en una conversacion."""

    conversation_id: str
    files: list[FileMetadataObject]
    count: int


class DeleteFileResponse(BaseModel):
    """Respuesta de borrado logico de archivo."""

    file_id: str
    status: str
    deleted_at_utc: datetime | None = None
