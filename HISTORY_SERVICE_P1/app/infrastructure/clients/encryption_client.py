"""Cliente HTTP hacia ENCRYPTION_SERVICE_P1 para descifrado autorizado."""

from __future__ import annotations

import json

import httpx

from app.domain.exceptions import UpstreamServiceUnavailableError
from app.domain.value_objects import build_message_aad
from app.infrastructure.clients.base_http import BaseInternalHttpClient
from settings import Settings


class EncryptionServiceClient(BaseInternalHttpClient):
    """Delega el descifrado AES-256-GCM en ENCRYPTION_SERVICE_P1 con AAD verificado."""

    def __init__(
        self,
        settings: Settings,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        """Inicializa cliente contra ENCRYPTION_SERVICE_URL."""
        super().__init__(
            service_name="ENCRYPTION_SERVICE_P1",
            base_url=str(settings.encryption_service_url),
            settings=settings,
            transport=transport,
        )

    async def decrypt_message_payload(
        self,
        *,
        encrypted_payload: str,
        encryption_key_version: str,
        conversation_id: str,
        sender_id: str,
        correlation_id: str,
    ) -> str:
        """Descifra un mensaje usando el AAD canonico conversation_id|sender_id|key_version|message_payload."""
        aad = build_message_aad(conversation_id, sender_id, encryption_key_version)
        try:
            envelope = json.loads(encrypted_payload)
        except ValueError:
            envelope = {}
        if isinstance(envelope, dict) and envelope.get("ciphertext_b64") and envelope.get("nonce_b64"):
            ciphertext_b64 = str(envelope["ciphertext_b64"])
            nonce_b64 = str(envelope["nonce_b64"])
        else:
            ciphertext_b64 = encrypted_payload
            nonce_b64 = ""

        _, data = await self.request_json(
            "POST",
            "/internal/v1/encryption/decrypt",
            json_body={
                "ciphertext_b64": ciphertext_b64,
                "nonce_b64": nonce_b64,
                "key_version": encryption_key_version,
                "purpose": "message_payload",
                "conversation_id": conversation_id,
                "sender_id": sender_id,
                "aad_context": {"aad": aad},
            },
            correlation_id=correlation_id,
            max_retries=1,
        )
        plaintext = data.get("plaintext")
        if plaintext is None:
            raise UpstreamServiceUnavailableError(
                service_name="ENCRYPTION_SERVICE_P1",
                message="Respuesta de descifrado incompleta desde ENCRYPTION_SERVICE_P1.",
                code="INVALID_DECRYPTION_RESPONSE",
                status_code=502,
            )
        return str(plaintext)
