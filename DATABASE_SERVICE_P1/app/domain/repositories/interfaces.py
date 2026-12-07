"""Contrato de repositorio unificado para backends Oracle e In-Memory."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any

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


class DatabaseRepository(ABC):
    """Puerto de persistencia de dominio para DATABASE_SERVICE_P1."""

    @abstractmethod
    def health_check(self) -> bool:
        """Verifica la salud del backend de base de datos."""
        raise NotImplementedError("health_check debe implementarse.")

    @abstractmethod
    def create_user(
        self,
        *,
        user_id: str,
        username: str,
        display_name: str,
        email: str,
        bio: str | None,
        privacy_searchable: bool,
        privacy_show_status: bool,
    ) -> UserEntity:
        """Crea un usuario en CHAT_USERS."""
        raise NotImplementedError("create_user debe implementarse.")

    @abstractmethod
    def get_user(self, user_id: str) -> UserEntity:
        """Obtiene un usuario por USER_ID."""
        raise NotImplementedError("get_user debe implementarse.")

    @abstractmethod
    def get_user_by_username(self, username: str) -> UserEntity:
        """Obtiene un usuario por USERNAME."""
        raise NotImplementedError("get_user_by_username debe implementarse.")

    @abstractmethod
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
        """Actualiza campos editables de CHAT_USERS."""
        raise NotImplementedError("update_user debe implementarse.")

    @abstractmethod
    def search_users(self, query: str, limit: int, offset: int) -> list[UserEntity]:
        """Busca usuarios activos y buscables por username o display_name."""
        raise NotImplementedError("search_users debe implementarse.")

    @abstractmethod
    def add_contact(
        self, owner_user_id: str, contact_user_id: str, alias_name: str | None
    ) -> ContactEntity:
        """Agrega un contacto en USER_CONTACTS."""
        raise NotImplementedError("add_contact debe implementarse.")

    @abstractmethod
    def remove_contact(self, owner_user_id: str, contact_user_id: str) -> bool:
        """Elimina un contacto en USER_CONTACTS."""
        raise NotImplementedError("remove_contact debe implementarse.")

    @abstractmethod
    def list_contacts(self, owner_user_id: str) -> list[ContactEntity]:
        """Lista contactos de un usuario."""
        raise NotImplementedError("list_contacts debe implementarse.")

    @abstractmethod
    def add_block(
        self, blocker_user_id: str, blocked_user_id: str, reason: str | None
    ) -> BlockEntity:
        """Registra un bloqueo en USER_BLOCKS."""
        raise NotImplementedError("add_block debe implementarse.")

    @abstractmethod
    def remove_block(self, blocker_user_id: str, blocked_user_id: str) -> bool:
        """Elimina un bloqueo en USER_BLOCKS."""
        raise NotImplementedError("remove_block debe implementarse.")

    @abstractmethod
    def list_blocks(self, blocker_user_id: str) -> list[BlockEntity]:
        """Lista bloqueos creados por un usuario."""
        raise NotImplementedError("list_blocks debe implementarse.")

    @abstractmethod
    def check_block(self, user_a: str, user_b: str) -> dict[str, bool]:
        """Verifica si existe bloqueo en cualquier direccion entre dos usuarios."""
        raise NotImplementedError("check_block debe implementarse.")

    @abstractmethod
    def create_credentials(
        self,
        *,
        user_id: str,
        password_hash: str,
        role_name: str,
        is_enabled: bool,
    ) -> CredentialEntity:
        """Crea credenciales para un usuario existente."""
        raise NotImplementedError("create_credentials debe implementarse.")

    @abstractmethod
    def get_credentials_by_username(self, username: str) -> CredentialEntity:
        """Obtiene credenciales por username."""
        raise NotImplementedError("get_credentials_by_username debe implementarse.")

    @abstractmethod
    def get_credentials_by_user_id(self, user_id: str) -> CredentialEntity:
        """Obtiene credenciales por user_id."""
        raise NotImplementedError("get_credentials_by_user_id debe implementarse.")

    @abstractmethod
    def update_login_state(
        self,
        user_id: str,
        *,
        failed_attempts: int,
        locked_until_utc: datetime | None,
        is_enabled: bool | None,
    ) -> CredentialEntity:
        """Actualiza intentos fallidos, bloqueo temporal o estado habilitado."""
        raise NotImplementedError("update_login_state debe implementarse.")

    @abstractmethod
    def update_password_hash(self, user_id: str, password_hash: str) -> CredentialEntity:
        """Actualiza el hash de contrasena y restablece intentos fallidos."""
        raise NotImplementedError("update_password_hash debe implementarse.")

    @abstractmethod
    def create_session(
        self,
        *,
        session_id: str,
        user_id: str,
        token_family_id: str,
        source_ip: str,
        user_agent: str | None,
        expires_at_utc: datetime,
    ) -> SessionEntity:
        """Crea una sesion en AUTH_SESSIONS."""
        raise NotImplementedError("create_session debe implementarse.")

    @abstractmethod
    def get_session(self, session_id: str) -> SessionEntity:
        """Obtiene una sesion por SESSION_ID."""
        raise NotImplementedError("get_session debe implementarse.")

    @abstractmethod
    def revoke_session(self, session_id: str, reason: str) -> SessionEntity:
        """Revoca una sesion especifica."""
        raise NotImplementedError("revoke_session debe implementarse.")

    @abstractmethod
    def revoke_all_sessions(self, user_id: str, reason: str) -> int:
        """Revoca todas las sesiones activas de un usuario."""
        raise NotImplementedError("revoke_all_sessions debe implementarse.")

    @abstractmethod
    def create_refresh_token(
        self,
        *,
        token_id: str,
        session_id: str,
        user_id: str,
        token_family_id: str,
        token_hash_sha256: str,
        parent_token_id: str | None,
        expires_at_utc: datetime,
    ) -> RefreshTokenEntity:
        """Registra un refresh token rotativo."""
        raise NotImplementedError("create_refresh_token debe implementarse.")

    @abstractmethod
    def get_refresh_token_by_hash(self, token_hash: str) -> RefreshTokenEntity:
        """Consulta un refresh token por su hash SHA-256."""
        raise NotImplementedError("get_refresh_token_by_hash debe implementarse.")

    @abstractmethod
    def mark_refresh_token_used(self, token_id: str) -> RefreshTokenEntity:
        """Marca un refresh token como usado."""
        raise NotImplementedError("mark_refresh_token_used debe implementarse.")

    @abstractmethod
    def revoke_refresh_token_family(self, token_family_id: str) -> int:
        """Revoca todos los refresh tokens de una familia."""
        raise NotImplementedError("revoke_refresh_token_family debe implementarse.")

    @abstractmethod
    def create_conversation(
        self,
        *,
        conversation_id: str,
        conversation_type: str,
        title: str | None,
        created_by: str,
        retention_days: int,
        participant_ids: list[str],
    ) -> ConversationEntity:
        """Crea una conversacion y sus participantes."""
        raise NotImplementedError("create_conversation debe implementarse.")

    @abstractmethod
    def list_conversations_for_user(self, user_id: str) -> list[ConversationEntity]:
        """Lista conversaciones activas de un usuario."""
        raise NotImplementedError("list_conversations_for_user debe implementarse.")

    @abstractmethod
    def get_conversation(self, conversation_id: str) -> ConversationEntity:
        """Obtiene una conversacion con sus participantes."""
        raise NotImplementedError("get_conversation debe implementarse.")

    @abstractmethod
    def get_conversation_participant(
        self, conversation_id: str, user_id: str
    ) -> ParticipantEntity:
        """Obtiene la membresia de un usuario en una conversacion."""
        raise NotImplementedError("get_conversation_participant debe implementarse.")

    @abstractmethod
    def create_message_idempotent(
        self,
        *,
        message_id: str,
        client_message_id: str,
        conversation_id: str,
        sender_id: str,
        encrypted_payload: str,
        encryption_key_version: str,
        created_at_utc: datetime,
        correlation_id: str,
        payload_size_bytes: int,
    ) -> MessageEntity:
        """Persiste un mensaje cifrado garantizando idempotencia por clave logica."""
        raise NotImplementedError("create_message_idempotent debe implementarse.")

    @abstractmethod
    def get_message(self, message_id: str) -> MessageEntity:
        """Obtiene un mensaje por MESSAGE_ID."""
        raise NotImplementedError("get_message debe implementarse.")

    @abstractmethod
    def update_message_delivery_status(
        self,
        *,
        message_id: str,
        recipient_user_id: str,
        status: str,
    ) -> MessageDeliveryStatusEntity:
        """Actualiza estado de entrega/lectura por destinatario."""
        raise NotImplementedError("update_message_delivery_status debe implementarse.")

    @abstractmethod
    def list_conversation_history(
        self, conversation_id: str, limit: int, offset: int
    ) -> list[MessageEntity]:
        """Lista mensajes de una conversacion en orden cronologico."""
        raise NotImplementedError("list_conversation_history debe implementarse.")

    @abstractmethod
    def append_audit_event(self, event_data: dict[str, Any]) -> AuditEventEntity:
        """Inserta un evento append-only en AUDIT_EVENTS."""
        raise NotImplementedError("append_audit_event debe implementarse.")

    @abstractmethod
    def list_audit_events(
        self,
        *,
        service_name: str | None = None,
        actor_id: str | None = None,
        action: str | None = None,
        resource_type: str | None = None,
        result: str | None = None,
        correlation_id: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[AuditEventEntity]:
        """Consulta eventos de auditoria en orden de secuencia."""
        raise NotImplementedError("list_audit_events debe implementarse.")

    @abstractmethod
    def get_latest_audit_hash(self) -> str:
        """Retorna el ultimo EVENT_HASH o el hash genesis de 64 ceros."""
        raise NotImplementedError("get_latest_audit_hash debe implementarse.")

    @abstractmethod
    def list_encryption_keys(self) -> list[EncryptionKeyMetadataEntity]:
        """Lista metadatos de versiones de claves de cifrado."""
        raise NotImplementedError("list_encryption_keys debe implementarse.")

    @abstractmethod
    def rotate_encryption_keys(
        self, new_key_version: str, purposes: list[str]
    ) -> list[EncryptionKeyMetadataEntity]:
        """Marca claves activas anteriores como DECRYPT_ONLY y registra la nueva version ACTIVE."""
        raise NotImplementedError("rotate_encryption_keys debe implementarse.")

    @abstractmethod
    def create_file_idempotent(
        self,
        *,
        file_id: str,
        client_file_id: str,
        conversation_id: str,
        sender_id: str,
        message_id: str | None,
        original_filename: str,
        content_type: str,
        size_bytes: int,
        encrypted_size_bytes: int,
        sha256_plaintext: str,
        storage_key: str,
        wrapped_dek_ciphertext: str,
        wrapped_dek_nonce: str,
        file_nonce: str,
        encryption_key_version: str,
        correlation_id: str,
    ) -> ChatFileEntity:
        """Persiste metadatos de archivo cifrado garantizando idempotencia por clave logica."""
        raise NotImplementedError("create_file_idempotent debe implementarse.")

    @abstractmethod
    def get_file(self, file_id: str) -> ChatFileEntity:
        """Obtiene metadatos de archivo por FILE_ID."""
        raise NotImplementedError("get_file debe implementarse.")

    @abstractmethod
    def get_file_by_idempotency(
        self,
        *,
        conversation_id: str,
        sender_id: str,
        client_file_id: str,
    ) -> ChatFileEntity | None:
        """Busca un archivo por su clave logica de idempotencia."""
        raise NotImplementedError("get_file_by_idempotency debe implementarse.")

    @abstractmethod
    def list_conversation_files(
        self, conversation_id: str, limit: int, offset: int
    ) -> list[ChatFileEntity]:
        """Lista archivos activos (no eliminados) de una conversacion."""
        raise NotImplementedError("list_conversation_files debe implementarse.")

    @abstractmethod
    def soft_delete_file(self, file_id: str) -> ChatFileEntity:
        """Marca un archivo como eliminado logicamente en CHAT_FILES."""
        raise NotImplementedError("soft_delete_file debe implementarse.")
