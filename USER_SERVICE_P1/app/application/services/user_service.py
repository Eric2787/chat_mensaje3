"""Servicio de aplicacion para perfiles, privacidad, contactos y bloqueos."""

from __future__ import annotations

from uuid import uuid4

from app.application.commands.user_commands import (
    AddContactCommand,
    BlockUserCommand,
    CreateUserCommand,
    RemoveContactCommand,
    UnblockUserCommand,
    UpdateMyProfileCommand,
    UpdateUserActivationCommand,
)
from app.application.queries.user_queries import (
    GetMyProfileQuery,
    GetUserProfileQuery,
    ListContactsQuery,
    SearchUsersQuery,
)
from app.domain.entities.user_entities import UserBlock, UserContact, UserProfile
from app.domain.exceptions.user_exceptions import (
    ForbiddenAccessError,
    ProfileNotSearchableError,
    SelfOperationNotAllowedError,
    UserBlockedError,
    UserDomainError,
    UserNotFoundError,
)
from app.domain.repositories.user_repository import UserRepository
from app.domain.value_objects.role import Role
from app.infrastructure.clients.audit_client import AuditEventPayload, AuditServiceClient
from app.schemas.user_schemas import (
    UserProfileResponse,
    UserPublicSummaryResponse,
)
from app.utils.metrics import USER_OPERATIONS_TOTAL


