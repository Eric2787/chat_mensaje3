"""Entidades de metadatos y sobres cifrados (sin material secreto)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass
class KeyMetadataEntity:
    """Metadatos no secretos de una version de clave."""

    key_version: str
    key_purpose: str
    algorithm: str
    kdf_algorithm: str
    status: str
    created_at_utc: datetime
    rotated_at_utc: datetime | None
    retired_at_utc: datetime | None


@dataclass(frozen=True)
class EncryptedEnvelopeEntity:
    """Resultado de cifrado autenticado AES-256-GCM."""

    ciphertext_b64: str
    nonce_b64: str
    key_version: str
    purpose: str
    algorithm: str
    kdf_algorithm: str
    aad_sha256: str
