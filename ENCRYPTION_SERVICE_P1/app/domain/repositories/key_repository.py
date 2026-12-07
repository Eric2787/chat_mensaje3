"""Contrato de repositorio para metadatos de versiones de claves."""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.domain.entities.key_metadata import KeyMetadataEntity


class KeyMetadataRepository(ABC):
    """Puerto de acceso a metadatos de claves."""

    @abstractmethod
    def get_active_version(self) -> str:
        """Obtiene la version activa actual."""
        raise NotImplementedError("get_active_version debe implementarse.")

    @abstractmethod
    def get_key_status(self, key_version: str, purpose: str) -> KeyMetadataEntity:
        """Consulta el estado de una version de clave y proposito."""
        raise NotImplementedError("get_key_status debe implementarse.")

    @abstractmethod
    def list_keys(self) -> list[KeyMetadataEntity]:
        """Lista todas las versiones de claves registradas."""
        raise NotImplementedError("list_keys debe implementarse.")

    @abstractmethod
    def rotate(
        self, new_key_version: str, purposes: list[str] | None = None
    ) -> list[KeyMetadataEntity]:
        """Rota la version activa de claves."""
        raise NotImplementedError("rotate debe implementarse.")
