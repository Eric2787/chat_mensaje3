"""Hashing seguro de contrasenas con Argon2id."""

from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError


class Argon2PasswordService:
    """Servicio de hashing y verificacion de contrasenas basado en Argon2id."""

    def __init__(
        self,
        *,
        time_cost: int = 3,
        memory_cost: int = 65536,
        parallelism: int = 4,
    ) -> None:
        self._hasher = PasswordHasher(
            time_cost=time_cost,
            memory_cost=memory_cost,
            parallelism=parallelism,
            hash_len=32,
            salt_len=16,
        )

    def hash_password(self, plain_password: str) -> str:
        """Genera un hash Argon2id seguro a partir de la contrasena en texto plano."""
        return self._hasher.hash(plain_password)

    def verify_password(self, stored_hash: str, plain_password: str) -> bool:
        """Verifica en tiempo seguro si la contrasena coincide con el hash almacenado."""
        try:
            return self._hasher.verify(stored_hash, plain_password)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False

    def needs_rehash(self, stored_hash: str) -> bool:
        """Indica si el hash debe recalcularse con los parametros vigentes."""
        try:
            return self._hasher.check_needs_rehash(stored_hash)
        except InvalidHashError:
            return True
