"""Esquemas Pydantic de entrada, salida y error normalizado de FILES_SERVICE_P1."""

from __future__ import annotations

__all__ = [
    "DeleteFileResponse",
    "ErrorPayload",
    "FileMetadataObject",
    "ListFilesResponse",
    "NormalizedErrorResponse",
    "UploadFileJsonRequest",
    "UploadFileResponse",
]

from app.schemas.errors import ErrorPayload, NormalizedErrorResponse
from app.schemas.files import (
    DeleteFileResponse,
    FileMetadataObject,
    ListFilesResponse,
    UploadFileJsonRequest,
    UploadFileResponse,
)
