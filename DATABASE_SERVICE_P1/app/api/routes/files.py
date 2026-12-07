"""Rutas internas de dominio para metadatos de archivos cifrados (CHAT_FILES)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Response

from app.api.dependencies import get_database_service
from app.application.commands.db_commands import CreateFileCommand
from app.application.services.database_service import DatabaseApplicationService
from app.domain.exceptions.db_exceptions import ResourceNotFoundError
from app.schemas.db_schemas import FileCreateRequest, FileDeleteResponse, FileResponse
from app.security.service_auth import ServiceIdentity, require_service_auth

router = APIRouter(prefix="/internal/v1/db", tags=["files"])


@router.post("/files", response_model=FileResponse, status_code=201)
async def create_file(
    payload: FileCreateRequest,
    response: Response,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> FileResponse:
    """Persiste metadatos de un archivo cifrado con idempotencia logica."""
    entity = service.create_file(
        CreateFileCommand(
            file_id=payload.file_id or str(uuid.uuid4()),
            client_file_id=payload.client_file_id,
            conversation_id=payload.conversation_id,
            sender_id=payload.sender_id,
            message_id=payload.message_id,
            original_filename=payload.original_filename,
            content_type=payload.content_type,
            size_bytes=payload.size_bytes,
            encrypted_size_bytes=payload.encrypted_size_bytes,
            sha256_plaintext=payload.sha256_plaintext,
            storage_key=payload.storage_key,
            wrapped_dek_ciphertext=payload.wrapped_dek_ciphertext,
            wrapped_dek_nonce=payload.wrapped_dek_nonce,
            file_nonce=payload.file_nonce,
            encryption_key_version=payload.encryption_key_version,
            correlation_id=payload.correlation_id,
        )
    )
    if entity.idempotent_replay:
        response.status_code = 200
    return FileResponse.model_validate(entity)


@router.get("/files/idempotency", response_model=FileResponse)
async def get_file_by_idempotency(
    conversation_id: str = Query(min_length=1, max_length=36),
    sender_id: str = Query(min_length=1, max_length=36),
    client_file_id: str = Query(min_length=1, max_length=64),
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> FileResponse:
    """Busca metadatos de archivo por clave logica de idempotencia."""
    entity = service.get_file_by_idempotency(
        conversation_id=conversation_id,
        sender_id=sender_id,
        client_file_id=client_file_id,
    )
    if entity is None:
        raise ResourceNotFoundError("File", client_file_id)
    return FileResponse.model_validate(entity)


@router.get("/files/{file_id}", response_model=FileResponse)
async def get_file(
    file_id: str,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> FileResponse:
    """Obtiene metadatos de archivo activo por FILE_ID."""
    entity = service.get_file(file_id)
    return FileResponse.model_validate(entity)


@router.get("/conversations/{conversation_id}/files", response_model=list[FileResponse])
async def list_conversation_files(
    conversation_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> list[FileResponse]:
    """Lista archivos activos de una conversacion."""
    items = service.list_conversation_files(conversation_id, limit=limit, offset=offset)
    return [FileResponse.model_validate(item) for item in items]


@router.delete("/files/{file_id}", response_model=FileDeleteResponse)
async def delete_file(
    file_id: str,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> FileDeleteResponse:
    """Marca un archivo como eliminado logicamente."""
    entity = service.soft_delete_file(file_id)
    return FileDeleteResponse(
        file_id=entity.file_id,
        status=entity.status,
        deleted_at_utc=entity.deleted_at_utc,
    )
