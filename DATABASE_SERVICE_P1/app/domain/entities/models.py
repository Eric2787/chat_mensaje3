"""Modelos de entidades de dominio alineados con Oracle Database 19c."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class UserEntity:
    """Entidad de perfil de usuario (CHAT_USERS)."""

    user_id: str
    username: str
    display_name: str
    email: str
    bio: str | None
    is_active: bool
    privacy_searchable: bool
    privacy_show_status: bool
    created_at_utc: datetime
    updated_at_utc: datetime


@dataclass
class ContactEntity:
    """Relacion de contacto entre usuarios (USER_CONTACTS)."""

    owner_user_id: str
    contact_user_id: str
    alias_name: str | None
    created_at_utc: datetime


@dataclass
class BlockEntity:
    """Relacion de bloqueo entre usuarios (USER_BLOCKS)."""

    blocker_user_id: str
    blocked_user_id: str
    reason: str | None
    created_at_utc: datetime


@dataclass
class CredentialEntity:
    """Credenciales de autenticacion (AUTH_CREDENTIALS)."""

    user_id: str
    username: str
    password_hash: str
    role_name: str
    failed_attempts: int
    locked_until_utc: datetime | None
    password_changed_utc: datetime
    is_enabled: bool
    created_at_utc: datetime
    updated_at_utc: datetime


@dataclass
class SessionEntity:
    """Sesion de usuario (AUTH_SESSIONS)."""

    session_id: str
    user_id: str
    token_family_id: str
    source_ip: str
    user_agent: str | None
    revoked: bool
    revoked_reason: str | None
    created_at_utc: datetime
    expires_at_utc: datetime
    last_activity_utc: datetime


@dataclass
class RefreshTokenEntity:
    """Token de refresco rotativo (AUTH_REFRESH_TOKENS)."""

    token_id: str
    session_id: str
    user_id: str
    token_family_id: str
    token_hash_sha256: str
    parent_token_id: str | None
    is_used: bool
    is_revoked: bool
    issued_at_utc: datetime
    expires_at_utc: datetime
    used_at_utc: datetime | None


@dataclass
class ParticipantEntity:
    """Participante de conversacion (CONVERSATION_PARTICIPANTS)."""

    conversation_id: str
    user_id: str
    participant_role: str
    joined_at_utc: datetime
    left_at_utc: datetime | None
    is_active: bool


@dataclass
class ConversationEntity:
    """Conversacion de chat (CHAT_CONVERSATIONS)."""

    conversation_id: str
    conversation_type: str
    title: str | None
    created_by: str
    retention_days: int
    created_at_utc: datetime
    updated_at_utc: datetime
    participants: list[ParticipantEntity] = field(default_factory=list)


@dataclass
class MessageEntity:
    """Mensaje cifrado persistido (CHAT_MESSAGES)."""

    message_id: str
    client_message_id: str
    conversation_id: str
    sender_id: str
    encrypted_payload: str
    encryption_key_version: str
    created_at_utc: datetime
    server_received_at_utc: datetime
    status: str
    correlation_id: str
    payload_size_bytes: int
    idempotent_replay: bool = False


@dataclass
class MessageDeliveryStatusEntity:
    """Estado de entrega/lectura por destinatario (MESSAGE_DELIVERY_STATUS)."""

    message_id: str
    recipient_user_id: str
    status: str
    delivered_at_utc: datetime | None
    read_at_utc: datetime | None
    updated_at_utc: datetime


@dataclass
class AuditEventEntity:
    """Evento de auditoria encadenado (AUDIT_EVENTS)."""

    sequence_no: int
    event_id: str
    timestamp_utc: datetime
    service_name: str
    service_instance_id: str
    actor_id: str
    actor_type: str
    action: str
    resource_type: str
    resource_id: str
    source_ip: str
    result: str
    correlation_id: str
    previous_hash: str
    event_hash: str
    metadata_json: str


@dataclass
class EncryptionKeyMetadataEntity:
    """Metadatos de version de clave de cifrado (ENCRYPTION_KEY_METADATA)."""

    key_version: str
    key_purpose: str
    algorithm: str
    kdf_algorithm: str
    status: str
    created_at_utc: datetime
    rotated_at_utc: datetime | None
    retired_at_utc: datetime | None


@dataclass
class ChatFileEntity:
    """Archivo cifrado por sobre persistido (CHAT_FILES)."""

    file_id: str
    client_file_id: str
    conversation_id: str
    sender_id: str
    message_id: str | None
    original_filename: str
    content_type: str
    size_bytes: int
    encrypted_size_bytes: int
    sha256_plaintext: str
    storage_key: str
    wrapped_dek_ciphertext: str
    wrapped_dek_nonce: str
    file_nonce: str
    encryption_key_version: str
    status: str
    is_deleted: bool
    correlation_id: str
    created_at_utc: datetime
    deleted_at_utc: datetime | None = None
    idempotent_replay: bool = False
