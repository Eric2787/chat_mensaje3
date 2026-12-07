"""Almacen en memoria de metadatos de versiones de claves (sin material secreto)."""

from __future__ import annotations

import threading
from datetime import UTC, datetime

from app.domain.entities.key_metadata import KeyMetadataEntity
from app.domain.exceptions.crypto_exceptions import (
    DuplicateKeyVersionError,
    KeyVersionNotFoundError,
)
from app.domain.value_objects.crypto_types import KeyPurpose, KeyStatus


class KeyMetadataStore:
    """Gestiona versiones ACTIVE, DECRYPT_ONLY y RETIRED de forma thread-safe."""

    def __init__(self, initial_version: str = "v1") -> None:
        """Inicializa las versiones por proposito."""
        self._lock = threading.RLock()
        self._active_version = initial_version
        now = datetime.now(UTC)
        self._records: dict[tuple[str, str], KeyMetadataEntity] = {
            (initial_version, purpose.value): KeyMetadataEntity(
                key_version=initial_version,
                key_purpose=purpose.value,
                algorithm="AES-256-GCM",
                kdf_algorithm="HKDF-SHA-256",
                status=KeyStatus.ACTIVE.value,
                created_at_utc=now,
                rotated_at_utc=None,
                retired_at_utc=None,
            )
            for purpose in KeyPurpose
        }

    def get_active_version(self) -> str:
        """Retorna la version de clave activa actual."""
        with self._lock:
            return self._active_version

    def get_key_status(self, key_version: str, purpose: str) -> KeyMetadataEntity:
        """Obtiene metadatos de una version y proposito."""
        with self._lock:
            entity = self._records.get((key_version, purpose))
            if entity is None:
                raise KeyVersionNotFoundError(key_version, purpose)
            return entity

    def list_keys(self) -> list[KeyMetadataEntity]:
        """Lista todos los metadatos de claves ordenados cronologicamente."""
        with self._lock:
            items = list(self._records.values())
            items.sort(key=lambda item: (item.created_at_utc, item.key_version, item.key_purpose))
            return items

    def rotate(self, new_key_version: str, purposes: list[str] | None = None) -> list[KeyMetadataEntity]:
        """Pasa claves ACTIVE previas a DECRYPT_ONLY y activa la nueva version."""
        target_purposes = purposes or [p.value for p in KeyPurpose]
        with self._lock:
            for purpose in target_purposes:
                if (new_key_version, purpose) in self._records:
                    raise DuplicateKeyVersionError(new_key_version)
            now = datetime.now(UTC)
            for meta in self._records.values():
                if meta.key_purpose in target_purposes and meta.status == KeyStatus.ACTIVE.value:
                    meta.status = KeyStatus.DECRYPT_ONLY.value
                    meta.rotated_at_utc = now
            created: list[KeyMetadataEntity] = []
            for purpose in target_purposes:
                record = KeyMetadataEntity(
                    key_version=new_key_version,
                    key_purpose=purpose,
                    algorithm="AES-256-GCM",
                    kdf_algorithm="HKDF-SHA-256",
                    status=KeyStatus.ACTIVE.value,
                    created_at_utc=now,
                    rotated_at_utc=None,
                    retired_at_utc=None,
                )
                self._records[(new_key_version, purpose)] = record
                created.append(record)
            self._active_version = new_key_version
            return created
