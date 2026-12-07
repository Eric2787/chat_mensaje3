"""Contratos Pydantic de entrada y salida para endpoints de dominio de DATABASE_SERVICE_P1."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class UserCreateRequest(BaseModel):
    """Peticion de creacion de usuario."""

    user_id: str | None = Field(default=None, min_length=3, max_length=36)
    username: str = Field(min_length=3, max_length=32)
    display_name: str = Field(min_length=1, max_length=80)
    email: str = Field(min_length=3, max_length=254)
    bio: str | None = Field(default=None, max_length=256)
    privacy_searchable: bool = True
    privacy_show_status: bool = True


class UserUpdateRequest(BaseModel):
    """Peticion de actualizacion parcial de perfil de usuario."""

    display_name: str | None = Field(default=None, min_length=1, max_length=80)
    bio: str | None = Field(default=None, max_length=256)
    is_active: bool | None = None
    privacy_searchable: bool | None = None
    privacy_show_status: bool | None = None


class UserResponse(BaseModel):
    """Respuesta de perfil de usuario."""

    model_config = ConfigDict(from_attributes=True)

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


class ContactCreateRequest(BaseModel):
    """Peticion para agregar un contacto."""

    owner_user_id: str = Field(min_length=1, max_length=36)
    contact_user_id: str = Field(min_length=1, max_length=36)
    alias_name: str | None = Field(default=None, max_length=80)


class ContactResponse(BaseModel):
    """Respuesta de contacto."""

    model_config = ConfigDict(from_attributes=True)

    owner_user_id: str
    contact_user_id: str
    alias_name: str | None
    created_at_utc: datetime


class BlockCreateRequest(BaseModel):
    """Peticion para bloquear un usuario."""

    blocker_user_id: str = Field(min_length=1, max_length=36)
    blocked_user_id: str = Field(min_length=1, max_length=36)
    reason: str | None = Field(default=None, max_length=200)


class BlockResponse(BaseModel):
    """Respuesta de bloqueo."""

    model_config = ConfigDict(from_attributes=True)

    blocker_user_id: str
    blocked_user_id: str
    reason: str | None
    created_at_utc: datetime


class BlockCheckResponse(BaseModel):
    """Respuesta de verificacion bidireccional de bloqueo."""

    is_blocked: bool
    a_blocked_b: bool
    b_blocked_a: bool


class CredentialCreateRequest(BaseModel):
    """Peticion para crear credenciales Argon2id."""

    user_id: str = Field(min_length=1, max_length=36)
    password_hash: str = Field(min_length=10, max_length=512)
    role_name: str = Field(default="USER", max_length=32)
    is_enabled: bool = True


class CredentialLoginStateRequest(BaseModel):
    """Peticion para actualizar intentos fallidos y bloqueo temporal."""

    failed_attempts: int = Field(ge=0, le=99999)
    locked_until_utc: datetime | None = None
    is_enabled: bool | None = None


class CredentialPasswordUpdateRequest(BaseModel):
    """Peticion para rotar password_hash."""

    password_hash: str = Field(min_length=10, max_length=512)


class CredentialResponse(BaseModel):
    """Respuesta de credenciales (uso interno de AUTH_SERVICE_P1)."""

    model_config = ConfigDict(from_attributes=True)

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


class SessionCreateRequest(BaseModel):
    """Peticion para crear sesion."""

    session_id: str | None = Field(default=None, max_length=36)
    user_id: str = Field(min_length=1, max_length=36)
    token_family_id: str = Field(min_length=1, max_length=36)
    source_ip: str = Field(min_length=1, max_length=64)
    user_agent: str | None = Field(default=None, max_length=256)
    expires_at_utc: datetime


class SessionRevokeRequest(BaseModel):
    """Peticion para revocar sesion."""

    reason: str = Field(default="USER_LOGOUT", min_length=1, max_length=64)


class SessionResponse(BaseModel):
    """Respuesta de sesion."""

    model_config = ConfigDict(from_attributes=True)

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


class RefreshTokenCreateRequest(BaseModel):
    """Peticion para registrar refresh token."""

    token_id: str | None = Field(default=None, max_length=36)
    session_id: str = Field(min_length=1, max_length=36)
    user_id: str = Field(min_length=1, max_length=36)
    token_family_id: str = Field(min_length=1, max_length=36)
    token_hash_sha256: str = Field(min_length=64, max_length=64)
    parent_token_id: str | None = Field(default=None, max_length=36)
    expires_at_utc: datetime


class RefreshTokenResponse(BaseModel):
    """Respuesta de refresh token."""

    model_config = ConfigDict(from_attributes=True)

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


class ConversationCreateRequest(BaseModel):
    """Peticion para crear conversacion y sus participantes."""

    conversation_id: str | None = Field(default=None, max_length=36)
    conversation_type: str = Field(default="DIRECT", max_length=16)
    title: str | None = Field(default=None, max_length=120)
    created_by: str = Field(min_length=1, max_length=36)
    retention_days: int = Field(default=365, ge=1, le=3650)
    participant_ids: list[str] = Field(min_length=1, max_length=100)


class ParticipantResponse(BaseModel):
    """Respuesta de participante de conversacion."""

    model_config = ConfigDict(from_attributes=True)

    conversation_id: str
    user_id: str
    participant_role: str
    joined_at_utc: datetime
    left_at_utc: datetime | None
    is_active: bool


class ConversationResponse(BaseModel):
    """Respuesta de conversacion."""

    model_config = ConfigDict(from_attributes=True)

    conversation_id: str
    conversation_type: str
    title: str | None
    created_by: str
    retention_days: int
    created_at_utc: datetime
    updated_at_utc: datetime
    participants: list[ParticipantResponse] = Field(default_factory=list)


class MessageCreateRequest(BaseModel):
    """Peticion de persistencia idempotente de mensaje cifrado."""

    message_id: str | None = Field(default=None, max_length=36)
    client_message_id: str = Field(min_length=1, max_length=64)
    conversation_id: str = Field(min_length=1, max_length=36)
    sender_id: str = Field(min_length=1, max_length=36)
    encrypted_payload: str = Field(min_length=1)
    encryption_key_version: str = Field(min_length=1, max_length=32)
    created_at_utc: datetime
    correlation_id: str = Field(min_length=1, max_length=64)
    payload_size_bytes: int = Field(gt=0, le=65536)


class MessageStatusUpdateRequest(BaseModel):
    """Peticion de actualizacion de estado de entrega/lectura."""

    recipient_user_id: str = Field(min_length=1, max_length=36)
    status: str = Field(min_length=1, max_length=16)


class MessageResponse(BaseModel):
    """Respuesta de mensaje persistido."""

    model_config = ConfigDict(from_attributes=True)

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


class MessageDeliveryStatusResponse(BaseModel):
    """Respuesta de estado de entrega por destinatario."""

    model_config = ConfigDict(from_attributes=True)

    message_id: str
    recipient_user_id: str
    status: str
    delivered_at_utc: datetime | None
    read_at_utc: datetime | None
    updated_at_utc: datetime


class AuditEventCreateRequest(BaseModel):
    """Peticion para registrar un evento de auditoria append-only."""

    event_id: str = Field(min_length=1, max_length=36)
    timestamp_utc: datetime
    service_name: str = Field(min_length=1, max_length=64)
    service_instance_id: str = Field(min_length=1, max_length=64)
    actor_id: str = Field(min_length=1, max_length=64)
    actor_type: str = Field(min_length=1, max_length=32)
    action: str = Field(min_length=1, max_length=64)
    resource_type: str = Field(min_length=1, max_length=64)
    resource_id: str = Field(min_length=1, max_length=64)
    source_ip: str = Field(min_length=1, max_length=64)
    result: str = Field(min_length=1, max_length=32)
    correlation_id: str = Field(min_length=1, max_length=64)
    previous_hash: str = Field(min_length=64, max_length=64)
    event_hash: str = Field(min_length=64, max_length=64)
    metadata: dict[str, Any] = Field(default_factory=dict)


class AuditEventResponse(BaseModel):
    """Respuesta de evento de auditoria."""

    model_config = ConfigDict(from_attributes=True)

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


class LatestAuditHashResponse(BaseModel):
    """Ultimo hash de la cadena de auditoria."""

    latest_hash: str


class EncryptionKeyRotateRequest(BaseModel):
    """Peticion para registrar rotacion de metadata de claves."""

    new_key_version: str = Field(min_length=2, max_length=32)
    purposes: list[str] = Field(
        default_factory=lambda: ["message_payload", "audit_metadata", "token_binding"]
    )


class EncryptionKeyMetadataResponse(BaseModel):
    """Respuesta de metadatos de clave (sin material secreto)."""

    model_config = ConfigDict(from_attributes=True)

    key_version: str
    key_purpose: str
    algorithm: str
    kdf_algorithm: str
    status: str
    created_at_utc: datetime
    rotated_at_utc: datetime | None
    retired_at_utc: datetime | None


class OperationCountResponse(BaseModel):
    """Respuesta para operaciones de revocacion o eliminacion."""

    affected_count: int
    status: str = "OK"


class FileCreateRequest(BaseModel):
    """Peticion interna para persistir metadatos de archivo cifrado en CHAT_FILES."""

    file_id: str | None = Field(default=None, min_length=3, max_length=36)
    client_file_id: str = Field(min_length=1, max_length=64)
    conversation_id: str = Field(min_length=1, max_length=36)
    sender_id: str = Field(min_length=1, max_length=36)
    message_id: str | None = Field(default=None, min_length=1, max_length=36)
    original_filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=3, max_length=128)
    size_bytes: int = Field(gt=0, le=26_214_400)
    encrypted_size_bytes: int = Field(gt=0)
    sha256_plaintext: str = Field(min_length=64, max_length=64)
    storage_key: str = Field(min_length=1, max_length=255)
    wrapped_dek_ciphertext: str = Field(min_length=1)
    wrapped_dek_nonce: str = Field(min_length=1, max_length=64)
    file_nonce: str = Field(min_length=1, max_length=64)
    encryption_key_version: str = Field(min_length=2, max_length=32)
    correlation_id: str = Field(min_length=1, max_length=64)


class FileResponse(BaseModel):
    """Respuesta de metadatos de archivo persistido en CHAT_FILES."""

    model_config = ConfigDict(from_attributes=True)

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


class FileDeleteResponse(BaseModel):
    """Respuesta de borrado logico de archivo."""

    file_id: str
    status: str
    deleted_at_utc: datetime | None = None
