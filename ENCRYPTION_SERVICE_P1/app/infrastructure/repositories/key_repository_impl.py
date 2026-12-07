"""Repositorio de metadatos respaldado por KeyMetadataStore."""

from __future__ import annotations

from app.domain.entities.key_metadata import KeyMetadataEntity
from app.domain.repositories.key_repository import KeyMetadataRepository
from app.infrastructure.database.key_store import KeyMetadataStore


class InMemoryKeyMetadataRepository(KeyMetadataRepository):
    """Adaptador de KeyMetadataRepository sobre KeyMetadataStore."""

    def __init__(self, store: KeyMetadataStore) -> None:
        """Inicializa el repositorio con la instancia KeyMetadataStore."""
        self._store = store

    def get_active_version(self) -> str:
        """Retorna la version activa actual."""
        return self._store.get_active_version()

    def get_key_status(self, key_version: str, purpose: str) -> KeyMetadataEntity:
        """Obtiene metadatos de una version y proposito."""
        return self._store.get_key_status(key_version, purpose)

    def list_keys(self) -> list[KeyMetadataEntity]:
        """Lista todos los metadatos de claves."""
        return self._store.list_keys()

    def rotate(
        self, new_key_version: str, purposes: list[str] | None = None
    ) -> list[KeyMetadataEntity]:
        """Rota versiones de clave."""
        return self._store.rotate(new_key_version, purposes)
