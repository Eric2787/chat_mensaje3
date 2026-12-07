"""Endpoints REST para subida, listado, metadatos, descarga y borrado de archivos."""

from __future__ import annotations

import base64
import binascii
import json
import uuid

from fastapi import APIRouter, Depends, Query, Request, Response, status
from pydantic import ValidationError

from app.api.dependencies import (
    get_current_user,
    get_file_service,
    get_request_trace_context,
)
from app.application.commands import DeleteFileCommand, UploadFileCommand
from app.application.queries import (
    DownloadFileQuery,
    GetFileQuery,
    ListConversationFilesQuery,
)
from app.application.services.file_service import FileApplicationService
from app.domain.entities import ChatFile
from app.domain.exceptions import ValidationDomainError
from app.schemas.files import (
    DeleteFileResponse,
    FileMetadataObject,
    ListFilesResponse,
    UploadFileJsonRequest,
    UploadFileResponse,
)
from app.security.jwt_auth import AuthenticatedUser

router = APIRouter(prefix="/api/v1/files", tags=["Files"])


def _to_file_metadata(record: ChatFile) -> FileMetadataObject:
    """Mapea entidad ChatFile al contrato publico seguro (sin DEK ni ruta interna)."""
    return FileMetadataObject(
        file_id=record.file_id,
        client_file_id=record.client_file_id,
        conversation_id=record.conversation_id,
        sender_id=record.sender_id,
        message_id=record.message_id,
        original_filename=record.original_filename,
        content_type=record.content_type,
        size_bytes=record.size_bytes,
        encrypted_size_bytes=record.encrypted_size_bytes,
        sha256_plaintext=record.sha256_plaintext,
        encryption_key_version=record.encryption_key_version,
        status=record.status.value,
        correlation_id=record.correlation_id,
        created_at_utc=record.created_at_utc,
    )


