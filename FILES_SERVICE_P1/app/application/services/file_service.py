"""Servicio de aplicacion para subida cifrada, listado, descarga y borrado de archivos."""

from __future__ import annotations

import logging
import uuid

from app.application.commands import DeleteFileCommand, UploadFileCommand
from app.application.queries import (
    DownloadFileQuery,
    GetFileQuery,
    ListConversationFilesQuery,
)
from app.domain.entities import (
    ChatFile,
    Conversation,
    FileDownloadBundle,
)
from app.domain.exceptions import (
    FileIntegrityError,
    ForbiddenFileAccessError,
    ResourceNotFoundError,
    ServiceBaseError,
    UserBlockedError,
)
from app.domain.repositories import (
    AuditGateway,
    ConversationAccessRepository,
    EncryptedBlobStorage,
    FileMetadataRepository,
    KeyWrappingGateway,
)
from app.domain.value_objects import ConversationType, FileStatus, build_file_aad
from app.infrastructure.logging.logger import log_structured_event
from app.infrastructure.storage.local_encrypted_storage import LocalEncryptedBlobStorage
from app.security.file_crypto import FileCryptoEngine
from app.security.file_validator import (
    sanitize_filename,
    validate_file_content,
    validate_identifier,
)
from app.utils.metrics import metrics_registry
from app.utils.time_utils import utc_now
from settings import Settings

_PRIVILEGED_DELETE_ROLES: frozenset[str] = frozenset({"ADMIN", "MODERATOR"})


