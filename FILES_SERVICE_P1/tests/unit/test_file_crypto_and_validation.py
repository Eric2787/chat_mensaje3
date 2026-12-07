"""Pruebas unitarias de validacion de archivos, criptografia AES-GCM y almacenamiento."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.domain.exceptions import (
    FileIntegrityError,
    FileSizeExceededError,
    UnsupportedMediaTypeError,
    ValidationDomainError,
)
from app.domain.value_objects import build_file_aad
from app.infrastructure.storage.local_encrypted_storage import LocalEncryptedBlobStorage
from app.security.file_crypto import FileCryptoEngine
from app.security.file_validator import sanitize_filename, validate_file_content
from settings import Settings


def test_sanitize_filename_blocks_path_traversal() -> None:
    """Neutraliza rutas relativas y caracteres de control en nombres de archivo."""
    safe, ascii_safe = sanitize_filename("../../etc/passwd/../../report\x00final.pdf")
    assert "/" not in safe and "\\" not in safe and ".." not in safe
    assert safe == "reportfinal.pdf"
    assert ascii_safe == "reportfinal.pdf"


def test_validate_file_rejects_dangerous_extensions(test_settings: Settings) -> None:
    """Bloquea ejecutables y scripts aunque declaren un MIME benigno."""
    with pytest.raises(UnsupportedMediaTypeError) as exc_info:
        validate_file_content(
            raw_filename="payload.exe",
            declared_content_type="application/pdf",
            data=b"%PDF-1.7 fake",
            settings=test_settings,
        )
    assert exc_info.value.code == "DANGEROUS_FILE_EXTENSION"


def test_validate_file_rejects_magic_byte_spoofing(test_settings: Settings) -> None:
    """Rechaza archivos cuya cabecera binaria no corresponde al PDF o PNG declarado."""
    with pytest.raises(UnsupportedMediaTypeError):
        validate_file_content(
            raw_filename="documento.pdf",
            declared_content_type="application/pdf",
            data=b"MZ\x90\x00not-a-pdf",
            settings=test_settings,
        )

    with pytest.raises(UnsupportedMediaTypeError):
        validate_file_content(
            raw_filename="foto.png",
            declared_content_type="image/png",
            data=b"GIF89a-wrong-header",
            settings=test_settings,
        )


def test_validate_file_enforces_size_limit(test_settings: Settings) -> None:
    """Rechaza archivos que superan MAX_FILE_SIZE_BYTES con error 413."""
    oversized = b"%PDF-1.4\n" + (b"A" * (test_settings.max_file_size_bytes + 1))
    with pytest.raises(FileSizeExceededError) as exc_info:
        validate_file_content(
            raw_filename="grande.pdf",
            declared_content_type="application/pdf",
            data=oversized,
            settings=test_settings,
        )
    assert exc_info.value.status_code == 413


def test_file_crypto_roundtrip_and_tamper_detection() -> None:
    """Verifica cifrado/descifrado AES-256-GCM y deteccion de alteracion de ciphertext o AAD."""
    engine = FileCryptoEngine()
    plaintext = b"%PDF-1.7\nContenido confidencial de prueba."
    aad = build_file_aad(
        file_id="file-123",
        conversation_id="conv-1",
        sender_id="user-alice",
        sha256_plaintext="0" * 64,
        content_type="application/pdf",
    )
    encrypted = engine.encrypt_bytes(plaintext, aad)
    assert encrypted.ciphertext_bytes != plaintext

    recovered = engine.decrypt_bytes(
        ciphertext_bytes=encrypted.ciphertext_bytes,
        file_nonce_b64=encrypted.file_nonce_b64,
        dek_b64=encrypted.dek_b64,
        aad=aad,
        expected_sha256=encrypted.sha256_plaintext,
    )
    assert recovered == plaintext

    # Alteracion de 1 byte en ciphertext debe fallar por tag GCM
    tampered_ct = bytes([encrypted.ciphertext_bytes[0] ^ 0xFF]) + encrypted.ciphertext_bytes[1:]
    with pytest.raises(FileIntegrityError):
        engine.decrypt_bytes(
            ciphertext_bytes=tampered_ct,
            file_nonce_b64=encrypted.file_nonce_b64,
            dek_b64=encrypted.dek_b64,
            aad=aad,
            expected_sha256=encrypted.sha256_plaintext,
        )

    # AAD distinta debe fallar
    wrong_aad = build_file_aad(
        file_id="file-123",
        conversation_id="conv-otra",
        sender_id="user-alice",
        sha256_plaintext="0" * 64,
        content_type="application/pdf",
    )
    with pytest.raises(FileIntegrityError):
        engine.decrypt_bytes(
            ciphertext_bytes=encrypted.ciphertext_bytes,
            file_nonce_b64=encrypted.file_nonce_b64,
            dek_b64=encrypted.dek_b64,
            aad=wrong_aad,
            expected_sha256=encrypted.sha256_plaintext,
        )


async def test_local_blob_storage_blocks_traversal_and_writes_atomically(tmp_path: Path) -> None:
    """Comprueba escritura atomica, lectura, borrado y bloqueo de traversal."""
    storage = LocalEncryptedBlobStorage(tmp_path / "blobs")
    key = LocalEncryptedBlobStorage.build_storage_key("ab123456-7890")
    await storage.put_blob(key, b"encrypted-data")
    assert await storage.get_blob(key) == b"encrypted-data"
    assert await storage.health_check() is True

    with pytest.raises(ValidationDomainError):
        await storage.get_blob("../escape.enc")

    assert await storage.delete_blob(key) is True
