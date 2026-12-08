"""Cliente HTTP hacia ENCRYPTION_SERVICE_P1."""

from __future__ import annotations

import json
import time

import httpx

from app.domain.exceptions import UpstreamServiceUnavailableError
from app.domain.value_objects import EncryptedMessageBlob, build_message_aad
from app.infrastructure.clients.base_http import BaseInternalHttpClient
from settings import Settings


class EncryptionServiceClient(BaseInternalHttpClient):
    """Delega el cifrado autenticado AES-256-GCM en ENCRYPTION_SERVICE_P1."""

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
        self._cached_key_version: str | None = None
        self._cache_expires_at: float = 0.0

    async def get_active_key_version(self, correlation_id: str) -> str:
        """Obtiene la version activa de clave de cifrado para alinear el AAD."""
        now = time.monotonic()
        if self._cached_key_version is not None and now < self._cache_expires_at:
            return self._cached_key_version

        status_code, data = await self.request_json(
            "GET",
            "/internal/v1/encryption/keys",
            correlation_id=correlation_id,
            max_retries=1,
        )
        if status_code == 200:
            items = data.get("items") or []
            for item in items:
                if (
                    isinstance(item, dict)
                    and item.get("key_purpose") == "message_payload"
                    and item.get("status") == "ACTIVE"
                    and item.get("key_version")
                ):
                    self._cached_key_version = str(item["key_version"])
                    self._cache_expires_at = now + 60.0
                    return self._cached_key_version

        self._cached_key_version = "v1"
        self._cache_expires_at = now + 30.0
        return self._cached_key_version

    @staticmethod
    def _extract_encrypted_payload(data: dict[str, object]) -> str:
        """Serializa ciphertext_b64 y nonce_b64 o conserva encrypted_payload directo."""
        if data.get("ciphertext_b64") and data.get("nonce_b64"):
            return json.dumps(
                {
                    "ciphertext_b64": str(data["ciphertext_b64"]),
                    "nonce_b64": str(data["nonce_b64"]),
                },
                separators=(",", ":"),
            )
        return str(data.get("encrypted_payload") or data.get("ciphertext") or "")

    async def encrypt_message_payload(
        self,
        plaintext: str,
        conversation_id: str,
        sender_id: str,
        correlation_id: str,
    ) -> EncryptedMessageBlob:
        """Cifra un mensaje usando AAD canonico compartido con HISTORY_SERVICE_P1."""
        key_version = await self.get_active_key_version(correlation_id)
        aad = build_message_aad(conversation_id, sender_id, key_version)

        _, data = await self.request_json(
            "POST",
            "/internal/v1/encryption/encrypt",
            json_body={
                "plaintext": plaintext,
                "purpose": "message_payload",
                "conversation_id": conversation_id,
                "sender_id": sender_id,
                "aad_context": {"aad": aad},
                "key_version": key_version,
            },
            correlation_id=correlation_id,
            max_retries=0,
        )

        returned_version = str(data.get("encryption_key_version") or data.get("key_version") or "")
        encrypted_payload = self._extract_encrypted_payload(data)
        if not encrypted_payload or not returned_version:
            raise UpstreamServiceUnavailableError(
                service_name="ENCRYPTION_SERVICE_P1",
                message="Respuesta incompleta de ENCRYPTION_SERVICE_P1.",
                code="INVALID_ENCRYPTION_RESPONSE",
                status_code=502,
            )

        if returned_version != key_version:
            # Si hubo rotacion reciente de clave, re-ciframos una vez con el AAD de la nueva version.
            self._cached_key_version = returned_version
            self._cache_expires_at = time.monotonic() + 60.0
            realigned_aad = build_message_aad(conversation_id, sender_id, returned_version)
            _, data = await self.request_json(
                "POST",
                "/internal/v1/encryption/encrypt",
                json_body={
                    "plaintext": plaintext,
                    "purpose": "message_payload",
                    "conversation_id": conversation_id,
                    "sender_id": sender_id,
                    "aad_context": {"aad": realigned_aad},
                    "key_version": returned_version,
                },
                correlation_id=correlation_id,
                max_retries=0,
            )
            encrypted_payload = self._extract_encrypted_payload(data)
            returned_version = str(
                data.get("encryption_key_version") or data.get("key_version") or returned_version
            )

        return EncryptedMessageBlob(
            encrypted_payload=encrypted_payload,
            encryption_key_version=returned_version,
            algorithm=str(data.get("algorithm") or "AES-256-GCM"),
        )
