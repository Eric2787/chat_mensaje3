"""Almacen local endurecido para blobs binarios cifrados con AES-256-GCM."""

from __future__ import annotations

import asyncio
import os
import re
import uuid
from pathlib import Path

from app.domain.exceptions import ResourceNotFoundError, ValidationDomainError
from app.domain.repositories import EncryptedBlobStorage

_SAFE_STORAGE_KEY_REGEX = re.compile(r"^[a-f0-9]{2}/[A-Za-z0-9_-]{8,64}\.enc$")


class LocalEncryptedBlobStorage(EncryptedBlobStorage):
    """Guarda blobs cifrados de forma atomica evitando path traversal."""

    def __init__(self, base_dir: Path) -> None:
        """Inicializa el directorio raiz de blobs cifrados."""
        self._base_dir = base_dir.resolve()
        self._base_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def build_storage_key(file_id: str) -> str:
        """Genera una clave de almacenamiento fragmentada por prefijo de 2 caracteres."""
        cleaned = re.sub(r"[^A-Za-z0-9_-]", "", file_id)
        if len(cleaned) < 8:
            raise ValidationDomainError(
                message="Identificador de archivo invalido para almacenamiento.",
                code="INVALID_STORAGE_KEY",
            )
        shard = cleaned[:2].lower()
        return f"{shard}/{cleaned}.enc"

    def _resolve_safe_path(self, storage_key: str) -> Path:
        """Valida formato de storage_key y contencion estricta dentro de base_dir."""
        normalized = storage_key.strip().replace("\\", "/")
        if not _SAFE_STORAGE_KEY_REGEX.match(normalized):
            raise ValidationDomainError(
                message="Clave de almacenamiento invalida.",
                code="INVALID_STORAGE_KEY",
            )
        candidate = (self._base_dir / normalized).resolve()
        if not candidate.is_relative_to(self._base_dir):
            raise ValidationDomainError(
                message="Ruta de almacenamiento fuera del directorio autorizado.",
                code="PATH_TRAVERSAL_BLOCKED",
            )
        return candidate

    def _put_sync(self, storage_key: str, encrypted_bytes: bytes) -> None:
        """Escribe un blob cifrado de manera atomica con archivo temporal y os.replace."""
        target = self._resolve_safe_path(storage_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = target.with_name(f".tmp-{uuid.uuid4().hex}")
        try:
            with open(tmp_path, "wb") as handle:
                handle.write(encrypted_bytes)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, target)
            try:
                os.chmod(target, 0o600)
            except OSError:
                return
        finally:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)

    def _get_sync(self, storage_key: str) -> bytes:
        """Lee un blob cifrado desde almacenamiento local."""
        target = self._resolve_safe_path(storage_key)
        if not target.is_file():
            raise ResourceNotFoundError(
                message="El contenido cifrado del archivo no existe en almacenamiento.",
                code="FILE_BLOB_NOT_FOUND",
            )
        return target.read_bytes()

    def _delete_sync(self, storage_key: str) -> bool:
        """Elimina un blob cifrado si existe."""
        target = self._resolve_safe_path(storage_key)
        if not target.is_file():
            return False
        target.unlink(missing_ok=True)
        return True

    def _health_sync(self) -> bool:
        """Verifica que el directorio raiz exista y permita escritura."""
        try:
            self._base_dir.mkdir(parents=True, exist_ok=True)
            probe = self._base_dir / f".health-{uuid.uuid4().hex}"
            probe.write_bytes(b"ok")
            probe.unlink(missing_ok=True)
            return True
        except OSError:
            return False

    async def put_blob(self, storage_key: str, encrypted_bytes: bytes) -> None:
        """Guarda bytes cifrados de forma atomica en hilo de trabajo."""
        await asyncio.to_thread(self._put_sync, storage_key, encrypted_bytes)

    async def get_blob(self, storage_key: str) -> bytes:
        """Recupera bytes cifrados en hilo de trabajo."""
        return await asyncio.to_thread(self._get_sync, storage_key)

    async def delete_blob(self, storage_key: str) -> bool:
        """Elimina blob cifrado en hilo de trabajo."""
        return await asyncio.to_thread(self._delete_sync, storage_key)

    async def health_check(self) -> bool:
        """Verifica disponibilidad de almacenamiento local."""
        return await asyncio.to_thread(self._health_sync)
