"""Cliente HTTP hacia ENCRYPTION_SERVICE_P1 para envoltura de DEKs por archivo."""

from __future__ import annotations

from typing import Any

from app.domain.entities import WrappedDekEnvelope
from app.domain.exceptions import UpstreamServiceUnavailableError
from app.domain.repositories import KeyWrappingGateway
from app.infrastructure.clients.base_http import BaseInternalHttpClient
from settings import Settings


class EncryptionServiceClient(BaseInternalHttpClient, KeyWrappingGateway):
    """Delega el cifrado y descifrado de DEKs (purpose=file_key) en ENCRYPTION_SERVICE_P1."""

    def __init__(
        self,
        settings: Settings,
        transport: Any | None = None,
    ) -> None:
        """Inicializa cliente contra ENCRYPTION_SERVICE_URL."""
        super().__init__(
            service_name="ENCRYPTION_SERVICE_P1",
            base_url=str(settings.encryption_service_url),
            settings=settings,
            transport=transport,
        )

    async def wrap_dek(
        self,
        *,
        dek_b64: str,
        file_id: str,
        conversation_id: str,
        sender_id: str,
        sha256_plaintext: str,
        correlation_id: str,
    ) -> WrappedDekEnvelope:
        """Envuelve la DEK Base64 del archivo usando AES-256-GCM y HKDF purpose=file_key."""
        _, data = await self.request_json(
            "POST",
            "/internal/v1/encryption/encrypt",
            json_body={
                "plaintext": dek_b64,
                "purpose": "file_key",
                "conversation_id": conversation_id,
                "sender_id": sender_id,
                "aad_context": {
                    "file_id": file_id,
                    "sha256": sha256_plaintext,
                },
            },
            correlation_id=correlation_id,
            max_retries=0,
        )
        ciphertext_b64 = str(data.get("ciphertext_b64") or "")
        nonce_b64 = str(data.get("nonce_b64") or "")
        key_version = str(data.get("key_version") or "")
        if not ciphertext_b64 or not nonce_b64 or not key_version:
            raise UpstreamServiceUnavailableError(
                service_name="ENCRYPTION_SERVICE_P1",
                message="Respuesta incompleta de ENCRYPTION_SERVICE_P1 al envolver DEK.",
                code="INVALID_ENCRYPTION_RESPONSE",
                status_code=502,
            )
        return WrappedDekEnvelope(
            ciphertext_b64=ciphertext_b64,
            nonce_b64=nonce_b64,
            encryption_key_version=key_version,
        )

    async def unwrap_dek(
        self,
        *,
        wrapped_dek_ciphertext: str,
        wrapped_dek_nonce: str,
        encryption_key_version: str,
        file_id: str,
        conversation_id: str,
        sender_id: str,
        sha256_plaintext: str,
        correlation_id: str,
    ) -> str:
        """Desenvuelve la DEK Base64 validando version de clave y contexto AAD del archivo."""
        _, data = await self.request_json(
            "POST",
            "/internal/v1/encryption/decrypt",
            json_body={
                "ciphertext_b64": wrapped_dek_ciphertext,
                "nonce_b64": wrapped_dek_nonce,
                "key_version": encryption_key_version,
                "purpose": "file_key",
                "conversation_id": conversation_id,
                "sender_id": sender_id,
                "aad_context": {
                    "file_id": file_id,
                    "sha256": sha256_plaintext,
                },
            },
            correlation_id=correlation_id,
            max_retries=0,
        )
        dek_b64 = str(data.get("plaintext") or "")
        if not dek_b64:
            raise UpstreamServiceUnavailableError(
                service_name="ENCRYPTION_SERVICE_P1",
                message="Respuesta incompleta de ENCRYPTION_SERVICE_P1 al desenvolver DEK.",
                code="INVALID_ENCRYPTION_RESPONSE",
                status_code=502,
            )
        return dek_b64