async def _extract_upload_inputs(request: Request) -> tuple[str, str, str, str | None, bytes, str | None]:
    """Extrae metadatos y bytes desde multipart/form-data o JSON Base64."""
    content_type = (request.headers.get("content-type") or "").lower()

    if "multipart/form-data" in content_type:
        form = await request.form()
        upload_field = form.get("file")
        if upload_field is None or not hasattr(upload_field, "read"):
            raise ValidationDomainError(
                message="El campo 'file' es obligatorio en multipart/form-data.",
                code="MISSING_FILE_PART",
                status_code=422,
            )
        conversation_id = str(form.get("conversation_id") or "").strip()
        if not conversation_id:
            raise ValidationDomainError(
                message="El campo 'conversation_id' es obligatorio.",
                code="MISSING_CONVERSATION_ID",
                status_code=422,
            )
        raw_client_file_id = str(
            form.get("client_file_id") or request.headers.get("idempotency-key") or uuid.uuid4()
        ).strip()
        raw_msg_id = form.get("message_id")
        message_id = str(raw_msg_id).strip() if raw_msg_id else None
        raw_bytes = await upload_field.read()
        filename = str(getattr(upload_field, "filename", "") or "")
        declared_mime = getattr(upload_field, "content_type", None)
        return (
            conversation_id,
            raw_client_file_id,
            filename,
            str(declared_mime) if declared_mime else None,
            raw_bytes,
            message_id,
        )

    if "application/json" in content_type:
        raw_body = await request.body()
        try:
            parsed_json = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValidationDomainError(
                message="Cuerpo JSON invalido en subida de archivo.",
                code="INVALID_JSON",
                status_code=422,
            ) from exc

        try:
            payload = UploadFileJsonRequest.model_validate(parsed_json)
        except ValidationError as exc:
            raise ValidationDomainError(
                message="La solicitud JSON contiene campos invalidos o incompletos.",
                code="VALIDATION_ERROR",
                status_code=422,
                details=[
                    {
                        "field": ".".join(str(loc) for loc in err.get("loc", [])),
                        "message": str(err.get("msg", "Valor invalido.")),
                    }
                    for err in exc.errors()
                ],
            ) from exc

        try:
            raw_bytes = base64.b64decode(payload.content_b64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValidationDomainError(
                message="El campo 'content_b64' no es Base64 valido.",
                code="INVALID_BASE64_CONTENT",
                status_code=422,
            ) from exc

        return (
            payload.conversation_id,
            payload.client_file_id,
            payload.filename,
            payload.content_type,
            raw_bytes,
            payload.message_id,
        )

    raise ValidationDomainError(
        message="Content-Type no soportado; utilice multipart/form-data o application/json.",
        code="UNSUPPORTED_UPLOAD_ENCODING",
        status_code=415,
    )


@router.post(
    "",
    response_model=UploadFileResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_file(
    request: Request,
    response: Response,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: FileApplicationService = Depends(get_file_service),
    trace: tuple[str, str] = Depends(get_request_trace_context),
) -> UploadFileResponse:
    """Recibe, valida, cifra por sobre y persiste un archivo en una conversacion."""
    correlation_id, source_ip = trace
    (
        conversation_id,
        client_file_id,
        original_filename,
        declared_content_type,
        raw_bytes,
        message_id,
    ) = await _extract_upload_inputs(request)

    persisted, is_duplicate = await service.upload_file(
        UploadFileCommand(
            sender_id=current_user.user_id,
            conversation_id=conversation_id,
            client_file_id=client_file_id,
            original_filename=original_filename,
            declared_content_type=declared_content_type,
            raw_bytes=raw_bytes,
            message_id=message_id,
            correlation_id=correlation_id,
            source_ip=source_ip,
        )
    )
    if is_duplicate:
        response.status_code = status.HTTP_200_OK
    return UploadFileResponse(
        file=_to_file_metadata(persisted),
        idempotent_replay=is_duplicate,
    )


@router.get(
    "/conversations/{conversation_id}",
    response_model=ListFilesResponse,
)
async def list_conversation_files(
    conversation_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: FileApplicationService = Depends(get_file_service),
    trace: tuple[str, str] = Depends(get_request_trace_context),
) -> ListFilesResponse:
    """Lista archivos activos compartidos en una conversacion autorizada."""
    correlation_id, source_ip = trace
    items = await service.list_conversation_files(
        ListConversationFilesQuery(
            conversation_id=conversation_id,
            actor_id=current_user.user_id,
            limit=limit,
            offset=offset,
            correlation_id=correlation_id,
            source_ip=source_ip,
        )
    )
    mapped = [_to_file_metadata(item) for item in items]
    return ListFilesResponse(
        conversation_id=conversation_id,
        files=mapped,
        count=len(mapped),
    )


@router.get(
    "/{file_id}",
    response_model=FileMetadataObject,
)
async def get_file_metadata(
    file_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: FileApplicationService = Depends(get_file_service),
    trace: tuple[str, str] = Depends(get_request_trace_context),
) -> FileMetadataObject:
    """Consulta metadatos de un archivo validando pertenencia a la conversacion."""
    correlation_id, source_ip = trace
    record = await service.get_file_metadata(
        GetFileQuery(
            file_id=file_id,
            actor_id=current_user.user_id,
            correlation_id=correlation_id,
            source_ip=source_ip,
        )
    )
    return _to_file_metadata(record)


@router.get("/{file_id}/download")
async def download_file(
    file_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: FileApplicationService = Depends(get_file_service),
    trace: tuple[str, str] = Depends(get_request_trace_context),
) -> Response:
    """Descifra, autentica integridad SHA-256 y entrega el binario autorizado."""
    correlation_id, source_ip = trace
    bundle = await service.download_file(
        DownloadFileQuery(
            file_id=file_id,
            actor_id=current_user.user_id,
            correlation_id=correlation_id,
            source_ip=source_ip,
        )
    )
    return Response(
        content=bundle.plaintext_bytes,
        media_type=bundle.metadata.content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{bundle.safe_download_filename}"',
            "X-File-ID": bundle.metadata.file_id,
            "X-File-SHA256": bundle.metadata.sha256_plaintext,
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@router.delete(
    "/{file_id}",
    response_model=DeleteFileResponse,
)
async def delete_file(
    file_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: FileApplicationService = Depends(get_file_service),
    trace: tuple[str, str] = Depends(get_request_trace_context),
) -> DeleteFileResponse:
    """Elimina logicamente un archivo y su blob cifrado si el actor esta autorizado."""
    correlation_id, source_ip = trace
    deleted = await service.delete_file(
        DeleteFileCommand(
            file_id=file_id,
            actor_id=current_user.user_id,
            actor_roles=current_user.roles,
            correlation_id=correlation_id,
            source_ip=source_ip,
        )
    )
    return DeleteFileResponse(
        file_id=deleted.file_id,
        status=deleted.status.value,
        deleted_at_utc=deleted.deleted_at_utc,
    )