class FileApplicationService:
    """Orquesta validacion, cifrado por sobre, almacenamiento, auditoria y anti-IDOR."""

    def __init__(
        self,
        *,
        conversation_repo: ConversationAccessRepository,
        file_repo: FileMetadataRepository,
        blob_storage: EncryptedBlobStorage,
        key_gateway: KeyWrappingGateway,
        audit_gateway: AuditGateway,
        crypto_engine: FileCryptoEngine,
        settings: Settings,
    ) -> None:
        """Inicializa puertos hexagonales y motor criptografico local."""
        self._conversation_repo = conversation_repo
        self._file_repo = file_repo
        self._blob_storage = blob_storage
        self._key_gateway = key_gateway
        self._audit = audit_gateway
        self._crypto = crypto_engine
        self._settings = settings

    async def upload_file(self, command: UploadFileCommand) -> tuple[ChatFile, bool]:
        """Valida, cifra con DEK efimera envuelta y persiste metadatos y blob cifrado."""
        try:
            sender_id = validate_identifier(command.sender_id, "sender_id")
            conversation_id = validate_identifier(command.conversation_id, "conversation_id")
            client_file_id = validate_identifier(
                command.client_file_id, "client_file_id", max_length=64
            )
            message_id = (
                validate_identifier(command.message_id, "message_id")
                if command.message_id
                else None
            )
            safe_filename, normalized_mime, _, actual_size = validate_file_content(
                raw_filename=command.original_filename,
                declared_content_type=command.declared_content_type,
                data=command.raw_bytes,
                settings=self._settings,
            )
        except ServiceBaseError as exc:
            metrics_registry.inc("files_rejected_total", {"reason": exc.code})
            raise

        # 1. Verificacion previa de idempotencia antes de cifrar o escribir blobs
        existing = await self._file_repo.find_by_idempotency_key(
            conversation_id=conversation_id,
            sender_id=sender_id,
            client_file_id=client_file_id,
            correlation_id=command.correlation_id,
        )
        if existing is not None:
            metrics_registry.inc("files_uploaded_total", {"status": "idempotent_replay"})
            return existing, True

        # 2. Autorizacion de membresia activa (anti-IDOR)
        conversation = await self._load_authorized_conversation(
            conversation_id=conversation_id,
            user_id=sender_id,
            correlation_id=command.correlation_id,
            source_ip=command.source_ip,
        )

        # 3. Verificacion de bloqueos entre remitente y destinatarios
        active_participants = [p.user_id for p in conversation.participants if p.is_active]
        await self._enforce_no_blocks(
            conversation=conversation,
            sender_id=sender_id,
            active_participants=active_participants,
            correlation_id=command.correlation_id,
            source_ip=command.source_ip,
        )

        # 4. Cifrado AES-256-GCM del binario con DEK efimera + envoltura en ENCRYPTION_SERVICE_P1
        file_id = str(uuid.uuid4())
        storage_key = LocalEncryptedBlobStorage.build_storage_key(file_id)

        # Calculamos SHA-256 mediante encrypt_bytes usando AAD canonico con ese mismo digest
        import hashlib

        sha256_plaintext = hashlib.sha256(command.raw_bytes).hexdigest()
        aad = build_file_aad(
            file_id=file_id,
            conversation_id=conversation_id,
            sender_id=sender_id,
            sha256_plaintext=sha256_plaintext,
            content_type=normalized_mime,
        )
        encrypted_payload = self._crypto.encrypt_bytes(command.raw_bytes, aad)
        wrapped_dek = await self._key_gateway.wrap_dek(
            dek_b64=encrypted_payload.dek_b64,
            file_id=file_id,
            conversation_id=conversation_id,
            sender_id=sender_id,
            sha256_plaintext=encrypted_payload.sha256_plaintext,
            correlation_id=command.correlation_id,
        )

        # 5. Guardar blob cifrado atomico y luego metadatos en DATABASE_SERVICE_P1
        await self._blob_storage.put_blob(storage_key, encrypted_payload.ciphertext_bytes)

        candidate = ChatFile(
            file_id=file_id,
            client_file_id=client_file_id,
            conversation_id=conversation_id,
            sender_id=sender_id,
            message_id=message_id,
            original_filename=safe_filename,
            content_type=normalized_mime,
            size_bytes=actual_size,
            encrypted_size_bytes=len(encrypted_payload.ciphertext_bytes),
            sha256_plaintext=encrypted_payload.sha256_plaintext,
            storage_key=storage_key,
            wrapped_dek_ciphertext=wrapped_dek.ciphertext_b64,
            wrapped_dek_nonce=wrapped_dek.nonce_b64,
            file_nonce=encrypted_payload.file_nonce_b64,
            encryption_key_version=wrapped_dek.encryption_key_version,
            status=FileStatus.AVAILABLE,
            is_deleted=False,
            correlation_id=command.correlation_id,
            created_at_utc=utc_now(),
            deleted_at_utc=None,
        )

        try:
            persisted, is_duplicate = await self._file_repo.save_file(
                file_record=candidate,
                correlation_id=command.correlation_id,
            )
        except Exception:
            await self._blob_storage.delete_blob(storage_key)
            raise

        if is_duplicate:
            if persisted.storage_key != storage_key:
                await self._blob_storage.delete_blob(storage_key)
            metrics_registry.inc("files_uploaded_total", {"status": "idempotent_replay"})
            return persisted, True

        # 6. Registro de auditoria sin material binario ni DEKs
        await self._audit.record_event(
            actor_id=sender_id,
            actor_type="USER",
            action="FILE_UPLOADED",
            resource_type="CHAT_FILE",
            resource_id=persisted.file_id,
            source_ip=command.source_ip,
            result="SUCCESS",
            correlation_id=command.correlation_id,
            metadata={
                "conversation_id": persisted.conversation_id,
                "content_type": persisted.content_type,
                "size_bytes": persisted.size_bytes,
                "sha256_plaintext": persisted.sha256_plaintext,
                "encryption_key_version": persisted.encryption_key_version,
            },
        )

        metrics_registry.inc("files_uploaded_total", {"status": "uploaded"})
        metrics_registry.inc("files_bytes_transferred_total", {"direction": "upload"}, actual_size)
        log_structured_event(
            level=logging.INFO,
            event_name="file_uploaded",
            result="SUCCESS",
            actor_id=sender_id,
            correlation_id=command.correlation_id,
            source_ip=command.source_ip,
            details={
                "file_id": persisted.file_id,
                "conversation_id": persisted.conversation_id,
                "content_type": persisted.content_type,
                "size_bytes": persisted.size_bytes,
            },
        )
        return persisted, False

    async def get_file_metadata(self, query: GetFileQuery) -> ChatFile:
        """Devuelve metadatos de un archivo validando membresia activa en la conversacion."""
        file_id = validate_identifier(query.file_id, "file_id")
        actor_id = validate_identifier(query.actor_id, "actor_id")
        record = await self._load_active_file(file_id, query.correlation_id)
        await self._load_authorized_conversation(
            conversation_id=record.conversation_id,
            user_id=actor_id,
            correlation_id=query.correlation_id,
            source_ip=query.source_ip,
        )
        return record

    async def list_conversation_files(self, query: ListConversationFilesQuery) -> list[ChatFile]:
        """Lista archivos activos de una conversacion previa validacion anti-IDOR."""
        conversation_id = validate_identifier(query.conversation_id, "conversation_id")
        actor_id = validate_identifier(query.actor_id, "actor_id")
        await self._load_authorized_conversation(
            conversation_id=conversation_id,
            user_id=actor_id,
            correlation_id=query.correlation_id,
            source_ip=query.source_ip,
        )
        return await self._file_repo.list_conversation_files(
            conversation_id=conversation_id,
            limit=query.limit,
            offset=query.offset,
            correlation_id=query.correlation_id,
        )

    async def download_file(self, query: DownloadFileQuery) -> FileDownloadBundle:
        """Valida membresia, desenvuelve DEK, descifra y verifica integridad SHA-256."""
        file_id = validate_identifier(query.file_id, "file_id")
        actor_id = validate_identifier(query.actor_id, "actor_id")
        record = await self._load_active_file(file_id, query.correlation_id)

        await self._load_authorized_conversation(
            conversation_id=record.conversation_id,
            user_id=actor_id,
            correlation_id=query.correlation_id,
            source_ip=query.source_ip,
        )

        dek_b64 = await self._key_gateway.unwrap_dek(
            wrapped_dek_ciphertext=record.wrapped_dek_ciphertext,
            wrapped_dek_nonce=record.wrapped_dek_nonce,
            encryption_key_version=record.encryption_key_version,
            file_id=record.file_id,
            conversation_id=record.conversation_id,
            sender_id=record.sender_id,
            sha256_plaintext=record.sha256_plaintext,
            correlation_id=query.correlation_id,
        )
        ciphertext = await self._blob_storage.get_blob(record.storage_key)
        aad = build_file_aad(
            file_id=record.file_id,
            conversation_id=record.conversation_id,
            sender_id=record.sender_id,
            sha256_plaintext=record.sha256_plaintext,
            content_type=record.content_type,
        )
        try:
            plaintext = self._crypto.decrypt_bytes(
                ciphertext_bytes=ciphertext,
                file_nonce_b64=record.file_nonce,
                dek_b64=dek_b64,
                aad=aad,
                expected_sha256=record.sha256_plaintext,
            )
        except FileIntegrityError:
            metrics_registry.inc("files_integrity_failures_total", {"stage": "decrypt"})
            await self._audit.record_event(
                actor_id=actor_id,
                actor_type="USER",
                action="FILE_INTEGRITY_FAILED",
                resource_type="CHAT_FILE",
                resource_id=record.file_id,
                source_ip=query.source_ip,
                result="ERROR",
                correlation_id=query.correlation_id,
                metadata={"conversation_id": record.conversation_id},
            )
            raise

        _, safe_download_name = sanitize_filename(record.original_filename)
        await self._audit.record_event(
            actor_id=actor_id,
            actor_type="USER",
            action="FILE_DOWNLOADED",
            resource_type="CHAT_FILE",
            resource_id=record.file_id,
            source_ip=query.source_ip,
            result="SUCCESS",
            correlation_id=query.correlation_id,
            metadata={
                "conversation_id": record.conversation_id,
                "size_bytes": record.size_bytes,
            },
        )
        metrics_registry.inc("files_downloaded_total", {"status": "success"})
        metrics_registry.inc(
            "files_bytes_transferred_total", {"direction": "download"}, len(plaintext)
        )
        return FileDownloadBundle(
            metadata=record,
            plaintext_bytes=plaintext,
            safe_download_filename=safe_download_name,
        )

    async def delete_file(self, command: DeleteFileCommand) -> ChatFile:
        """Elimina logicamente un archivo si el actor es remitente, ADMIN o MODERATOR."""
        file_id = validate_identifier(command.file_id, "file_id")
        actor_id = validate_identifier(command.actor_id, "actor_id")
        record = await self._load_active_file(file_id, command.correlation_id)

        await self._load_authorized_conversation(
            conversation_id=record.conversation_id,
            user_id=actor_id,
            correlation_id=command.correlation_id,
            source_ip=command.source_ip,
        )

        is_owner = record.sender_id == actor_id
        is_privileged = any(role.upper() in _PRIVILEGED_DELETE_ROLES for role in command.actor_roles)
        if not is_owner and not is_privileged:
            metrics_registry.inc("files_rejected_total", {"reason": "FORBIDDEN_FILE_DELETE"})
            await self._audit.record_event(
                actor_id=actor_id,
                actor_type="USER",
                action="FILE_DELETE_DENIED",
                resource_type="CHAT_FILE",
                resource_id=file_id,
                source_ip=command.source_ip,
                result="DENIED",
                correlation_id=command.correlation_id,
                metadata={"conversation_id": record.conversation_id},
            )
            raise ForbiddenFileAccessError(
                message="Solo el remitente o un administrador puede eliminar este archivo.",
                code="FORBIDDEN_FILE_DELETE",
            )

        deleted_record = await self._file_repo.soft_delete_file(
            file_id=file_id,
            correlation_id=command.correlation_id,
        )
        await self._blob_storage.delete_blob(record.storage_key)

        await self._audit.record_event(
            actor_id=actor_id,
            actor_type="USER",
            action="FILE_DELETED",
            resource_type="CHAT_FILE",
            resource_id=file_id,
            source_ip=command.source_ip,
            result="SUCCESS",
            correlation_id=command.correlation_id,
            metadata={"conversation_id": record.conversation_id},
        )
        metrics_registry.inc("files_deleted_total", {"status": "deleted"})
        return deleted_record

    async def _load_active_file(self, file_id: str, correlation_id: str) -> ChatFile:
        """Carga un archivo existente y activo."""
        record = await self._file_repo.get_file(file_id=file_id, correlation_id=correlation_id)
        if record is None or record.is_deleted:
            raise ResourceNotFoundError(
                message="Archivo no encontrado.",
                code="FILE_NOT_FOUND",
            )
        return record

    async def _load_authorized_conversation(
        self,
        *,
        conversation_id: str,
        user_id: str,
        correlation_id: str,
        source_ip: str,
    ) -> Conversation:
        """Carga conversacion y valida membresia activa (anti-IDOR)."""
        conversation = await self._conversation_repo.get_conversation(
            conversation_id=conversation_id,
            correlation_id=correlation_id,
        )
        if conversation is None:
            metrics_registry.inc("files_rejected_total", {"reason": "CONVERSATION_NOT_FOUND"})
            raise ResourceNotFoundError(
                message="La conversacion solicitada no existe.",
                code="CONVERSATION_NOT_FOUND",
            )

        is_active_member = any(
            p.user_id == user_id and p.is_active for p in conversation.participants
        )
        if not is_active_member:
            metrics_registry.inc("files_rejected_total", {"reason": "FORBIDDEN_FILE_ACCESS"})
            await self._audit.record_event(
                actor_id=user_id,
                actor_type="USER",
                action="FILE_ACCESS_DENIED",
                resource_type="CHAT_CONVERSATION",
                resource_id=conversation_id,
                source_ip=source_ip,
                result="DENIED",
                correlation_id=correlation_id,
                metadata={"reason": "NOT_ACTIVE_PARTICIPANT"},
            )
            raise ForbiddenFileAccessError()

        return conversation

    async def _enforce_no_blocks(
        self,
        *,
        conversation: Conversation,
        sender_id: str,
        active_participants: list[str],
        correlation_id: str,
        source_ip: str,
    ) -> None:
        """Verifica bloqueos entre remitente y destinatarios antes de cifrar o guardar."""
        others = [uid for uid in active_participants if uid != sender_id]
        if conversation.conversation_type == ConversationType.DIRECT:
            for recipient_id in others:
                if await self._conversation_repo.is_user_blocked(
                    sender_id=sender_id,
                    recipient_id=recipient_id,
                    correlation_id=correlation_id,
                ):
                    metrics_registry.inc("files_rejected_total", {"reason": "USER_BLOCKED"})
                    await self._audit.record_event(
                        actor_id=sender_id,
                        actor_type="USER",
                        action="FILE_UPLOAD_BLOCKED",
                        resource_type="CHAT_CONVERSATION",
                        resource_id=conversation.conversation_id,
                        source_ip=source_ip,
                        result="DENIED",
                        correlation_id=correlation_id,
                        metadata={"reason": "USER_BLOCKED"},
                    )
                    raise UserBlockedError()
        elif others:
            blocked_flags = [
                await self._conversation_repo.is_user_blocked(
                    sender_id=sender_id,
                    recipient_id=recipient_id,
                    correlation_id=correlation_id,
                )
                for recipient_id in others
            ]
            if all(blocked_flags):
                metrics_registry.inc("files_rejected_total", {"reason": "USER_BLOCKED"})
                raise UserBlockedError()
