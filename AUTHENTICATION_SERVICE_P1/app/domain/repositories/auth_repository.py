"""Interfaz abstracta de repositorio de autenticacion."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime

from app.domain.entities.auth_entities import (
    AuthSession,
    RefreshTokenRecord,
    UserCredentials,
)
from app.domain.value_objects.role import Role


class AuthRepository(ABC):
    """Puerto de persistencia delegada hacia DATABASE_SERVICE_P1."""

    @abstractmethod
    async def create_user_with_credentials(
        self,
        *,
        user_id: str,
        username: str,
        display_name: str,
        email: str,
        password_hash: str,
        role: Role,
        correlation_id: str,
    ) -> UserCredentials:
        """Crea el usuario y sus credenciales iniciales de forma atomica."""
        raise NotImplementedError("Subclasses must implement create_user_with_credentials.")

    @abstractmethod
    async def get_credentials_by_username(
        self,
        *,
        username: str,
        correlation_id: str,
    ) -> UserCredentials | None:
        """Obtiene credenciales por nombre de usuario."""
        raise NotImplementedError("Subclasses must implement get_credentials_by_username.")

    @abstractmethod
    async def get_credentials_by_user_id(
        self,
        *,
        user_id: str,
        correlation_id: str,
    ) -> UserCredentials | None:
        """Obtiene credenciales por identificador de usuario."""
        raise NotImplementedError("Subclasses must implement get_credentials_by_user_id.")

    @abstractmethod
    async def update_login_state(
        self,
        *,
        user_id: str,
        failed_attempts: int,
        locked_until_utc: datetime | None,
        correlation_id: str,
    ) -> None:
        """Actualiza contador de intentos fallidos y fecha de bloqueo temporal."""
        raise NotImplementedError("Subclasses must implement update_login_state.")

    @abstractmethod
    async def update_password_hash(
        self,
        *,
        user_id: str,
        password_hash: str,
        changed_at_utc: datetime,
        correlation_id: str,
    ) -> None:
        """Actualiza el hash Argon2id de la contrasena del usuario."""
        raise NotImplementedError("Subclasses must implement update_password_hash.")

    @abstractmethod
    async def create_session(
        self,
        *,
        session: AuthSession,
        correlation_id: str,
    ) -> AuthSession:
        """Registra una nueva sesion de autenticacion."""
        raise NotImplementedError("Subclasses must implement create_session.")

    @abstractmethod
    async def get_session(
        self,
        *,
        session_id: str,
        correlation_id: str,
    ) -> AuthSession | None:
        """Consulta una sesion por su identificador."""
        raise NotImplementedError("Subclasses must implement get_session.")

    @abstractmethod
    async def revoke_session(
        self,
        *,
        session_id: str,
        reason: str,
        correlation_id: str,
    ) -> None:
        """Revoca una sesion especifica."""
        raise NotImplementedError("Subclasses must implement revoke_session.")

    @abstractmethod
    async def revoke_all_user_sessions(
        self,
        *,
        user_id: str,
        reason: str,
        correlation_id: str,
    ) -> int:
        """Revoca todas las sesiones activas y refresh tokens de un usuario."""
        raise NotImplementedError("Subclasses must implement revoke_all_user_sessions.")

    @abstractmethod
    async def create_refresh_token(
        self,
        *,
        token: RefreshTokenRecord,
        correlation_id: str,
    ) -> RefreshTokenRecord:
        """Persiste el hash SHA-256 de un refresh token rotativo."""
        raise NotImplementedError("Subclasses must implement create_refresh_token.")

    @abstractmethod
    async def get_refresh_token_by_hash(
        self,
        *,
        token_hash_sha256: str,
        correlation_id: str,
    ) -> RefreshTokenRecord | None:
        """Busca un refresh token por su hash SHA-256."""
        raise NotImplementedError("Subclasses must implement get_refresh_token_by_hash.")

    @abstractmethod
    async def mark_refresh_token_used(
        self,
        *,
        token_id: str,
        used_at_utc: datetime,
        correlation_id: str,
    ) -> None:
        """Marca un refresh token como consumido durante rotacion."""
        raise NotImplementedError("Subclasses must implement mark_refresh_token_used.")

    @abstractmethod
    async def revoke_token_family(
        self,
        *,
        token_family_id: str,
        reason: str,
        correlation_id: str,
    ) -> None:
        """Revoca toda una familia de tokens y su sesion al detectar reuso."""
        raise NotImplementedError("Subclasses must implement revoke_token_family.")

    @abstractmethod
    async def health_check(self, *, correlation_id: str) -> bool:
        """Verifica conectividad con DATABASE_SERVICE_P1."""
        raise NotImplementedError("Subclasses must implement health_check.")
