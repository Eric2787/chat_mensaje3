"""Objetos comando para cifrado, descifrado y rotacion."""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.value_objects.crypto_types import KeyPurpose


@dataclass(frozen=True)
class EncryptCommand:
    """Comando de cifrado autenticado."""

    plaintext: str
    purpose: KeyPurpose
    conversation_id: str | None
    sender_id: str | None
    aad_context: dict[str, str]
    key_version: str | None


@dataclass(frozen=True)
class DecryptCommand:
    """Comando de descifrado autenticado."""

    ciphertext_b64: str
    nonce_b64: str
    key_version: str
    purpose: KeyPurpose
    conversation_id: str | None
    sender_id: str | None
    aad_context: dict[str, str]


@dataclass(frozen=True)
class RotateKeyCommand:
    """Comando de rotacion de clave."""

    new_key_version: str
    purposes: list[KeyPurpose]
