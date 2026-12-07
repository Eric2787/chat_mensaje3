"""Pruebas de integracion del flujo completo de subida, listado, descarga y borrado."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.application.commands import DeleteFileCommand, UploadFileCommand
from app.application.queries import (
    DownloadFileQuery,
    GetFileQuery,
    ListConversationFilesQuery,
)
from app.domain.exceptions import ConflictError, ResourceNotFoundError
from tests.conftest import build_test_container


async def test_full_file_lifecycle_upload_idempotency_download_delete(
    tmp_path: Path,
    test_jwt_secret: str,
) -> None:
    """Valida subida cifrada, replay idempotente, listado, descarga fiel y borrado."""
    container, _, file_repo, audit = build_test_container(tmp_path, test_jwt_secret)
    service = container.file_service
    pdf_bytes = b"%PDF-1.7\nDocumento de prueba distribuido."

    uploaded, is_dup = await service.upload_file(
        UploadFileCommand(
            sender_id="user-alice",
            conversation_id="conv-1",
            client_file_id="client-file-001",
            original_filename="contrato.pdf",
            declared_content_type="application/pdf",
            raw_bytes=pdf_bytes,
            message_id=None,
            correlation_id="corr-upload-1",
            source_ip="127.0.0.1",
        )
    )
    assert is_dup is False
    assert uploaded.original_filename == "contrato.pdf"
    assert uploaded.size_bytes == len(pdf_bytes)

    # El blob en disco nunca debe contener texto plano
    blob_bytes = await container.blob_storage.get_blob(uploaded.storage_key)
    assert pdf_bytes not in blob_bytes

    # Replay idempotente retorna el mismo FILE_ID sin duplicar
    replayed, is_dup_2 = await service.upload_file(
        UploadFileCommand(
            sender_id="user-alice",
            conversation_id="conv-1",
            client_file_id="client-file-001",
            original_filename="contrato.pdf",
            declared_content_type="application/pdf",
            raw_bytes=pdf_bytes,
            message_id=None,
            correlation_id="corr-upload-2",
            source_ip="127.0.0.1",
        )
    )
    assert is_dup_2 is True
    assert replayed.file_id == uploaded.file_id
    assert len(file_repo.files) == 1

    # Otro participante activo (Bob) puede listar, ver metadatos y descargar
    listed = await service.list_conversation_files(
        ListConversationFilesQuery(
            conversation_id="conv-1",
            actor_id="user-bob",
            limit=20,
            offset=0,
            correlation_id="corr-list-1",
            source_ip="127.0.0.1",
        )
    )
    assert len(listed) == 1
    assert listed[0].file_id == uploaded.file_id

    meta = await service.get_file_metadata(
        GetFileQuery(
            file_id=uploaded.file_id,
            actor_id="user-bob",
            correlation_id="corr-meta-1",
            source_ip="127.0.0.1",
        )
    )
    assert meta.sha256_plaintext == uploaded.sha256_plaintext

    bundle = await service.download_file(
        DownloadFileQuery(
            file_id=uploaded.file_id,
            actor_id="user-bob",
            correlation_id="corr-dl-1",
            source_ip="127.0.0.1",
        )
    )
    assert bundle.plaintext_bytes == pdf_bytes
    assert bundle.safe_download_filename == "contrato.pdf"

    # El remitente (Alice) elimina el archivo y se limpia el blob
    deleted = await service.delete_file(
        DeleteFileCommand(
            file_id=uploaded.file_id,
            actor_id="user-alice",
            actor_roles=("USER",),
            correlation_id="corr-del-1",
            source_ip="127.0.0.1",
        )
    )
    assert deleted.is_deleted is True

    with pytest.raises(ResourceNotFoundError):
        await container.blob_storage.get_blob(uploaded.storage_key)

    actions = [ev["action"] for ev in audit.events]
    assert "FILE_UPLOADED" in actions
    assert "FILE_DOWNLOADED" in actions
    assert "FILE_DELETED" in actions


async def test_upload_cleans_blob_when_database_save_fails(
    tmp_path: Path,
    test_jwt_secret: str,
) -> None:
    """Si falla la persistencia en DATABASE_SERVICE_P1, se revierte el blob cifrado."""
    container, _, file_repo, _ = build_test_container(tmp_path, test_jwt_secret)
    file_repo.fail_on_save = True

    with pytest.raises(ConflictError):
        await container.file_service.upload_file(
            UploadFileCommand(
                sender_id="user-alice",
                conversation_id="conv-1",
                client_file_id="client-file-rollback",
                original_filename="notas.txt",
                declared_content_type="text/plain",
                raw_bytes=b"notas seguras",
                message_id=None,
                correlation_id="corr-rb-1",
                source_ip="127.0.0.1",
            )
        )

    enc_files = list((tmp_path / "storage").rglob("*.enc"))
    assert enc_files == []
