"""Implementacion de UserRepository delegada a DATABASE_SERVICE_P1 sobre HTTPX."""

from __future__ import annotations

from typing import Any

from app.domain.entities.user_entities import UserBlock, UserContact, UserProfile
from app.domain.exceptions.user_exceptions import (
    ContactAlreadyExistsError,
    UserAlreadyExistsError,
    UserDomainError,
    UserNotFoundError,
)
from app.domain.repositories.user_repository import UserRepository
from app.infrastructure.clients.database_client import DatabaseHttpClient
from app.utils.datetime_utils import parse_iso_utc


class HttpUserRepository(UserRepository):
    """Repositorio que comunica operaciones de perfiles, contactos y bloqueos via HTTPX."""

    def __init__(self, client: DatabaseHttpClient) -> None:
        self._client = client

    @staticmethod
    def _to_profile(data: dict[str, Any]) -> UserProfile:
        """Convierte JSON de DATABASE_SERVICE_P1 en UserProfile."""
        return UserProfile(
            user_id=str(data["user_id"]),
            username=str(data["username"]),
            display_name=str(data["display_name"]),
            email=str(data["email"]),
            bio=data.get("bio"),
            is_active=bool(data.get("is_active", True)),
            privacy_searchable=bool(data.get("privacy_searchable", True)),
            privacy_show_status=bool(data.get("privacy_show_status", True)),
            created_at_utc=parse_iso_utc(data["created_at_utc"]),
            updated_at_utc=parse_iso_utc(data["updated_at_utc"]),
        )

    @staticmethod
    def _to_contact(data: dict[str, Any]) -> UserContact:
        """Convierte JSON de contacto en UserContact."""
        return UserContact(
            owner_user_id=str(data["owner_user_id"]),
            contact_user_id=str(data["contact_user_id"]),
            alias_name=data.get("alias_name"),
            created_at_utc=parse_iso_utc(data["created_at_utc"]),
            contact_username=data.get("contact_username"),
            contact_display_name=data.get("contact_display_name"),
        )

    @staticmethod
    def _to_block(data: dict[str, Any]) -> UserBlock:
        """Convierte JSON de bloqueo en UserBlock."""
        return UserBlock(
            blocker_user_id=str(data["blocker_user_id"]),
            blocked_user_id=str(data["blocked_user_id"]),
            reason=data.get("reason"),
            created_at_utc=parse_iso_utc(data["created_at_utc"]),
        )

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
        """Crea un perfil en CHAT_USERS."""
        response = await self._client.request(
            "POST",
            "/internal/v1/db/users",
            correlation_id=correlation_id,
            json_body={
                "user_id": user_id,
                "username": username,
                "display_name": display_name,
                "email": email,
                "bio": bio,
                "privacy_searchable": privacy_searchable,
                "privacy_show_status": privacy_show_status,
            },
        )
        if response.status_code == 409:
            raise UserAlreadyExistsError("El usuario o correo electronico ya existe.")
        if response.status_code >= 400:
            raise UserDomainError(
                "No fue posible crear el perfil de usuario.",
                code="USER_CREATE_FAILED",
                status_code=response.status_code,
            )
        return self._to_profile(response.json())

    async def get_user_by_id(
        self,
        *,
        user_id: str,
        correlation_id: str,
    ) -> UserProfile | None:
        """Consulta perfil por user_id."""
        response = await self._client.request(
            "GET",
            f"/internal/v1/db/users/{user_id}",
            correlation_id=correlation_id,
        )
        if response.status_code == 404:
            return None
        if response.status_code >= 400:
            raise UserDomainError(
                "Error consultando el perfil de usuario.",
                code="USER_LOOKUP_FAILED",
                status_code=response.status_code,
            )
        return self._to_profile(response.json())

    async def update_user(
        self,
        *,
        user_id: str,
        fields: dict[str, object],
        correlation_id: str,
    ) -> UserProfile:
        """Actualiza campos del perfil de usuario."""
        response = await self._client.request(
            "PATCH",
            f"/internal/v1/db/users/{user_id}",
            correlation_id=correlation_id,
            json_body=fields,
        )
        if response.status_code == 404:
            raise UserNotFoundError("Usuario no encontrado.")
        if response.status_code >= 400:
            raise UserDomainError(
                "No se pudo actualizar el perfil.",
                code="USER_UPDATE_FAILED",
                status_code=response.status_code,
            )
        return self._to_profile(response.json())

    async def search_users(
        self,
        *,
        query: str,
        limit: int,
        offset: int,
        correlation_id: str,
    ) -> list[UserProfile]:
        """Busca usuarios activos y buscables."""
        response = await self._client.request(
            "GET",
            "/internal/v1/db/users/search",
            correlation_id=correlation_id,
            params={"q": query, "limit": limit, "offset": offset},
        )
        if response.status_code >= 400:
            raise UserDomainError(
                "Error ejecutando busqueda de usuarios.",
                code="USER_SEARCH_FAILED",
                status_code=response.status_code,
            )
        payload = response.json()
        items = payload if isinstance(payload, list) else payload.get("items", [])
        return [self._to_profile(item) for item in items]

    async def add_contact(
        self,
        *,
        owner_user_id: str,
        contact_user_id: str,
        alias_name: str | None,
        correlation_id: str,
    ) -> UserContact:
        """Agrega un contacto al usuario."""
        response = await self._client.request(
            "POST",
            "/internal/v1/db/contacts",
            correlation_id=correlation_id,
            json_body={
                "owner_user_id": owner_user_id,
                "contact_user_id": contact_user_id,
                "alias_name": alias_name,
            },
        )
        if response.status_code == 409:
            raise ContactAlreadyExistsError("El usuario ya se encuentra en sus contactos.")
        if response.status_code == 404:
            raise UserNotFoundError("El usuario de contacto no existe.")
        if response.status_code >= 400:
            raise UserDomainError(
                "No se pudo agregar el contacto.",
                code="CONTACT_ADD_FAILED",
                status_code=response.status_code,
            )
        return self._to_contact(response.json())

    async def remove_contact(
        self,
        *,
        owner_user_id: str,
        contact_user_id: str,
        correlation_id: str,
    ) -> bool:
        """Elimina un contacto del usuario."""
        response = await self._client.request(
            "DELETE",
            f"/internal/v1/db/contacts/{owner_user_id}/{contact_user_id}",
            correlation_id=correlation_id,
        )
        if response.status_code == 404:
            return False
        if response.status_code >= 400:
            raise UserDomainError(
                "No se pudo eliminar el contacto.",
                code="CONTACT_DELETE_FAILED",
                status_code=response.status_code,
            )
        return True

    async def list_contacts(
        self,
        *,
        owner_user_id: str,
        correlation_id: str,
    ) -> list[UserContact]:
        """Lista contactos del usuario."""
        response = await self._client.request(
            "GET",
            f"/internal/v1/db/contacts/{owner_user_id}",
            correlation_id=correlation_id,
        )
        if response.status_code >= 400:
            raise UserDomainError(
                "Error listando contactos.",
                code="CONTACT_LIST_FAILED",
                status_code=response.status_code,
            )
        payload = response.json()
        items = payload if isinstance(payload, list) else payload.get("items", [])
        return [self._to_contact(item) for item in items]

    async def is_contact(
        self,
        *,
        owner_user_id: str,
        contact_user_id: str,
        correlation_id: str,
    ) -> bool:
        """Verifica si contact_user_id pertenece a los contactos de owner_user_id."""
        contacts = await self.list_contacts(
            owner_user_id=owner_user_id,
            correlation_id=correlation_id,
        )
        return any(item.contact_user_id == contact_user_id for item in contacts)

    async def block_user(
        self,
        *,
        blocker_user_id: str,
        blocked_user_id: str,
        reason: str | None,
        correlation_id: str,
    ) -> UserBlock:
        """Registra bloqueo hacia otro usuario."""
        response = await self._client.request(
            "POST",
            "/internal/v1/db/blocks",
            correlation_id=correlation_id,
            json_body={
                "blocker_user_id": blocker_user_id,
                "blocked_user_id": blocked_user_id,
                "reason": reason,
            },
        )
        if response.status_code == 404:
            raise UserNotFoundError("El usuario a bloquear no existe.")
        if response.status_code >= 400:
            raise UserDomainError(
                "No se pudo registrar el bloqueo.",
                code="BLOCK_USER_FAILED",
                status_code=response.status_code,
            )
        return self._to_block(response.json())

    async def unblock_user(
        self,
        *,
        blocker_user_id: str,
        blocked_user_id: str,
        correlation_id: str,
    ) -> bool:
        """Elimina bloqueo hacia otro usuario."""
        response = await self._client.request(
            "DELETE",
            f"/internal/v1/db/blocks/{blocker_user_id}/{blocked_user_id}",
            correlation_id=correlation_id,
        )
        if response.status_code == 404:
            return False
        if response.status_code >= 400:
            raise UserDomainError(
                "No se pudo eliminar el bloqueo.",
                code="UNBLOCK_USER_FAILED",
                status_code=response.status_code,
            )
        return True

    async def is_blocked_between(
        self,
        *,
        user_a_id: str,
        user_b_id: str,
        correlation_id: str,
    ) -> bool:
        """Comprueba si existe bloqueo en cualquier sentido entre dos usuarios."""
        response = await self._client.request(
            "GET",
            f"/internal/v1/db/blocks/check/{user_a_id}/{user_b_id}",
            correlation_id=correlation_id,
        )
        if response.status_code >= 400:
            raise UserDomainError(
                "Error verificando estado de bloqueo.",
                code="BLOCK_CHECK_FAILED",
                status_code=response.status_code,
            )
        payload = response.json()
        return bool(payload.get("is_blocked", payload.get("blocked", False)))

    async def list_blocked_user_ids(
        self,
        *,
        user_id: str,
        correlation_id: str,
    ) -> set[str]:
        """Obtiene conjunto de IDs bloqueados por el usuario."""
        response = await self._client.request(
            "GET",
            f"/internal/v1/db/blocks/{user_id}",
            correlation_id=correlation_id,
        )
        if response.status_code >= 400:
            raise UserDomainError(
                "Error consultando usuarios bloqueados.",
                code="BLOCK_LIST_FAILED",
                status_code=response.status_code,
            )
        payload = response.json()
        if isinstance(payload, list):
            return {
                str(item["blocked_user_id"])
                for item in payload
                if isinstance(item, dict) and item.get("blocked_user_id")
            }
        return {str(uid) for uid in payload.get("user_ids", [])}

    async def health_check(self, *, correlation_id: str) -> bool:
        """Consulta disponibilidad de DATABASE_SERVICE_P1."""
        try:
            response = await self._client.request(
                "GET",
                "/health/ready",
                correlation_id=correlation_id,
            )
            return response.status_code == 200
        except Exception:
            return False
