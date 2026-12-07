"""Rutas criptograficas internas (/internal/v1/encryption/...)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.dependencies import get_encryption_service
from app.application.commands.crypto_commands import (
    DecryptCommand,
    EncryptCommand,
    RotateKeyCommand,
)
from app.application.queries.crypto_queries import ListKeyMetadataQuery
from app.application.services.encryption_service import EncryptionApplicationService
from app.schemas.encryption_schemas import (
    DecryptRequest,
    DecryptResponse,
    EncryptRequest,
    EncryptResponse,
    KeyMetadataResponse,
    RotateKeyRequest,
    RotateKeyResponse,
)
from app.security.service_auth import ServiceIdentity, require_service_auth

router = APIRouter(prefix="/internal/v1/encryption", tags=["encryption"])


@router.post("/encrypt", response_model=EncryptResponse)
async def encrypt_payload(
    payload: EncryptRequest,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: EncryptionApplicationService = Depends(get_encryption_service),
) -> EncryptResponse:
    """Cifra un payload usando AES-256-GCM y clave derivada por HKDF-SHA-256."""
    envelope = service.encrypt(
        EncryptCommand(
            plaintext=payload.plaintext,
            purpose=payload.purpose,
            conversation_id=payload.conversation_id,
            sender_id=payload.sender_id,
            aad_context=payload.aad_context,
            key_version=payload.key_version,
        )
    )
    return EncryptResponse.model_validate(envelope)


@router.post("/decrypt", response_model=DecryptResponse)
async def decrypt_payload(
    payload: DecryptRequest,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: EncryptionApplicationService = Depends(get_encryption_service),
) -> DecryptResponse:
    """Descifra un sobre AES-256-GCM validando autenticidad de tag y AAD."""
    plaintext = service.decrypt(
        DecryptCommand(
            ciphertext_b64=payload.ciphertext_b64,
            nonce_b64=payload.nonce_b64,
            key_version=payload.key_version,
            purpose=payload.purpose,
            conversation_id=payload.conversation_id,
            sender_id=payload.sender_id,
            aad_context=payload.aad_context,
        )
    )
    return DecryptResponse(
        plaintext=plaintext,
        key_version=payload.key_version,
        purpose=payload.purpose.value,
    )


@router.post("/rotate", response_model=RotateKeyResponse, status_code=201)
async def rotate_keys(
    payload: RotateKeyRequest,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: EncryptionApplicationService = Depends(get_encryption_service),
) -> RotateKeyResponse:
    """Rota la version activa de claves manteniendo las previas en DECRYPT_ONLY."""
    active_version, rotated, synced = service.rotate(
        RotateKeyCommand(
            new_key_version=payload.new_key_version,
            purposes=payload.purposes,
        )
    )
    return RotateKeyResponse(
        active_key_version=active_version,
        rotated_keys=[KeyMetadataResponse.model_validate(item) for item in rotated],
        database_synced=synced,
    )


@router.get("/keys", response_model=list[KeyMetadataResponse])
async def list_keys(
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: EncryptionApplicationService = Depends(get_encryption_service),
) -> list[KeyMetadataResponse]:
    """Lista metadatos publicos de versiones de clave (sin material secreto)."""
    items = service.list_keys(ListKeyMetadataQuery())
    return [KeyMetadataResponse.model_validate(item) for item in items]
