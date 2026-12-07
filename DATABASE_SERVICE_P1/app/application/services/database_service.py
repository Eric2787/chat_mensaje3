"""Servicio de aplicacion que coordina casos de uso sobre DatabaseRepository."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from app.application.commands.db_commands import (
    CreateFileCommand,
    CreateMessageCommand,
    CreateUserCommand,
)
from app.application.queries.db_queries import AuditEventsQuery, SearchUsersQuery
from app.domain.entities.models import (
    AuditEventEntity,
    BlockEntity,
    ChatFileEntity,
    ContactEntity,
    ConversationEntity,
    CredentialEntity,
    EncryptionKeyMetadataEntity,
    MessageDeliveryStatusEntity,
    MessageEntity,
    ParticipantEntity,
    RefreshTokenEntity,
    SessionEntity,
    UserEntity,
)
from app.domain.repositories.interfaces import DatabaseRepository
from app.utils.metrics import metrics_registry


class DatabaseApplicationService:
    """Orquesta operaciones de dominio y metricas sobre el repositorio configurado."""

    def __init__(self, repository: DatabaseRepository) -> None:
        """Inicializa el servicio con el repositorio inyectado."""
        self._repo = repository

    def health_check(self) -> bool:
        """Verifica disponibilidad del repositorio."""
        return self._repo.health_check()

    def create_user(self, cmd: CreateUserCommand) -> UserEntity:
        """Crea un nuevo usuario."""
        metrics_registry.inc("db_operations_total", {"operation": "create_user"})
        return self._repo.create_user(
            user_id=cmd.user_id,
            username=cmd.username,
            display_name=cmd.display_name,
            email=cmd.email,
            bio=cmd.bio,
            privacy_searchable=cmd.privacy_searchable,
            privacy_show_status=cmd.privacy_show_status,
        )

    def get_user(self, user_id: str) -> UserEntity:
        """Obtiene usuario por ID."""
        metrics_registry.inc("db_operations_total", {"operation": "get_user"})
        return self._repo.get_user(user_id)

    def get_user_by_username(self, username: str) -> UserEntity:
        """Obtiene usuario por username."""
        metrics_registry.inc("db_operations_total", {"operation": "get_user_by_username"})
        return self._repo.get_user_by_username(username)

    def update_user(
        self,
        user_id: str,
        *,
        display_name: str | None,
        bio: str | None,
        is_active: bool | None,
        privacy_searchable: bool | None,
        privacy_show_status: bool | None,
    ) -> UserEntity:
        """Actualiza usuario."""
        metrics_registry.inc("db_operations_total", {"operation": "update_user"})
        return self._repo.update_user(
            user_id,
            display_name=display_name,
            bio=bio,
            is_active=is_active,
            privacy_searchable=privacy_searchable,
            privacy_show_status=privacy_show_status,
        )

    def search_users(self, query: SearchUsersQuery) -> list[UserEntity]:
        """Busca usuarios por criterio."""
        metrics_registry.inc("db_operations_total", {"operation": "search_users"})
        return self._repo.search_users(query.query, query.limit, query.offset)

    def add_contact(
        self, owner_user_id: str, contact_user_id: str, alias_name: str | None
    ) -> ContactEntity:
        """Agrega contacto."""
        metrics_registry.inc("db_operations_total", {"operation": "add_contact"})
        return self._repo.add_contact(owner_user_id, contact_user_id, alias_name)

    def remove_contact(self, owner_user_id: str, contact_user_id: str) -> bool:
        """Elimina contacto."""
        metrics_registry.inc("db_operations_total", {"operation": "remove_contact"})
        return self._repo.remove_contact(owner_user_id, contact_user_id)

    def list_contacts(self, owner_user_id: str) -> list[ContactEntity]:
        """Lista contactos de un usuario."""
        metrics_registry.inc("db_operations_total", {"operation": "list_contacts"})
        return self._repo.list_contacts(owner_user_id)

    def add_block(
        self, blocker_user_id: str, blocked_user_id: str, reason: str | None
    ) -> BlockEntity:
        """Registra bloqueo."""
        metrics_registry.inc("db_operations_total", {"operation": "add_block"})
        return self._repo.add_block(blocker_user_id, blocked_user_id, reason)

    def remove_block(self, blocker_user_id: str, blocked_user_id: str) -> bool:
        """Elimina bloqueo."""
        metrics_registry.inc("db_operations_total", {"operation": "remove_block"})
        return self._repo.remove_block(blocker_user_id, blocked_user_id)

    def list_blocks(self, blocker_user_id: str) -> list[BlockEntity]:
        """Lista bloqueos."""
        metrics_registry.inc("db_operations_total", {"operation": "list_blocks"})
        return self._repo.list_blocks(blocker_user_id)

    def check_block(self, user_a: str, user_b: str) -> dict[str, bool]:
        """Verifica bloqueo bidireccional."""
        metrics_registry.inc("db_operations_total", {"operation": "check_block"})
        return self._repo.check_block(user_a, user_b)

    def create_credentials(
        self, *, user_id: str, password_hash: str, role_name: str, is_enabled: bool
    ) -> CredentialEntity:
        """Crea credenciales."""
        metrics_registry.inc("db_operations_total", {"operation": "create_credentials"})
        return self._repo.create_credentials(
            user_id=user_id,
            password_hash=password_hash,
            role_name=role_name,
            is_enabled=is_enabled,
        )

    def get_credentials_by_username(self, username: str) -> CredentialEntity:
        """Obtiene credenciales por username."""
        metrics_registry.inc("db_operations_total", {"operation": "get_credentials_by_username"})
        return self._repo.get_credentials_by_username(username)

    def get_credentials_by_user_id(self, user_id: str) -> CredentialEntity:
        """Obtiene credenciales por user_id."""
        metrics_registry.inc("db_operations_total", {"operation": "get_credentials_by_user_id"})
        return self._repo.get_credentials_by_user_id(user_id)

    def update_login_state(
        self,
        user_id: str,
        *,
        failed_attempts: int,
        locked_until_utc: datetime | None,
        is_enabled: bool | None,
    ) -> CredentialEntity:
        """Actualiza estado de login."""
        metrics_registry.inc("db_operations_total", {"operation": "update_login_state"})
        return self._repo.update_login_state(
            user_id,
            failed_attempts=failed_attempts,
            locked_until_utc=locked_until_utc,
            is_enabled=is_enabled,
        )

    def update_password_hash(self, user_id: str, password_hash: str) -> CredentialEntity:
        """Actualiza password hash."""
        metrics_registry.inc("db_operations_total", {"operation": "update_password_hash"})
        return self._repo.update_password_hash(user_id, password_hash)

    def create_session(
        self,
        *,
        session_id: str | None,
        user_id: str,
        token_family_id: str,
        source_ip: str,
        user_agent: str | None,
        expires_at_utc: datetime,
    ) -> SessionEntity:
        """Crea sesion."""
        metrics_registry.inc("db_operations_total", {"operation": "create_session"})
        return self._repo.create_session(
            session_id=session_id or str(uuid.uuid4()),
            user_id=user_id,
            token_family_id=token_family_id,
            source_ip=source_ip,
            user_agent=user_agent,
            expires_at_utc=expires_at_utc,
        )

    def get_session(self, session_id: str) -> SessionEntity:
        """Obtiene sesion."""
        metrics_registry.inc("db_operations_total", {"operation": "get_session"})
        return self._repo.get_session(session_id)

    def revoke_session(self, session_id: str, reason: str) -> SessionEntity:
        """Revoca sesion."""
        metrics_registry.inc("db_operations_total", {"operation": "revoke_session"})
        return self._repo.revoke_session(session_id, reason)

    def revoke_all_sessions(self, user_id: str, reason: str) -> int:
        """Revoca todas las sesiones de un usuario."""
        metrics_registry.inc("db_operations_total", {"operation": "revoke_all_sessions"})
        return self._repo.revoke_all_sessions(user_id, reason)

    def create_refresh_token(
        self,
        *,
        token_id: str | None,
        session_id: str,
        user_id: str,
        token_family_id: str,
        token_hash_sha256: str,
        parent_token_id: str | None,
        expires_at_utc: datetime,
    ) -> RefreshTokenEntity:
        """Crea refresh token."""
        metrics_registry.inc("db_operations_total", {"operation": "create_refresh_token"})
        return self._repo.create_refresh_token(
            token_id=token_id or str(uuid.uuid4()),
            session_id=session_id,
            user_id=user_id,
            token_family_id=token_family_id,
            token_hash_sha256=token_hash_sha256,
            parent_token_id=parent_token_id,
            expires_at_utc=expires_at_utc,
        )

    def get_refresh_token_by_hash(self, token_hash: str) -> RefreshTokenEntity:
        """Obtiene refresh token por hash."""
        metrics_registry.inc("db_operations_total", {"operation": "get_refresh_token_by_hash"})
        return self._repo.get_refresh_token_by_hash(token_hash)

    def mark_refresh_token_used(self, token_id: str) -> RefreshTokenEntity:
        """Marca refresh token como usado."""
        metrics_registry.inc("db_operations_total", {"operation": "mark_refresh_token_used"})
        return self._repo.mark_refresh_token_used(token_id)

    def revoke_refresh_token_family(self, token_family_id: str) -> int:
        """Revoca familia de refresh tokens."""
        metrics_registry.inc("db_operations_total", {"operation": "revoke_refresh_token_family"})
        return self._repo.revoke_refresh_token_family(token_family_id)

    def create_conversation(
        self,
        *,
        conversation_id: str | None,
        conversation_type: str,
        title: str | None,
        created_by: str,
        retention_days: int,
        participant_ids: list[str],
    ) -> ConversationEntity:
        """Crea conversacion."""
        metrics_registry.inc("db_operations_total", {"operation": "create_conversation"})
        return self._repo.create_conversation(
            conversation_id=conversation_id or str(uuid.uuid4()),
            conversation_type=conversation_type,
            title=title,
            created_by=created_by,
            retention_days=retention_days,
            participant_ids=participant_ids,
        )

    def list_conversations_for_user(self, user_id: str) -> list[ConversationEntity]:
        """Lista conversaciones para un usuario."""
        metrics_registry.inc("db_operations_total", {"operation": "list_conversations_for_user"})
        return self._repo.list_conversations_for_user(user_id)

    def get_conversation(self, conversation_id: str) -> ConversationEntity:
        """Obtiene conversacion."""
        metrics_registry.inc("db_operations_total", {"operation": "get_conversation"})
        return self._repo.get_conversation(conversation_id)

    def get_conversation_participant(
        self, conversation_id: str, user_id: str
    ) -> ParticipantEntity:
        """Obtiene participante de conversacion."""
        metrics_registry.inc("db_operations_total", {"operation": "get_conversation_participant"})
        return self._repo.get_conversation_participant(conversation_id, user_id)

    def create_message(self, cmd: CreateMessageCommand) -> MessageEntity:
        """Persiste mensaje cifrado con idempotencia."""
        metrics_registry.inc("db_operations_total", {"operation": "create_message"})
        return self._repo.create_message_idempotent(
            message_id=cmd.message_id,
            client_message_id=cmd.client_message_id,
            conversation_id=cmd.conversation_id,
            sender_id=cmd.sender_id,
            encrypted_payload=cmd.encrypted_payload,
            encryption_key_version=cmd.encryption_key_version,
            created_at_utc=cmd.created_at_utc,
            correlation_id=cmd.correlation_id,
            payload_size_bytes=cmd.payload_size_bytes,
        )

    def get_message(self, message_id: str) -> MessageEntity:
        """Obtiene mensaje."""
        metrics_registry.inc("db_operations_total", {"operation": "get_message"})
        return self._repo.get_message(message_id)

    def update_message_status(
        self, *, message_id: str, recipient_user_id: str, status: str
    ) -> MessageDeliveryStatusEntity:
        """Actualiza estado de entrega/lectura."""
        metrics_registry.inc("db_operations_total", {"operation": "update_message_status"})
        return self._repo.update_message_delivery_status(
            message_id=message_id,
            recipient_user_id=recipient_user_id,
            status=status,
        )

    def list_history(
        self, conversation_id: str, limit: int, offset: int
    ) -> list[MessageEntity]:
        """Lista historial de mensajes."""
        metrics_registry.inc("db_operations_total", {"operation": "list_history"})
        return self._repo.list_conversation_history(conversation_id, limit, offset)

    def append_audit_event(self, event_data: dict[str, Any]) -> AuditEventEntity:
        """Registra evento de auditoria append-only."""
        metrics_registry.inc("db_operations_total", {"operation": "append_audit_event"})
        return self._repo.append_audit_event(event_data)

    def list_audit_events(self, query: AuditEventsQuery) -> list[AuditEventEntity]:
        """Lista eventos de auditoria."""
        metrics_registry.inc("db_operations_total", {"operation": "list_audit_events"})
        return self._repo.list_audit_events(
            service_name=query.service_name,
            actor_id=query.actor_id,
            action=query.action,
            resource_type=query.resource_type,
            result=query.result,
            correlation_id=query.correlation_id,
            limit=query.limit,
            offset=query.offset,
        )

    def get_latest_audit_hash(self) -> str:
        """Retorna el ultimo hash de auditoria."""
        metrics_registry.inc("db_operations_total", {"operation": "get_latest_audit_hash"})
        return self._repo.get_latest_audit_hash()

    def list_encryption_keys(self) -> list[EncryptionKeyMetadataEntity]:
        """Lista metadatos de claves."""
        metrics_registry.inc("db_operations_total", {"operation": "list_encryption_keys"})
        return self._repo.list_encryption_keys()

    def rotate_encryption_keys(
        self, new_key_version: str, purposes: list[str]
    ) -> list[EncryptionKeyMetadataEntity]:
        """Rota metadatos de claves."""
        metrics_registry.inc("db_operations_total", {"operation": "rotate_encryption_keys"})
        return self._repo.rotate_encryption_keys(new_key_version, purposes)

    def create_file(self, cmd: CreateFileCommand) -> ChatFileEntity:
        """Persiste metadatos de archivo cifrado con idempotencia."""
        metrics_registry.inc("db_operations_total", {"operation": "create_file"})
        return self._repo.create_file_idempotent(
            file_id=cmd.file_id,
            client_file_id=cmd.client_file_id,
            conversation_id=cmd.conversation_id,
            sender_id=cmd.sender_id,
            message_id=cmd.message_id,
            original_filename=cmd.original_filename,
            content_type=cmd.content_type,
            size_bytes=cmd.size_bytes,
            encrypted_size_bytes=cmd.encrypted_size_bytes,
            sha256_plaintext=cmd.sha256_plaintext,
            storage_key=cmd.storage_key,
            wrapped_dek_ciphertext=cmd.wrapped_dek_ciphertext,
            wrapped_dek_nonce=cmd.wrapped_dek_nonce,
            file_nonce=cmd.file_nonce,
            encryption_key_version=cmd.encryption_key_version,
            correlation_id=cmd.correlation_id,
        )

    def get_file(self, file_id: str) -> ChatFileEntity:
        """Obtiene metadatos de archivo activo por FILE_ID."""
        metrics_registry.inc("db_operations_total", {"operation": "get_file"})
        return self._repo.get_file(file_id)

    def get_file_by_idempotency(
        self, *, conversation_id: str, sender_id: str, client_file_id: str
    ) -> ChatFileEntity | None:
        """Busca un archivo por clave de idempotencia."""
        metrics_registry.inc("db_operations_total", {"operation": "get_file_by_idempotency"})
        return self._repo.get_file_by_idempotency(
            conversation_id=conversation_id,
            sender_id=sender_id,
            client_file_id=client_file_id,
        )

    def list_conversation_files(
        self, conversation_id: str, limit: int, offset: int
    ) -> list[ChatFileEntity]:
        """Lista archivos activos de una conversacion."""
        metrics_registry.inc("db_operations_total", {"operation": "list_conversation_files"})
        return self._repo.list_conversation_files(conversation_id, limit, offset)

    def soft_delete_file(self, file_id: str) -> ChatFileEntity:
        """Elimina logicamente un archivo de una conversacion."""
        metrics_registry.inc("db_operations_total", {"operation": "soft_delete_file"})
        return self._repo.soft_delete_file(file_id)