class UserApplicationService:
    """Implementa reglas de negocio, privacidad y anti-IDOR de USER_SERVICE_P1."""

    def __init__(
        self,
        *,
        repository: UserRepository,
        audit_client: AuditServiceClient,
        search_max_limit: int = 50,
    ) -> None:
        self._repository = repository
        self._audit_client = audit_client
        self._search_max_limit = search_max_limit

    @staticmethod
    def to_profile_response(
        profile: UserProfile,
        *,
        include_private_fields: bool,
        show_status: bool,
    ) -> UserProfileResponse:
        """Proyecta UserProfile aplicando filtros de privacidad."""
        return UserProfileResponse(
            user_id=profile.user_id,
            username=profile.username,
            display_name=profile.display_name,
            email=profile.email if include_private_fields else None,
            bio=profile.bio,
            is_active=profile.is_active if (include_private_fields or show_status) else None,
            privacy_searchable=profile.privacy_searchable,
            privacy_show_status=profile.privacy_show_status,
            created_at_utc=profile.created_at_utc,
            updated_at_utc=profile.updated_at_utc,
        )

    async def create_user(self, command: CreateUserCommand) -> UserProfileResponse:
        """Crea un perfil de usuario validando autorizacion y reglas anti-IDOR."""
        if command.is_internal_service or command.actor_role == Role.ADMIN:
            target_user_id = command.user_id or str(uuid4())
        else:
            target_user_id = command.user_id or command.actor_id
            if target_user_id != command.actor_id:
                await self._audit_client.emit_event(
                    AuditEventPayload(
                        actor_id=command.actor_id,
                        actor_type="USER",
                        action="USER_CREATE_IDOR_DENIED",
                        resource_type="CHAT_USERS",
                        resource_id=target_user_id,
                        source_ip=command.source_ip,
                        result="DENIED",
                        correlation_id=command.correlation_id,
                    )
                )
                raise ForbiddenAccessError(
                    "No tiene permisos para crear perfiles a nombre de otro usuario."
                )

        profile = await self._repository.create_user(
            user_id=target_user_id,
            username=command.username,
            display_name=command.display_name,
            email=command.email,
            bio=command.bio,
            privacy_searchable=command.privacy_searchable,
            privacy_show_status=command.privacy_show_status,
            correlation_id=command.correlation_id,
        )
        USER_OPERATIONS_TOTAL.labels(operation="create_user", result="success").inc()
        await self._audit_client.emit_event(
            AuditEventPayload(
                actor_id=command.actor_id,
                actor_type="SERVICE" if command.is_internal_service else "USER",
                action="USER_PROFILE_CREATED",
                resource_type="CHAT_USERS",
                resource_id=profile.user_id,
                source_ip=command.source_ip,
                result="SUCCESS",
                correlation_id=command.correlation_id,
                metadata={"username": profile.username},
            )
        )
        return self.to_profile_response(profile, include_private_fields=True, show_status=True)

    async def get_my_profile(self, query: GetMyProfileQuery) -> UserProfileResponse:
        """Obtiene el perfil completo del usuario autenticado."""
        profile = await self._repository.get_user_by_id(
            user_id=query.user_id,
            correlation_id=query.correlation_id,
        )
        if profile is None:
            raise UserNotFoundError("Perfil de usuario no encontrado.")
        return self.to_profile_response(profile, include_private_fields=True, show_status=True)

    async def update_my_profile(self, command: UpdateMyProfileCommand) -> UserProfileResponse:
        """Actualiza exclusivamente el perfil propio del usuario autenticado."""
        updates: dict[str, object] = {}
        if command.display_name is not None:
            updates["display_name"] = command.display_name
        if command.bio is not None:
            updates["bio"] = command.bio
        if command.privacy_searchable is not None:
            updates["privacy_searchable"] = command.privacy_searchable
        if command.privacy_show_status is not None:
            updates["privacy_show_status"] = command.privacy_show_status
        if command.is_active is not None:
            updates["is_active"] = command.is_active

        if not updates:
            raise UserDomainError(
                "Debe proporcionar al menos un campo para actualizar.",
                code="EMPTY_UPDATE",
                status_code=400,
            )

        updated = await self._repository.update_user(
            user_id=command.user_id,
            fields=updates,
            correlation_id=command.correlation_id,
        )
        USER_OPERATIONS_TOTAL.labels(operation="update_me", result="success").inc()
        await self._audit_client.emit_event(
            AuditEventPayload(
                actor_id=command.user_id,
                actor_type="USER",
                action="USER_PROFILE_UPDATED",
                resource_type="CHAT_USERS",
                resource_id=command.user_id,
                source_ip=command.source_ip,
                result="SUCCESS",
                correlation_id=command.correlation_id,
                metadata={"updated_fields": sorted(updates.keys())},
            )
        )
        return self.to_profile_response(updated, include_private_fields=True, show_status=True)

    async def update_user_activation(
        self,
        command: UpdateUserActivationCommand,
    ) -> UserProfileResponse:
        """Activa o desactiva una cuenta (ADMIN para terceros, usuario para su propia cuenta)."""
        is_self = command.actor_id == command.target_user_id
        if not is_self and command.actor_role != Role.ADMIN:
            await self._audit_client.emit_event(
                AuditEventPayload(
                    actor_id=command.actor_id,
                    actor_type="USER",
                    action="USER_ACTIVATION_DENIED",
                    resource_type="CHAT_USERS",
                    resource_id=command.target_user_id,
                    source_ip=command.source_ip,
                    result="DENIED",
                    correlation_id=command.correlation_id,
                )
            )
            raise ForbiddenAccessError(
                "Solo ADMIN puede activar o desactivar cuentas de otros usuarios."
            )

        updated = await self._repository.update_user(
            user_id=command.target_user_id,
            fields={"is_active": command.is_active},
            correlation_id=command.correlation_id,
        )
        action = "USER_ACCOUNT_ACTIVATED" if command.is_active else "USER_ACCOUNT_DEACTIVATED"
        USER_OPERATIONS_TOTAL.labels(operation="activation", result="success").inc()
        await self._audit_client.emit_event(
            AuditEventPayload(
                actor_id=command.actor_id,
                actor_type="USER",
                action=action,
                resource_type="CHAT_USERS",
                resource_id=command.target_user_id,
                source_ip=command.source_ip,
                result="SUCCESS",
                correlation_id=command.correlation_id,
            )
        )
        return self.to_profile_response(updated, include_private_fields=True, show_status=True)

    async def search_users(self, query: SearchUsersQuery) -> list[UserPublicSummaryResponse]:
        """Busca perfiles activos y buscables excluyendo usuarios con bloqueo."""
        bounded_limit = min(max(1, query.limit), self._search_max_limit)
        candidates = await self._repository.search_users(
            query=query.query,
            limit=bounded_limit,
            offset=max(0, query.offset),
            correlation_id=query.correlation_id,
        )
        blocked_ids = await self._repository.list_blocked_user_ids(
            user_id=query.requester_id,
            correlation_id=query.correlation_id,
        )

        results: list[UserPublicSummaryResponse] = []
        for profile in candidates:
            if not profile.is_active or not profile.privacy_searchable:
                continue
            if profile.user_id in blocked_ids:
                continue
            results.append(
                UserPublicSummaryResponse(
                    user_id=profile.user_id,
                    username=profile.username,
                    display_name=profile.display_name,
                    bio=profile.bio,
                    is_active=profile.is_active if profile.privacy_show_status else None,
                )
            )
        USER_OPERATIONS_TOTAL.labels(operation="search", result="success").inc()
        return results

    async def get_user_profile(self, query: GetUserProfileQuery) -> UserProfileResponse:
        """Consulta el perfil de un usuario respetando bloqueos, privacidad y rol."""
        target = await self._repository.get_user_by_id(
            user_id=query.target_user_id,
            correlation_id=query.correlation_id,
        )
        if target is None:
            raise UserNotFoundError("Usuario no encontrado.")

        is_privileged = (
            query.requester_id == query.target_user_id
            or query.requester_role in {Role.ADMIN, Role.AUDITOR}
        )
        if is_privileged:
            return self.to_profile_response(target, include_private_fields=True, show_status=True)

        blocked = await self._repository.is_blocked_between(
            user_a_id=query.requester_id,
            user_b_id=query.target_user_id,
            correlation_id=query.correlation_id,
        )
        if blocked:
            await self._audit_client.emit_event(
                AuditEventPayload(
                    actor_id=query.requester_id,
                    actor_type="USER",
                    action="USER_PROFILE_ACCESS_DENIED",
                    resource_type="CHAT_USERS",
                    resource_id=query.target_user_id,
                    source_ip=query.source_ip,
                    result="DENIED",
                    correlation_id=query.correlation_id,
                    metadata={"reason": "BLOCKED"},
                )
            )
            raise UserBlockedError("No es posible acceder al perfil de este usuario.")

        if not target.is_active:
            raise UserNotFoundError("Usuario no encontrado.")

        if not target.privacy_searchable:
            is_target_contact = await self._repository.is_contact(
                owner_user_id=target.user_id,
                contact_user_id=query.requester_id,
                correlation_id=query.correlation_id,
            )
            if not is_target_contact:
                await self._audit_client.emit_event(
                    AuditEventPayload(
                        actor_id=query.requester_id,
                        actor_type="USER",
                        action="USER_PROFILE_ACCESS_DENIED",
                        resource_type="CHAT_USERS",
                        resource_id=query.target_user_id,
                        source_ip=query.source_ip,
                        result="DENIED",
                        correlation_id=query.correlation_id,
                        metadata={"reason": "PRIVACY_NOT_SEARCHABLE"},
                    )
                )
                raise ProfileNotSearchableError(
                    "El usuario ha restringido la visibilidad de su perfil."
                )

        return self.to_profile_response(
            target,
            include_private_fields=False,
            show_status=target.privacy_show_status,
        )

    async def add_contact(self, command: AddContactCommand) -> UserContact:
        """Agrega un contacto propio verificando existencia y ausencia de bloqueos."""
        if command.owner_user_id == command.contact_user_id:
            raise SelfOperationNotAllowedError("No puede agregarse a si mismo como contacto.")

        target = await self._repository.get_user_by_id(
            user_id=command.contact_user_id,
            correlation_id=command.correlation_id,
        )
        if target is None or not target.is_active:
            raise UserNotFoundError("El usuario indicado no existe o esta inactivo.")

        if await self._repository.is_blocked_between(
            user_a_id=command.owner_user_id,
            user_b_id=command.contact_user_id,
            correlation_id=command.correlation_id,
        ):
            raise UserBlockedError("No puede agregar como contacto a un usuario bloqueado.")

        contact = await self._repository.add_contact(
            owner_user_id=command.owner_user_id,
            contact_user_id=command.contact_user_id,
            alias_name=command.alias_name,
            correlation_id=command.correlation_id,
        )
        USER_OPERATIONS_TOTAL.labels(operation="add_contact", result="success").inc()
        await self._audit_client.emit_event(
            AuditEventPayload(
                actor_id=command.owner_user_id,
                actor_type="USER",
                action="USER_CONTACT_ADDED",
                resource_type="USER_CONTACTS",
                resource_id=command.contact_user_id,
                source_ip=command.source_ip,
                result="SUCCESS",
                correlation_id=command.correlation_id,
            )
        )
        return contact

    async def remove_contact(self, command: RemoveContactCommand) -> None:
        """Elimina un contacto propio del usuario autenticado."""
        removed = await self._repository.remove_contact(
            owner_user_id=command.owner_user_id,
            contact_user_id=command.contact_user_id,
            correlation_id=command.correlation_id,
        )
        if not removed:
            raise UserNotFoundError("Contacto no encontrado.")
        USER_OPERATIONS_TOTAL.labels(operation="remove_contact", result="success").inc()
        await self._audit_client.emit_event(
            AuditEventPayload(
                actor_id=command.owner_user_id,
                actor_type="USER",
                action="USER_CONTACT_REMOVED",
                resource_type="USER_CONTACTS",
                resource_id=command.contact_user_id,
                source_ip=command.source_ip,
                result="SUCCESS",
                correlation_id=command.correlation_id,
            )
        )

    async def list_contacts(self, query: ListContactsQuery) -> list[UserContact]:
        """Lista exclusivamente los contactos del usuario autenticado."""
        contacts = await self._repository.list_contacts(
            owner_user_id=query.owner_user_id,
            correlation_id=query.correlation_id,
        )
        for contact in contacts:
            if not contact.contact_username or not contact.contact_display_name:
                profile = await self._repository.get_user_by_id(
                    user_id=contact.contact_user_id,
                    correlation_id=query.correlation_id,
                )
                if profile is not None:
                    contact.contact_username = profile.username
                    contact.contact_display_name = profile.display_name
        return contacts

    async def block_user(self, command: BlockUserCommand) -> UserBlock:
        """Bloquea a otro usuario y limpia relacion de contacto previa del bloqueador."""
        if command.blocker_user_id == command.blocked_user_id:
            raise SelfOperationNotAllowedError("No puede bloquearse a si mismo.")

        target = await self._repository.get_user_by_id(
            user_id=command.blocked_user_id,
            correlation_id=command.correlation_id,
        )
        if target is None:
            raise UserNotFoundError("El usuario a bloquear no existe.")

        block = await self._repository.block_user(
            blocker_user_id=command.blocker_user_id,
            blocked_user_id=command.blocked_user_id,
            reason=command.reason,
            correlation_id=command.correlation_id,
        )
        await self._repository.remove_contact(
            owner_user_id=command.blocker_user_id,
            contact_user_id=command.blocked_user_id,
            correlation_id=command.correlation_id,
        )
        USER_OPERATIONS_TOTAL.labels(operation="block_user", result="success").inc()
        await self._audit_client.emit_event(
            AuditEventPayload(
                actor_id=command.blocker_user_id,
                actor_type="USER",
                action="USER_BLOCKED",
                resource_type="USER_BLOCKS",
                resource_id=command.blocked_user_id,
                source_ip=command.source_ip,
                result="SUCCESS",
                correlation_id=command.correlation_id,
            )
        )
        return block

    async def unblock_user(self, command: UnblockUserCommand) -> None:
        """Elimina un bloqueo propiedad del usuario autenticado."""
        removed = await self._repository.unblock_user(
            blocker_user_id=command.blocker_user_id,
            blocked_user_id=command.blocked_user_id,
            correlation_id=command.correlation_id,
        )
        if not removed:
            raise UserNotFoundError("El bloqueo indicado no existe.")
        USER_OPERATIONS_TOTAL.labels(operation="unblock_user", result="success").inc()
        await self._audit_client.emit_event(
            AuditEventPayload(
                actor_id=command.blocker_user_id,
                actor_type="USER",
                action="USER_UNBLOCKED",
                resource_type="USER_BLOCKS",
                resource_id=command.blocked_user_id,
                source_ip=command.source_ip,
                result="SUCCESS",
                correlation_id=command.correlation_id,
            )
        )

    async def list_blocked_users(
        self,
        *,
        blocker_user_id: str,
        correlation_id: str,
    ) -> list[dict[str, str]]:
        """Lista usuarios bloqueados por el usuario autenticado."""
        blocked_ids = await self._repository.list_blocked_user_ids(
            user_id=blocker_user_id,
            correlation_id=correlation_id,
        )
        items: list[dict[str, str]] = []
        for uid in sorted(blocked_ids):
            profile = await self._repository.get_user_by_id(
                user_id=uid,
                correlation_id=correlation_id,
            )
            items.append(
                {
                    "user_id": uid,
                    "username": profile.username if profile is not None else uid,
                    "display_name": profile.display_name if profile is not None else uid,
                }
            )
        return items
