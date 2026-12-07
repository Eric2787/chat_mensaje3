"""Excepciones de dominio para ENCRYPTION_SERVICE_P1."""

from __future__ import annotations

from typing import Any


class EncryptionDomainError(Exception):
    """Excepcion base de dominio criptografico."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        """Inicializa la excepcion con codigo HTTP normalizado."""
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or []


class CryptoTamperError(EncryptionDomainError):
    """Error lanzado cuando falla la etiqueta GCM por manipulacion de ciphertext o AAD."""

    def __init__(self, message: str = "Fallo de autenticacion GCM: datos manipulados o AAD invalida.") -> None:
        """Inicializa error 422 CRYPTO_TAMPER_DETECTED."""
        super().__init__(
            code="CRYPTO_TAMPER_DETECTED",
            message=message,
            status_code=422,
            details=[],
        )


class KeyVersionNotFoundError(EncryptionDomainError):
    """Version de clave solicitada no existe."""

    def __init__(self, key_version: str, purpose: str) -> None:
        """Inicializa error 404 para version ausente."""
        super().__init__(
            code="KEY_VERSION_NOT_FOUND",
            message=f"Version de clave '{key_version}' para proposito '{purpose}' no encontrada.",
            status_code=404,
            details=[{"key_version": key_version, "purpose": purpose}],
        )


class KeyRetiredError(EncryptionDomainError):
    """Intento de uso de una clave retirada o invalida para la operacion."""

    def __init__(self, key_version: str, status: str) -> None:
        """Inicializa error 422 por estado de clave incompatible."""
        super().__init__(
            code="KEY_STATUS_INVALID",
            message=f"La clave '{key_version}' se encuentra en estado '{status}'.",
            status_code=422,
            details=[{"key_version": key_version, "status": status}],
        )


class DuplicateKeyVersionError(EncryptionDomainError):
    """La version de clave ya existe en el registro."""

    def __init__(self, key_version: str) -> None:
        """Inicializa error 409 por version duplicada."""
        super().__init__(
            code="KEY_VERSION_ALREADY_EXISTS",
            message=f"La version de clave '{key_version}' ya existe.",
            status_code=409,
            details=[{"key_version": key_version}],
        )
