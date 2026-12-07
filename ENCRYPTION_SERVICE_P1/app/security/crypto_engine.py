"""Motor criptografico AES-256-GCM con derivacion HKDF-SHA-256 separada por proposito."""

from __future__ import annotations

import base64
import binascii
import hashlib
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.domain.entities.key_metadata import EncryptedEnvelopeEntity
from app.domain.exceptions.crypto_exceptions import (
    CryptoTamperError,
    KeyRetiredError,
)
from app.domain.repositories.key_repository import KeyMetadataRepository
from app.domain.value_objects.crypto_types import KeyPurpose, KeyStatus
from app.utils.metrics import metrics_registry


class CryptoEngine:
    """Ejecuta cifrado/descifrado autenticado con subclaves HKDF y nonces de 12 bytes."""

    NONCE_BYTES = 12
    DERIVED_KEY_BYTES = 32

    def __init__(
        self,
        *,
        master_key: str,
        salt_prefix: str,
        key_repository: KeyMetadataRepository,
        previous_keys: dict[str, str] | None = None,
    ) -> None:
        """Inicializa el motor criptografico con material maestro en memoria."""
        self._master_key_bytes = master_key.encode("utf-8")
        self._salt_prefix = salt_prefix
        self._repo = key_repository
        self._previous_keys = {
            version: secret.encode("utf-8") for version, secret in (previous_keys or {}).items()
        }

    def derive_key(self, key_version: str, purpose: KeyPurpose) -> bytes:
        """Deriva una clave AES-256 separada por proposito y version usando HKDF-SHA-256."""
        ikm = self._previous_keys.get(key_version, self._master_key_bytes)
        salt = hashlib.sha256(f"{self._salt_prefix}:{key_version}".encode("utf-8")).digest()
        info = f"chat_distribuido_p1|purpose={purpose.value}|version={key_version}".encode("utf-8")
        hkdf = HKDF(
            algorithm=hashes.SHA256(),
            length=self.DERIVED_KEY_BYTES,
            salt=salt,
            info=info,
        )
        return hkdf.derive(ikm)

    @staticmethod
    def build_aad(
        *,
        key_version: str,
        purpose: KeyPurpose,
        conversation_id: str | None = None,
        sender_id: str | None = None,
        aad_context: dict[str, str] | None = None,
    ) -> bytes:
        """Construye AAD canonica vinculando contexto, version y proposito."""
        parts: list[str] = []
        if conversation_id:
            parts.append(f"conversation_id={conversation_id}")
        if sender_id:
            parts.append(f"sender_id={sender_id}")
        if aad_context:
            for k in sorted(aad_context.keys()):
                if k not in ("conversation_id", "sender_id"):
                    parts.append(f"{k}={aad_context[k]}")
        parts.append(f"key_version={key_version}")
        parts.append(f"purpose={purpose.value}")
        return "|".join(parts).encode("utf-8")

    def encrypt(
        self,
        *,
        plaintext: str,
        purpose: KeyPurpose,
        conversation_id: str | None = None,
        sender_id: str | None = None,
        aad_context: dict[str, str] | None = None,
        key_version: str | None = None,
    ) -> EncryptedEnvelopeEntity:
        """Cifra texto plano UTF-8 usando AES-256-GCM y nonce aleatorio de 12 bytes."""
        active_version = key_version or self._repo.get_active_version()
        meta = self._repo.get_key_status(active_version, purpose.value)
        if meta.status != KeyStatus.ACTIVE.value:
            metrics_registry.inc(
                "encryption_failures_total",
                {"operation": "encrypt", "reason": "key_not_active"},
            )
            raise KeyRetiredError(active_version, meta.status)

        derived_key = self.derive_key(active_version, purpose)
        nonce = os.urandom(self.NONCE_BYTES)
        aad_bytes = self.build_aad(
            key_version=active_version,
            purpose=purpose,
            conversation_id=conversation_id,
            sender_id=sender_id,
            aad_context=aad_context,
        )
        ciphertext = AESGCM(derived_key).encrypt(nonce, plaintext.encode("utf-8"), aad_bytes)
        metrics_registry.inc(
            "encryption_operations_total",
            {"operation": "encrypt", "purpose": purpose.value, "status": "success"},
        )
        return EncryptedEnvelopeEntity(
            ciphertext_b64=base64.b64encode(ciphertext).decode("ascii"),
            nonce_b64=base64.b64encode(nonce).decode("ascii"),
            key_version=active_version,
            purpose=purpose.value,
            algorithm="AES-256-GCM",
            kdf_algorithm="HKDF-SHA-256",
            aad_sha256=hashlib.sha256(aad_bytes).hexdigest(),
        )

    def decrypt(
        self,
        *,
        ciphertext_b64: str,
        nonce_b64: str,
        key_version: str,
        purpose: KeyPurpose,
        conversation_id: str | None = None,
        sender_id: str | None = None,
        aad_context: dict[str, str] | None = None,
    ) -> str:
        """Descifra y autentica AES-256-GCM detectando cualquier manipulacion de ciphertext o AAD."""
        meta = self._repo.get_key_status(key_version, purpose.value)
        if meta.status == KeyStatus.RETIRED.value:
            metrics_registry.inc(
                "encryption_failures_total",
                {"operation": "decrypt", "reason": "key_retired"},
            )
            raise KeyRetiredError(key_version, meta.status)

        try:
            nonce = base64.b64decode(nonce_b64, validate=True)
            ciphertext = base64.b64decode(ciphertext_b64, validate=True)
        except (binascii.Error, ValueError) as exc:
            metrics_registry.inc(
                "encryption_failures_total",
                {"operation": "decrypt", "reason": "malformed_base64"},
            )
            raise CryptoTamperError("Codificacion Base64 invalida en ciphertext o nonce.") from exc

        if len(nonce) != self.NONCE_BYTES:
            metrics_registry.inc(
                "encryption_failures_total",
                {"operation": "decrypt", "reason": "invalid_nonce_length"},
            )
            raise CryptoTamperError("Longitud de nonce GCM invalida (se requieren 12 bytes).")

        derived_key = self.derive_key(key_version, purpose)
        aad_bytes = self.build_aad(
            key_version=key_version,
            purpose=purpose,
            conversation_id=conversation_id,
            sender_id=sender_id,
            aad_context=aad_context,
        )
        try:
            plaintext_bytes = AESGCM(derived_key).decrypt(nonce, ciphertext, aad_bytes)
        except InvalidTag as exc:
            metrics_registry.inc(
                "encryption_failures_total",
                {"operation": "decrypt", "reason": "invalid_tag"},
            )
            raise CryptoTamperError() from exc

        metrics_registry.inc(
            "encryption_operations_total",
            {"operation": "decrypt", "purpose": purpose.value, "status": "success"},
        )
        return plaintext_bytes.decode("utf-8")
