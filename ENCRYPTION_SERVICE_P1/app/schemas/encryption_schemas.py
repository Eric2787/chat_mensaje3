"""Contratos Pydantic para cifrado, descifrado, rotacion y metadatos."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.domain.value_objects.crypto_types import KeyPurpose


class EncryptRequest(BaseModel):
    """Peticion de cifrado AES-256-GCM."""

    plaintext: str = Field(min_length=1, max_length=65536)
    purpose: KeyPurpose = KeyPurpose.MESSAGE_PAYLOAD
    conversation_id: str | None = Field(default=None, max_length=64)
    sender_id: str | None = Field(default=None, max_length=64)
    aad_context: dict[str, str] = Field(default_factory=dict)
    key_version: str | None = Field(default=None, max_length=32)


class EncryptResponse(BaseModel):
    """Respuesta con sobre cifrado autenticado (sin plaintext)."""

    model_config = ConfigDict(from_attributes=True)

    ciphertext_b64: str
    nonce_b64: str
    key_version: str
    purpose: str
    algorithm: str
    kdf_algorithm: str
    aad_sha256: str


class DecryptRequest(BaseModel):
    """Peticion de descifrado autenticado AES-256-GCM."""

    ciphertext_b64: str = Field(min_length=1)
    nonce_b64: str = Field(min_length=1)
    key_version: str = Field(min_length=2, max_length=32)
    purpose: KeyPurpose = KeyPurpose.MESSAGE_PAYLOAD
    conversation_id: str | None = Field(default=None, max_length=64)
    sender_id: str | None = Field(default=None, max_length=64)
    aad_context: dict[str, str] = Field(default_factory=dict)


class DecryptResponse(BaseModel):
    """Respuesta con texto plano descifrado tras verificacion de tag GCM."""

    plaintext: str
    key_version: str
    purpose: str


class RotateKeyRequest(BaseModel):
    """Peticion de rotacion de version de clave."""

    new_key_version: str = Field(min_length=2, max_length=32)
    purposes: list[KeyPurpose] = Field(
        default_factory=lambda: [
            KeyPurpose.MESSAGE_PAYLOAD,
            KeyPurpose.AUDIT_METADATA,
            KeyPurpose.TOKEN_BINDING,
            KeyPurpose.FILE_KEY,
        ]
    )


class KeyMetadataResponse(BaseModel):
    """Metadatos publicos no secretos de una version de clave."""

    model_config = ConfigDict(from_attributes=True)

    key_version: str
    key_purpose: str
    algorithm: str
    kdf_algorithm: str
    status: str
    created_at_utc: datetime
    rotated_at_utc: datetime | None
    retired_at_utc: datetime | None


class RotateKeyResponse(BaseModel):
    """Respuesta de rotacion de clave."""

    active_key_version: str
    rotated_keys: list[KeyMetadataResponse]
    database_synced: bool
