"""Interfaz abstracta de repositorio de usuarios, contactos y bloqueos."""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.domain.entities.user_entities import UserBlock, UserContact, UserProfile


class UserRepository(ABC):
    """Puerto de persistencia delegada hacia DATABASE_SERVICE_P1."""

    @abstractmethod
    async def create_user(
        self,
        *,
        user_id: str,
        username: str,
        display_name: str,
        email: str,
        bio: str | None,
        privacy_searchable: bool,
        privacy_show_status: bool,
        correlation_id: str,
    ) -> UserProfile:
        """Crea un perfil de usuario en CHAT_USERS."""
        raise NotImplementedError("Subclasses must implement create_user.")

    @abstractmethod
    async def get_user_by_id(
        self,
        *,
        user_id: str,
        correlation_id: str,
    ) -> UserProfile | None:
        """Obtiene un perfil por su UUID."""
        raise NotImplementedError("Subclasses must implement get_user_by_id.")

    @abstractmethod
    async def update_user(
        self,
        *,
        user_id: str,
        fields: dict[str, object],
        correlation_id: str,
    ) -> UserProfile:
        """Actualiza campos permitidos del perfil de usuario."""
        raise NotImplementedError("Subclasses must implement update_user.")

    @abstractmethod
    async def search_users(
        self,
        *,
        query: str,
        limit: int,
        offset: int,
        correlation_id: str,
    ) -> list[UserProfile]:
        """Busca perfiles buscables por username o display_name."""
        raise NotImplementedError("Subclasses must implement search_users.")

    @abstractmethod
    async def add_contact(
        self,
        *,
        owner_user_id: str,
        contact_user_id: str,
        alias_name: str | None,
        correlation_id: str,
    ) -> UserContact:
        """Agrega un contacto al propietario."""
        raise NotImplementedError("Subclasses must implement add_contact.")

    @abstractmethod
    async def remove_contact(
        self,
        *,
        owner_user_id: str,
        contact_user_id: str,
        correlation_id: str,
    ) -> bool:
        """Elimina un contacto del propietario."""
        raise NotImplementedError("Subclasses must implement remove_contact.")

    @abstractmethod
    async def list_contacts(
        self,
        *,
        owner_user_id: str,
        correlation_id: str,
    ) -> list[UserContact]:
        """Lista los contactos de un usuario."""
        raise NotImplementedError("Subclasses must implement list_contacts.")

    @abstractmethod
    async def is_contact(
        self,
        *,
        owner_user_id: str,
        contact_user_id: str,
        correlation_id: str,
    ) -> bool:
        """Verifica si contact_user_id es contacto de owner_user_id."""
        raise NotImplementedError("Subclasses must implement is_contact.")

    @abstractmethod
    async def block_user(
        self,
        *,
        blocker_user_id: str,
        blocked_user_id: str,
        reason: str | None,
        correlation_id: str,
    ) -> UserBlock:
        """Registra un bloqueo entre usuarios."""
        raise NotImplementedError("Subclasses must implement block_user.")

    @abstractmethod
    async def unblock_user(
        self,
        *,
        blocker_user_id: str,
        blocked_user_id: str,
        correlation_id: str,
    ) -> bool:
        """Elimina un bloqueo existente."""
        raise NotImplementedError("Subclasses must implement unblock_user.")

    @abstractmethod
    async def is_blocked_between(
        self,
        *,
        user_a_id: str,
        user_b_id: str,
        correlation_id: str,
    ) -> bool:
        """Indica si existe un bloqueo en cualquiera de los dos sentidos."""
        raise NotImplementedError("Subclasses must implement is_blocked_between.")

    @abstractmethod
    async def list_blocked_user_ids(
        self,
        *,
        user_id: str,
        correlation_id: str,
    ) -> set[str]:
        """Retorna IDs de usuarios bloqueados por o que bloquean al usuario."""
        raise NotImplementedError("Subclasses must implement list_blocked_user_ids.")

    @abstractmethod
    async def health_check(self, *, correlation_id: str) -> bool:
        """Verifica disponibilidad de DATABASE_SERVICE_P1."""
        raise NotImplementedError("Subclasses must implement health_check.")
