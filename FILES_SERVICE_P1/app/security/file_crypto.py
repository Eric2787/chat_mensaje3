"""Motor criptografico por sobre (AES-256-GCM + DEK efimera por archivo)."""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.domain.entities import EncryptedFilePayload
from app.domain.exceptions import FileIntegrityError


class FileCryptoEngine:
    """Cifra y descifra archivos binarios con AES-256-GCM y verifica SHA-256."""

    DEK_BYTES = 32
    NONCE_BYTES = 12

    def encrypt_bytes(self, plaintext: bytes, aad: bytes) -> EncryptedFilePayload:
        """Genera DEK y nonce aleatorios, calcula SHA-256 y cifra el contenido."""
        dek = os.urandom(self.DEK_BYTES)
        nonce = os.urandom(self.NONCE_BYTES)
        sha256_plaintext = hashlib.sha256(plaintext).hexdigest()
        ciphertext = AESGCM(dek).encrypt(nonce, plaintext, aad)
        return EncryptedFilePayload(
            ciphertext_bytes=ciphertext,
            file_nonce_b64=base64.b64encode(nonce).decode("ascii"),
            dek_b64=base64.b64encode(dek).decode("ascii"),
            sha256_plaintext=sha256_plaintext,
        )

    def decrypt_bytes(
        self,
        *,
        ciphertext_bytes: bytes,
        file_nonce_b64: str,
        dek_b64: str,
        aad: bytes,
        expected_sha256: str,
    ) -> bytes:
        """Descifra el blob binario validando tag GCM, AAD y hash SHA-256 en tiempo constante."""
        try:
            dek = base64.b64decode(dek_b64, validate=True)
            nonce = base64.b64decode(file_nonce_b64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise FileIntegrityError("Material de clave o nonce de archivo malformado.") from exc

        if len(dek) != self.DEK_BYTES or len(nonce) != self.NONCE_BYTES:
            raise FileIntegrityError("Longitud invalida de DEK o nonce de archivo.")

        try:
            plaintext = AESGCM(dek).decrypt(nonce, ciphertext_bytes, aad)
        except InvalidTag as exc:
            raise FileIntegrityError(
                "Autenticidad AES-256-GCM invalida; el archivo o su contexto fue alterado."
            ) from exc

        actual_sha256 = hashlib.sha256(plaintext).hexdigest()
        if not hmac.compare_digest(actual_sha256, expected_sha256.lower()):
            raise FileIntegrityError(
                "El resumen SHA-256 del archivo descifrado no coincide con el registrado."
            )
        return plaintext
