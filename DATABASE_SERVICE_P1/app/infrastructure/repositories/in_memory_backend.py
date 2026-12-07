"""Backend en memoria thread-safe para pruebas sin instancia Oracle."""

from __future__ import annotations

import json
import threading
from datetime import UTC, datetime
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
from app.domain.exceptions.db_exceptions import (
    DomainConstraintError,
    DuplicateResourceError,
    ResourceNotFoundError,
)
from app.domain.repositories.interfaces import DatabaseRepository
from app.domain.value_objects.db_types import (
    AuditResult,
    ConversationType,
    FileStatus,
    KeyPurpose,
    KeyStatus,
    MessageStatus,
    ParticipantRole,
    RoleName,
)


class InMemoryDatabaseBackend(DatabaseRepository):
    """Almacenamiento en memoria que replica restricciones del esquema Oracle 19c."""

    def __init__(self) -> None:
        """Inicializa colecciones thread-safe y claves de cifrado iniciales."""
        self._lock = threading.RLock()
        self._users: dict[str, UserEntity] = {}
        self._username_index: dict[str, str] = {}
        self._email_index: dict[str, str] = {}
        self._contacts: dict[tuple[str, str], ContactEntity] = {}
        self._blocks: dict[tuple[str, str], BlockEntity] = {}
        self._credentials: dict[str, CredentialEntity] = {}
        self._sessions: dict[str, SessionEntity] = {}
        self._refresh_tokens: dict[str, RefreshTokenEntity] = {}
        self._refresh_hash_index: dict[str, str] = {}
        self._conversations: dict[str, ConversationEntity] = {}
        self._participants: dict[tuple[str, str], ParticipantEntity] = {}
        self._messages: dict[str, MessageEntity] = {}
        self._message_idempotency: dict[tuple[str, str, str], str] = {}
        self._delivery_statuses: dict[tuple[str, str], MessageDeliveryStatusEntity] = {}
        self._files: dict[str, ChatFileEntity] = {}
        self._file_idempotency: dict[tuple[str, str, str], str] = {}
        self._audit_events: list[AuditEventEntity] = []
        self._audit_hashes: set[str] = set()
        now = datetime.now(UTC)
        self._encryption_keys: dict[tuple[str, str], EncryptionKeyMetadataEntity] = {
            ("v1", purpose.value): EncryptionKeyMetadataEntity(
                key_version="v1",
                key_purpose=purpose.value,
                algorithm="AES-256-GCM",
                kdf_algorithm="HKDF-SHA-256",
                status=KeyStatus.ACTIVE.value,
                created_at_utc=now,
                rotated_at_utc=None,
                retired_at_utc=None,
            )
            for purpose in KeyPurpose
        }

    def health_check(self) -> bool:
        """Retorna True indicando que el backend en memoria esta listo."""
        return True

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
        """Crea un usuario validando unicidad de user_id, username y email."""
        norm_username = username.strip()
        norm_email = email.strip().lower()
        if len(norm_username) < 3:
            raise DomainConstraintError("USERNAME debe tener al menos 3 caracteres.", "username")
        with self._lock:
            if user_id in self._users:
                raise DuplicateResourceError("CHAT_USERS", "user_id")
            if norm_username.lower() in self._username_index:
                raise DuplicateResourceError("CHAT_USERS", "username")
            if norm_email in self._email_index:
                raise DuplicateResourceError("CHAT_USERS", "email")
            now = datetime.now(UTC)
            entity = UserEntity(
                user_id=user_id,
                username=norm_username,
                display_name=display_name.strip(),
                email=norm_email,
                bio=bio,
                is_active=True,
                privacy_searchable=privacy_searchable,
                privacy_show_status=privacy_show_status,
                created_at_utc=now,
                updated_at_utc=now,
            )
            self._users[user_id] = entity
            self._username_index[norm_username.lower()] = user_id
            self._email_index[norm_email] = user_id
            return entity

    def get_user(self, user_id: str) -> UserEntity:
        """Obtiene usuario por ID."""
        with self._lock:
            entity = self._users.get(user_id)
            if entity is None:
                raise ResourceNotFoundError("User", user_id)
            return entity

    def get_user_by_username(self, username: str) -> UserEntity:
        """Obtiene usuario por username."""
        with self._lock:
            user_id = self._username_index.get(username.strip().lower())
            if user_id is None:
                raise ResourceNotFoundError("User", username)
            return self._users[user_id]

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
        """Actualiza campos editables de usuario."""
        with self._lock:
            entity = self._users.get(user_id)
            if entity is None:
                raise ResourceNotFoundError("User", user_id)
            if display_name is not None:
                entity.display_name = display_name.strip()
            if bio is not None:
                entity.bio = bio
            if is_active is not None:
                entity.is_active = is_active
            if privacy_searchable is not None:
                entity.privacy_searchable = privacy_searchable
            if privacy_show_status is not None:
                entity.privacy_show_status = privacy_show_status
            entity.updated_at_utc = datetime.now(UTC)
            return entity

    def search_users(self, query: str, limit: int, offset: int) -> list[UserEntity]:
        """Busca usuarios activos y buscables."""
        needle = query.strip().lower()
        with self._lock:
            matches = [
                user
                for user in self._users.values()
                if user.is_active
                and user.privacy_searchable
                and (
                    not needle
                    or needle in user.username.lower()
                    or needle in user.display_name.lower()
                )
            ]
            matches.sort(key=lambda u: u.username.lower())
            return matches[offset : offset + limit]

    def add_contact(
        self, owner_user_id: str, contact_user_id: str, alias_name: str | None
    ) -> ContactEntity:
        """Agrega contacto verificando existencia de usuarios y no auto-contacto."""
        if owner_user_id == contact_user_id:
            raise DomainConstraintError("Un usuario no puede agregarse como propio contacto.")
        with self._lock:
            if owner_user_id not in self._users:
                raise ResourceNotFoundError("User", owner_user_id)
            if contact_user_id not in self._users:
                raise ResourceNotFoundError("User", contact_user_id)
            key = (owner_user_id, contact_user_id)
            if key in self._contacts:
                raise DuplicateResourceError("USER_CONTACTS", "owner_user_id,contact_user_id")
            entity = ContactEntity(
                owner_user_id=owner_user_id,
                contact_user_id=contact_user_id,
                alias_name=alias_name,
                created_at_utc=datetime.now(UTC),
            )
            self._contacts[key] = entity
            return entity

    def remove_contact(self, owner_user_id: str, contact_user_id: str) -> bool:
        """Elimina contacto existente."""
        with self._lock:
            key = (owner_user_id, contact_user_id)
            if key not in self._contacts:
                raise ResourceNotFoundError("Contact", f"{owner_user_id}:{contact_user_id}")
            del self._contacts[key]
            return True

    def list_contacts(self, owner_user_id: str) -> list[ContactEntity]:
        """Lista contactos de un usuario."""
        with self._lock:
            return [
                contact
                for (owner, _), contact in self._contacts.items()
                if owner == owner_user_id
            ]

    def add_block(
        self, blocker_user_id: str, blocked_user_id: str, reason: str | None
    ) -> BlockEntity:
        """Crea bloqueo entre usuarios."""
        if blocker_user_id == blocked_user_id:
            raise DomainConstraintError("Un usuario no puede bloquearse a si mismo.")
        with self._lock:
            if blocker_user_id not in self._users:
                raise ResourceNotFoundError("User", blocker_user_id)
            if blocked_user_id not in self._users:
                raise ResourceNotFoundError("User", blocked_user_id)
            key = (blocker_user_id, blocked_user_id)
            if key in self._blocks:
                raise DuplicateResourceError("USER_BLOCKS", "blocker_user_id,blocked_user_id")
            entity = BlockEntity(
                blocker_user_id=blocker_user_id,
                blocked_user_id=blocked_user_id,
                reason=reason,
                created_at_utc=datetime.now(UTC),
            )
            self._blocks[key] = entity
            return entity

    def remove_block(self, blocker_user_id: str, blocked_user_id: str) -> bool:
        """Elimina bloqueo entre usuarios."""
        with self._lock:
            key = (blocker_user_id, blocked_user_id)
            if key not in self._blocks:
                raise ResourceNotFoundError("Block", f"{blocker_user_id}:{blocked_user_id}")
            del self._blocks[key]
            return True

    def list_blocks(self, blocker_user_id: str) -> list[BlockEntity]:
        """Lista bloqueos del usuario."""
        with self._lock:
            return [
                block
                for (blocker, _), block in self._blocks.items()
                if blocker == blocker_user_id
            ]

    def check_block(self, user_a: str, user_b: str) -> dict[str, bool]:
        """Verifica bloqueo bidireccional entre dos usuarios."""
        with self._lock:
            a_blocked_b = (user_a, user_b) in self._blocks
            b_blocked_a = (user_b, user_a) in self._blocks
            return {
                "is_blocked": a_blocked_b or b_blocked_a,
                "a_blocked_b": a_blocked_b,
                "b_blocked_a": b_blocked_a,
            }

    def create_credentials(
        self,
        *,
        user_id: str,
        password_hash: str,
        role_name: str,
        is_enabled: bool,
    ) -> CredentialEntity:
        """Registra credenciales Argon2id para un usuario existente."""
        valid_roles = {item.value for item in RoleName}
        if role_name not in valid_roles:
            raise DomainConstraintError(f"Rol invalido: {role_name}", "role_name")
        with self._lock:
            user = self._users.get(user_id)
            if user is None:
                raise ResourceNotFoundError("User", user_id)
            if user_id in self._credentials:
                raise DuplicateResourceError("AUTH_CREDENTIALS", "user_id")
            now = datetime.now(UTC)
            entity = CredentialEntity(
                user_id=user_id,
                username=user.username,
                password_hash=password_hash,
                role_name=role_name,
                failed_attempts=0,
                locked_until_utc=None,
                password_changed_utc=now,
                is_enabled=is_enabled,
                created_at_utc=now,
                updated_at_utc=now,
            )
            self._credentials[user_id] = entity
            return entity

    def get_credentials_by_username(self, username: str) -> CredentialEntity:
        """Obtiene credenciales por username."""
        with self._lock:
            user_id = self._username_index.get(username.strip().lower())
            if user_id is None or user_id not in self._credentials:
                raise ResourceNotFoundError("Credential", username)
            return self._credentials[user_id]

    def get_credentials_by_user_id(self, user_id: str) -> CredentialEntity:
        """Obtiene credenciales por user_id."""
        with self._lock:
            entity = self._credentials.get(user_id)
            if entity is None:
                raise ResourceNotFoundError("Credential", user_id)
            return entity

    def update_login_state(
        self,
        user_id: str,
        *,
        failed_attempts: int,
        locked_until_utc: datetime | None,
        is_enabled: bool | None,
    ) -> CredentialEntity:
        """Actualiza estado de bloqueo e intentos fallidos."""
        if failed_attempts < 0:
            raise DomainConstraintError("failed_attempts debe ser >= 0.", "failed_attempts")
        with self._lock:
            entity = self._credentials.get(user_id)
            if entity is None:
                raise ResourceNotFoundError("Credential", user_id)
            entity.failed_attempts = failed_attempts
            entity.locked_until_utc = locked_until_utc
            if is_enabled is not None:
                entity.is_enabled = is_enabled
            entity.updated_at_utc = datetime.now(UTC)
            return entity

    def update_password_hash(self, user_id: str, password_hash: str) -> CredentialEntity:
        """Actualiza password_hash y resetea intentos fallidos."""
        with self._lock:
            entity = self._credentials.get(user_id)
            if entity is None:
                raise ResourceNotFoundError("Credential", user_id)
            now = datetime.now(UTC)
            entity.password_hash = password_hash
            entity.failed_attempts = 0
            entity.locked_until_utc = None
            entity.password_changed_utc = now
            entity.updated_at_utc = now
            return entity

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
        """Crea sesion de usuario."""
        with self._lock:
            if user_id not in self._users:
                raise ResourceNotFoundError("User", user_id)
            if session_id in self._sessions:
                raise DuplicateResourceError("AUTH_SESSIONS", "session_id")
            now = datetime.now(UTC)
            entity = SessionEntity(
                session_id=session_id,
                user_id=user_id,
                token_family_id=token_family_id,
                source_ip=source_ip,
                user_agent=user_agent,
                revoked=False,
                revoked_reason=None,
                created_at_utc=now,
                expires_at_utc=expires_at_utc,
                last_activity_utc=now,
            )
            self._sessions[session_id] = entity
            return entity

    def get_session(self, session_id: str) -> SessionEntity:
        """Obtiene sesion por ID."""
        with self._lock:
            entity = self._sessions.get(session_id)
            if entity is None:
                raise ResourceNotFoundError("Session", session_id)
            return entity

    def revoke_session(self, session_id: str, reason: str) -> SessionEntity:
        """Revoca sesion por ID."""
        with self._lock:
            entity = self._sessions.get(session_id)
            if entity is None:
                raise ResourceNotFoundError("Session", session_id)
            entity.revoked = True
            entity.revoked_reason = reason
            entity.last_activity_utc = datetime.now(UTC)
            return entity

    def revoke_all_sessions(self, user_id: str, reason: str) -> int:
        """Revoca todas las sesiones activas de un usuario."""
        with self._lock:
            count = 0
            now = datetime.now(UTC)
            for sess in self._sessions.values():
                if sess.user_id == user_id and not sess.revoked:
                    sess.revoked = True
                    sess.revoked_reason = reason
                    sess.last_activity_utc = now
                    count += 1
            return count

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
        """Crea refresh token rotativo."""
        with self._lock:
            if session_id not in self._sessions:
                raise ResourceNotFoundError("Session", session_id)
            if user_id not in self._users:
                raise ResourceNotFoundError("User", user_id)
            if token_id in self._refresh_tokens:
                raise DuplicateResourceError("AUTH_REFRESH_TOKENS", "token_id")
            if token_hash_sha256 in self._refresh_hash_index:
                raise DuplicateResourceError("AUTH_REFRESH_TOKENS", "token_hash_sha256")
            now = datetime.now(UTC)
            entity = RefreshTokenEntity(
                token_id=token_id,
                session_id=session_id,
                user_id=user_id,
                token_family_id=token_family_id,
                token_hash_sha256=token_hash_sha256,
                parent_token_id=parent_token_id,
                is_used=False,
                is_revoked=False,
                issued_at_utc=now,
                expires_at_utc=expires_at_utc,
                used_at_utc=None,
            )
            self._refresh_tokens[token_id] = entity
            self._refresh_hash_index[token_hash_sha256] = token_id
            return entity

    def get_refresh_token_by_hash(self, token_hash: str) -> RefreshTokenEntity:
        """Obtiene refresh token por hash."""
        with self._lock:
            token_id = self._refresh_hash_index.get(token_hash)
            if token_id is None:
                raise ResourceNotFoundError("RefreshToken", token_hash)
            return self._refresh_tokens[token_id]

    def mark_refresh_token_used(self, token_id: str) -> RefreshTokenEntity:
        """Marca refresh token como usado."""
        with self._lock:
            entity = self._refresh_tokens.get(token_id)
            if entity is None:
                raise ResourceNotFoundError("RefreshToken", token_id)
            entity.is_used = True
            entity.used_at_utc = datetime.now(UTC)
            return entity

    def revoke_refresh_token_family(self, token_family_id: str) -> int:
        """Revoca todos los tokens de una familia."""
        with self._lock:
            count = 0
            for token in self._refresh_tokens.values():
                if token.token_family_id == token_family_id and not token.is_revoked:
                    token.is_revoked = True
                    count += 1
            return count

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
        """Crea conversacion y sus participantes."""
        if conversation_type not in {item.value for item in ConversationType}:
            raise DomainConstraintError("CONVERSATION_TYPE invalido.", "conversation_type")
        if not (1 <= retention_days <= 3650):
            raise DomainConstraintError("RETENTION_DAYS debe estar entre 1 y 3650.", "retention_days")
        with self._lock:
            if conversation_id in self._conversations:
                raise DuplicateResourceError("CHAT_CONVERSATIONS", "conversation_id")
            if created_by not in self._users:
                raise ResourceNotFoundError("User", created_by)
            unique_members = list(dict.fromkeys([created_by, *participant_ids]))
            for uid in unique_members:
                if uid not in self._users:
                    raise ResourceNotFoundError("User", uid)
            now = datetime.now(UTC)
            participants: list[ParticipantEntity] = []
            for uid in unique_members:
                role = ParticipantRole.OWNER.value if uid == created_by else ParticipantRole.MEMBER.value
                participant = ParticipantEntity(
                    conversation_id=conversation_id,
                    user_id=uid,
                    participant_role=role,
                    joined_at_utc=now,
                    left_at_utc=None,
                    is_active=True,
                )
                self._participants[(conversation_id, uid)] = participant
                participants.append(participant)
            entity = ConversationEntity(
                conversation_id=conversation_id,
                conversation_type=conversation_type,
                title=title,
                created_by=created_by,
                retention_days=retention_days,
                created_at_utc=now,
                updated_at_utc=now,
                participants=participants,
            )
            self._conversations[conversation_id] = entity
            return entity

    def list_conversations_for_user(self, user_id: str) -> list[ConversationEntity]:
        """Lista conversaciones activas donde participa el usuario."""
        with self._lock:
            conv_ids = [
                conv_id
                for (conv_id, uid), participant in self._participants.items()
                if uid == user_id and participant.is_active
            ]
            result: list[ConversationEntity] = []
            for conv_id in conv_ids:
                conv = self._conversations[conv_id]
                members = [
                    p
                    for (cid, _), p in self._participants.items()
                    if cid == conv_id and p.is_active
                ]
                result.append(
                    ConversationEntity(
                        conversation_id=conv.conversation_id,
                        conversation_type=conv.conversation_type,
                        title=conv.title,
                        created_by=conv.created_by,
                        retention_days=conv.retention_days,
                        created_at_utc=conv.created_at_utc,
                        updated_at_utc=conv.updated_at_utc,
                        participants=members,
                    )
                )
            result.sort(key=lambda c: c.updated_at_utc, reverse=True)
            return result

    def get_conversation(self, conversation_id: str) -> ConversationEntity:
        """Obtiene conversacion y sus participantes."""
        with self._lock:
            conv = self._conversations.get(conversation_id)
            if conv is None:
                raise ResourceNotFoundError("Conversation", conversation_id)
            members = [
                p for (cid, _), p in self._participants.items() if cid == conversation_id
            ]
            return ConversationEntity(
                conversation_id=conv.conversation_id,
                conversation_type=conv.conversation_type,
                title=conv.title,
                created_by=conv.created_by,
                retention_days=conv.retention_days,
                created_at_utc=conv.created_at_utc,
                updated_at_utc=conv.updated_at_utc,
                participants=members,
            )

    def get_conversation_participant(
        self, conversation_id: str, user_id: str
    ) -> ParticipantEntity:
        """Obtiene participante especifico de conversacion."""
        with self._lock:
            participant = self._participants.get((conversation_id, user_id))
            if participant is None:
                raise ResourceNotFoundError("Participant", f"{conversation_id}:{user_id}")
            return participant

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
        """Persiste mensaje garantizando idempotencia por (conversation_id, sender_id, client_message_id)."""
        if not (1 <= payload_size_bytes <= 65536):
            raise DomainConstraintError(
                "PAYLOAD_SIZE_BYTES debe estar entre 1 y 65536.", "payload_size_bytes"
            )
        with self._lock:
            if conversation_id not in self._conversations:
                raise ResourceNotFoundError("Conversation", conversation_id)
            if sender_id not in self._users:
                raise ResourceNotFoundError("User", sender_id)
            idem_key = (conversation_id, sender_id, client_message_id)
            existing_id = self._message_idempotency.get(idem_key)
            if existing_id is not None:
                existing = self._messages[existing_id]
                return MessageEntity(
                    message_id=existing.message_id,
                    client_message_id=existing.client_message_id,
                    conversation_id=existing.conversation_id,
                    sender_id=existing.sender_id,
                    encrypted_payload=existing.encrypted_payload,
                    encryption_key_version=existing.encryption_key_version,
                    created_at_utc=existing.created_at_utc,
                    server_received_at_utc=existing.server_received_at_utc,
                    status=existing.status,
                    correlation_id=existing.correlation_id,
                    payload_size_bytes=existing.payload_size_bytes,
                    idempotent_replay=True,
                )
            if message_id in self._messages:
                raise DuplicateResourceError("CHAT_MESSAGES", "message_id")
            now = datetime.now(UTC)
            entity = MessageEntity(
                message_id=message_id,
                client_message_id=client_message_id,
                conversation_id=conversation_id,
                sender_id=sender_id,
                encrypted_payload=encrypted_payload,
                encryption_key_version=encryption_key_version,
                created_at_utc=created_at_utc,
                server_received_at_utc=now,
                status=MessageStatus.SENT.value,
                correlation_id=correlation_id,
                payload_size_bytes=payload_size_bytes,
                idempotent_replay=False,
            )
            self._messages[message_id] = entity
            self._message_idempotency[idem_key] = message_id
            self._conversations[conversation_id].updated_at_utc = now
            return entity

    def get_message(self, message_id: str) -> MessageEntity:
        """Obtiene mensaje por ID."""
        with self._lock:
            entity = self._messages.get(message_id)
            if entity is None:
                raise ResourceNotFoundError("Message", message_id)
            return entity

    def update_message_delivery_status(
        self,
        *,
        message_id: str,
        recipient_user_id: str,
        status: str,
    ) -> MessageDeliveryStatusEntity:
        """Actualiza estado de entrega/lectura de mensaje."""
        if status not in {
            MessageStatus.SENT.value,
            MessageStatus.DELIVERED.value,
            MessageStatus.READ.value,
        }:
            raise DomainConstraintError("Estado de entrega invalido.", "status")
        with self._lock:
            msg = self._messages.get(message_id)
            if msg is None:
                raise ResourceNotFoundError("Message", message_id)
            if recipient_user_id not in self._users:
                raise ResourceNotFoundError("User", recipient_user_id)
            now = datetime.now(UTC)
            key = (message_id, recipient_user_id)
            current = self._delivery_statuses.get(key)
            delivered_at = current.delivered_at_utc if current else None
            read_at = current.read_at_utc if current else None
            if status in (MessageStatus.DELIVERED.value, MessageStatus.READ.value) and delivered_at is None:
                delivered_at = now
            if status == MessageStatus.READ.value:
                read_at = now
            record = MessageDeliveryStatusEntity(
                message_id=message_id,
                recipient_user_id=recipient_user_id,
                status=status,
                delivered_at_utc=delivered_at,
                read_at_utc=read_at,
                updated_at_utc=now,
            )
            self._delivery_statuses[key] = record
            msg.status = status
            return record

    def list_conversation_history(
        self, conversation_id: str, limit: int, offset: int
    ) -> list[MessageEntity]:
        """Lista historial de mensajes ordenados cronologicamente."""
        with self._lock:
            if conversation_id not in self._conversations:
                raise ResourceNotFoundError("Conversation", conversation_id)
            msgs = [
                msg for msg in self._messages.values() if msg.conversation_id == conversation_id
            ]
            msgs.sort(key=lambda m: (m.server_received_at_utc, m.created_at_utc))
            return msgs[offset : offset + limit]

    def append_audit_event(self, event_data: dict[str, Any]) -> AuditEventEntity:
        """Inserta evento append-only en AUDIT_EVENTS."""
        result = str(event_data["result"])
        if result not in {item.value for item in AuditResult}:
            raise DomainConstraintError("Resultado de auditoria invalido.", "result")
        with self._lock:
            event_id = str(event_data["event_id"])
            event_hash = str(event_data["event_hash"])
            if any(ev.event_id == event_id for ev in self._audit_events):
                raise DuplicateResourceError("AUDIT_EVENTS", "event_id")
            if event_hash in self._audit_hashes:
                raise DuplicateResourceError("AUDIT_EVENTS", "event_hash")
            seq = len(self._audit_events) + 1
            raw_ts = event_data["timestamp_utc"]
            ts = (
                raw_ts
                if isinstance(raw_ts, datetime)
                else datetime.fromisoformat(str(raw_ts).replace("Z", "+00:00"))
            )
            metadata = event_data.get("metadata_json")
            if metadata is None:
                metadata = json.dumps(
                    event_data.get("metadata", {}),
                    sort_keys=True,
                    separators=(",", ":"),
                    ensure_ascii=False,
                )
            entity = AuditEventEntity(
                sequence_no=seq,
                event_id=event_id,
                timestamp_utc=ts,
                service_name=str(event_data["service_name"]),
                service_instance_id=str(event_data["service_instance_id"]),
                actor_id=str(event_data["actor_id"]),
                actor_type=str(event_data["actor_type"]),
                action=str(event_data["action"]),
                resource_type=str(event_data["resource_type"]),
                resource_id=str(event_data["resource_id"]),
                source_ip=str(event_data["source_ip"]),
                result=result,
                correlation_id=str(event_data["correlation_id"]),
                previous_hash=str(event_data["previous_hash"]),
                event_hash=event_hash,
                metadata_json=str(metadata),
            )
            self._audit_events.append(entity)
            self._audit_hashes.add(event_hash)
            return entity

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
        """Consulta eventos de auditoria con filtros opcionales."""
        with self._lock:
            filtered = [
                ev
                for ev in self._audit_events
                if (not service_name or ev.service_name == service_name)
                and (not actor_id or ev.actor_id == actor_id)
                and (not action or ev.action == action)
                and (not resource_type or ev.resource_type == resource_type)
                and (not result or ev.result == result)
                and (not correlation_id or ev.correlation_id == correlation_id)
            ]
            return filtered[offset : offset + limit]

    def get_latest_audit_hash(self) -> str:
        """Retorna el ultimo hash de la cadena o 64 ceros si esta vacia."""
        with self._lock:
            if not self._audit_events:
                return "0" * 64
            return self._audit_events[-1].event_hash

    def list_encryption_keys(self) -> list[EncryptionKeyMetadataEntity]:
        """Lista metadatos de versiones de claves."""
        with self._lock:
            items = list(self._encryption_keys.values())
            items.sort(key=lambda item: (item.created_at_utc, item.key_version, item.key_purpose))
            return items

    def rotate_encryption_keys(
        self, new_key_version: str, purposes: list[str]
    ) -> list[EncryptionKeyMetadataEntity]:
        """Rota claves activas anteriores a DECRYPT_ONLY y crea nueva version ACTIVE."""
        valid_purposes = {item.value for item in KeyPurpose}
        for purpose in purposes:
            if purpose not in valid_purposes:
                raise DomainConstraintError(f"Proposito de clave invalido: {purpose}", "purposes")
        with self._lock:
            now = datetime.now(UTC)
            for key_meta in self._encryption_keys.values():
                if key_meta.key_purpose in purposes and key_meta.status == KeyStatus.ACTIVE.value:
                    if key_meta.key_version == new_key_version:
                        raise DuplicateResourceError("ENCRYPTION_KEY_METADATA", "key_version")
                    key_meta.status = KeyStatus.DECRYPT_ONLY.value
                    key_meta.rotated_at_utc = now
            created: list[EncryptionKeyMetadataEntity] = []
            for purpose in purposes:
                if (new_key_version, purpose) in self._encryption_keys:
                    raise DuplicateResourceError("ENCRYPTION_KEY_METADATA", "key_version")
                meta = EncryptionKeyMetadataEntity(
                    key_version=new_key_version,
                    key_purpose=purpose,
                    algorithm="AES-256-GCM",
                    kdf_algorithm="HKDF-SHA-256",
                    status=KeyStatus.ACTIVE.value,
                    created_at_utc=now,
                    rotated_at_utc=None,
                    retired_at_utc=None,
                )
                self._encryption_keys[(new_key_version, purpose)] = meta
                created.append(meta)
            return created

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
        """Persiste metadatos de archivo en memoria garantizando idempotencia."""
        if not (1 <= size_bytes <= 26_214_400):
            raise DomainConstraintError(
                "SIZE_BYTES debe estar entre 1 y 26214400.", "size_bytes"
            )
        if encrypted_size_bytes <= 0:
            raise DomainConstraintError(
                "ENCRYPTED_SIZE_BYTES debe ser positivo.", "encrypted_size_bytes"
            )
        with self._lock:
            if conversation_id not in self._conversations:
                raise ResourceNotFoundError("Conversation", conversation_id)
            if sender_id not in self._users:
                raise ResourceNotFoundError("User", sender_id)
            if message_id is not None and message_id not in self._messages:
                raise ResourceNotFoundError("Message", message_id)
            idem_key = (conversation_id, sender_id, client_file_id)
            existing_id = self._file_idempotency.get(idem_key)
            if existing_id is not None:
                existing = self._files[existing_id]
                return ChatFileEntity(
                    file_id=existing.file_id,
                    client_file_id=existing.client_file_id,
                    conversation_id=existing.conversation_id,
                    sender_id=existing.sender_id,
                    message_id=existing.message_id,
                    original_filename=existing.original_filename,
                    content_type=existing.content_type,
                    size_bytes=existing.size_bytes,
                    encrypted_size_bytes=existing.encrypted_size_bytes,
                    sha256_plaintext=existing.sha256_plaintext,
                    storage_key=existing.storage_key,
                    wrapped_dek_ciphertext=existing.wrapped_dek_ciphertext,
                    wrapped_dek_nonce=existing.wrapped_dek_nonce,
                    file_nonce=existing.file_nonce,
                    encryption_key_version=existing.encryption_key_version,
                    status=existing.status,
                    is_deleted=existing.is_deleted,
                    correlation_id=existing.correlation_id,
                    created_at_utc=existing.created_at_utc,
                    deleted_at_utc=existing.deleted_at_utc,
                    idempotent_replay=True,
                )
            if file_id in self._files:
                raise DuplicateResourceError("CHAT_FILES", "file_id")
            if any(item.storage_key == storage_key for item in self._files.values()):
                raise DuplicateResourceError("CHAT_FILES", "storage_key")
            now = datetime.now(UTC)
            entity = ChatFileEntity(
                file_id=file_id,
                client_file_id=client_file_id,
                conversation_id=conversation_id,
                sender_id=sender_id,
                message_id=message_id,
                original_filename=original_filename,
                content_type=content_type,
                size_bytes=size_bytes,
                encrypted_size_bytes=encrypted_size_bytes,
                sha256_plaintext=sha256_plaintext,
                storage_key=storage_key,
                wrapped_dek_ciphertext=wrapped_dek_ciphertext,
                wrapped_dek_nonce=wrapped_dek_nonce,
                file_nonce=file_nonce,
                encryption_key_version=encryption_key_version,
                status=FileStatus.AVAILABLE.value,
                is_deleted=False,
                correlation_id=correlation_id,
                created_at_utc=now,
                deleted_at_utc=None,
                idempotent_replay=False,
            )
            self._files[file_id] = entity
            self._file_idempotency[idem_key] = file_id
            self._conversations[conversation_id].updated_at_utc = now
            return entity

    def get_file(self, file_id: str) -> ChatFileEntity:
        """Obtiene metadatos de archivo por FILE_ID."""
        with self._lock:
            entity = self._files.get(file_id)
            if entity is None or entity.is_deleted:
                raise ResourceNotFoundError("File", file_id)
            return entity

    def get_file_by_idempotency(
        self,
        *,
        conversation_id: str,
        sender_id: str,
        client_file_id: str,
    ) -> ChatFileEntity | None:
        """Busca un archivo por su clave logica de idempotencia."""
        with self._lock:
            file_id = self._file_idempotency.get((conversation_id, sender_id, client_file_id))
            if file_id is None:
                return None
            return self._files.get(file_id)

    def list_conversation_files(
        self, conversation_id: str, limit: int, offset: int
    ) -> list[ChatFileEntity]:
        """Lista archivos activos de una conversacion ordenados descendentemente."""
        with self._lock:
            if conversation_id not in self._conversations:
                raise ResourceNotFoundError("Conversation", conversation_id)
            items = [
                f
                for f in self._files.values()
                if f.conversation_id == conversation_id and not f.is_deleted
            ]
            items.sort(key=lambda f: f.created_at_utc, reverse=True)
            return items[offset : offset + limit]

    def soft_delete_file(self, file_id: str) -> ChatFileEntity:
        """Marca un archivo como eliminado logicamente en memoria."""
        with self._lock:
            entity = self._files.get(file_id)
            if entity is None or entity.is_deleted:
                raise ResourceNotFoundError("File", file_id)
            entity.is_deleted = True
            entity.status = FileStatus.DELETED.value
            entity.deleted_at_utc = datetime.now(UTC)
            return entity
