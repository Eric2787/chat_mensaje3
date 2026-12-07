"""Servicio de aplicacion para operaciones criptograficas y rotacion de claves."""

from __future__ import annotations

from app.application.commands.crypto_commands import (
    DecryptCommand,
    EncryptCommand,
    RotateKeyCommand,
)
from app.application.queries.crypto_queries import ListKeyMetadataQuery
from app.domain.entities.key_metadata import EncryptedEnvelopeEntity, KeyMetadataEntity
from app.domain.repositories.key_repository import KeyMetadataRepository
from app.domain.value_objects.crypto_types import KeyPurpose, KeyStatus
from app.infrastructure.clients.database_client import DatabaseMetadataClient
from app.security.crypto_engine import CryptoEngine
from app.utils.metrics import metrics_registry


class EncryptionApplicationService:
    """Orquesta cifrado, descifrado, rotacion y consulta de metadatos."""

    def __init__(
        self,
        *,
        engine: CryptoEngine,
        repository: KeyMetadataRepository,
        db_client: DatabaseMetadataClient | None = None,
    ) -> None:
        """Inicializa el servicio de aplicacion criptografico."""
        self._engine = engine
        self._repo = repository
        self._db_client = db_client

    def health_check(self) -> bool:
        """Verifica que exista una version activa y la derivacion HKDF funcione."""
        active = self._repo.get_active_version()
        key_bytes = self._engine.derive_key(active, KeyPurpose.MESSAGE_PAYLOAD)
        return len(key_bytes) == 32

    def encrypt(self, cmd: EncryptCommand) -> EncryptedEnvelopeEntity:
        """Ejecuta cifrado autenticado AES-256-GCM."""
        return self._engine.encrypt(
            plaintext=cmd.plaintext,
            purpose=cmd.purpose,
            conversation_id=cmd.conversation_id,
            sender_id=cmd.sender_id,
            aad_context=cmd.aad_context,
            key_version=cmd.key_version,
        )

    def decrypt(self, cmd: DecryptCommand) -> str:
        """Ejecuta descifrado autenticado AES-256-GCM."""
        return self._engine.decrypt(
            ciphertext_b64=cmd.ciphertext_b64,
            nonce_b64=cmd.nonce_b64,
            key_version=cmd.key_version,
            purpose=cmd.purpose,
            conversation_id=cmd.conversation_id,
            sender_id=cmd.sender_id,
            aad_context=cmd.aad_context,
        )

    def rotate(self, cmd: RotateKeyCommand) -> tuple[str, list[KeyMetadataEntity], bool]:
        """Rota la version activa de clave y sincroniza opcionalmente con DATABASE_SERVICE_P1."""
        purpose_names = [item.value for item in cmd.purposes]
        rotated = self._repo.rotate(cmd.new_key_version, purpose_names)
        metrics_registry.inc(
            "encryption_operations_total",
            {"operation": "rotate", "purpose": "all", "status": "success"},
        )
        synced = False
        if self._db_client is not None and self._db_client.is_configured():
            try:
                self._db_client.sync_rotation(cmd.new_key_version, purpose_names)
                synced = True
            except Exception:
                synced = False
        return self._repo.get_active_version(), rotated, synced

    def list_keys(self, query: ListKeyMetadataQuery) -> list[KeyMetadataEntity]:
        """Lista metadatos no secretos de claves."""
        items = self._repo.list_keys()
        if not query.include_retired:
            return [item for item in items if item.status != KeyStatus.RETIRED.value]
        return items
