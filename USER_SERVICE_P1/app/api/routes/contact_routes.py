"""Endpoints de gestion de contactos y bloqueos propios."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status

from app.api.dependencies import get_current_principal, get_user_service
from app.application.commands.user_commands import (
    AddContactCommand,
    BlockUserCommand,
    RemoveContactCommand,
    UnblockUserCommand,
)
from app.application.queries.user_queries import ListContactsQuery
from app.application.services.user_service import UserApplicationService
from app.schemas.user_schemas import (
    AddContactRequest,
    BlockResponse,
    BlockUserRequest,
    ContactListResponse,
    ContactResponse,
    MessageResponse,
)
from app.security.jwt_verifier import AuthenticatedPrincipal

contacts_router = APIRouter(prefix="/api/v1/contacts", tags=["Contacts"])
blocks_router = APIRouter(prefix="/api/v1/blocked-users", tags=["Blocked Users"])


@contacts_router.post(
    "/{user_id}",
    response_model=ContactResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_contact(
    user_id: str,
    request: Request,
    payload: AddContactRequest | None = None,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: UserApplicationService = Depends(get_user_service),
) -> ContactResponse:
    """Agrega un usuario a la lista de contactos del usuario autenticado."""
    contact = await service.add_contact(
        AddContactCommand(
            owner_user_id=principal.user_id,
            contact_user_id=user_id,
            alias_name=payload.alias_name if payload else None,
            source_ip=getattr(request.state, "source_ip", "unknown"),
            correlation_id=getattr(request.state, "correlation_id", "none"),
        )
    )
    return ContactResponse(
        owner_user_id=contact.owner_user_id,
        contact_user_id=contact.contact_user_id,
        alias_name=contact.alias_name,
        contact_username=contact.contact_username,
        contact_display_name=contact.contact_display_name,
        created_at_utc=contact.created_at_utc,
    )


@contacts_router.delete(
    "/{user_id}",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
)
async def remove_contact(
    user_id: str,
    request: Request,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: UserApplicationService = Depends(get_user_service),
) -> MessageResponse:
    """Elimina un usuario de la lista de contactos del usuario autenticado."""
    await service.remove_contact(
        RemoveContactCommand(
            owner_user_id=principal.user_id,
            contact_user_id=user_id,
            source_ip=getattr(request.state, "source_ip", "unknown"),
            correlation_id=getattr(request.state, "correlation_id", "none"),
        )
    )
    return MessageResponse(message="Contacto eliminado correctamente.")


@contacts_router.get(
    "",
    response_model=ContactListResponse,
    status_code=status.HTTP_200_OK,
)
async def list_contacts(
    request: Request,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: UserApplicationService = Depends(get_user_service),
) -> ContactListResponse:
    """Lista los contactos propios del usuario autenticado."""
    contacts = await service.list_contacts(
        ListContactsQuery(
            owner_user_id=principal.user_id,
            correlation_id=getattr(request.state, "correlation_id", "none"),
        )
    )
    items = [
        ContactResponse(
            owner_user_id=c.owner_user_id,
            contact_user_id=c.contact_user_id,
            alias_name=c.alias_name,
            contact_username=c.contact_username,
            contact_display_name=c.contact_display_name,
            created_at_utc=c.created_at_utc,
        )
        for c in contacts
    ]
    return ContactListResponse(items=items, count=len(items))


@blocks_router.post(
    "/{user_id}",
    response_model=BlockResponse,
    status_code=status.HTTP_201_CREATED,
)
async def block_user(
    user_id: str,
    request: Request,
    payload: BlockUserRequest | None = None,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: UserApplicationService = Depends(get_user_service),
) -> BlockResponse:
    """Bloquea a otro usuario para impedir interaccion y visibilidad."""
    block = await service.block_user(
        BlockUserCommand(
            blocker_user_id=principal.user_id,
            blocked_user_id=user_id,
            reason=payload.reason if payload else None,
            source_ip=getattr(request.state, "source_ip", "unknown"),
            correlation_id=getattr(request.state, "correlation_id", "none"),
        )
    )
    return BlockResponse(
        blocker_user_id=block.blocker_user_id,
        blocked_user_id=block.blocked_user_id,
        reason=block.reason,
        created_at_utc=block.created_at_utc,
    )


@blocks_router.get(
    "",
    status_code=status.HTTP_200_OK,
)
async def list_blocked_users(
    request: Request,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: UserApplicationService = Depends(get_user_service),
) -> dict[str, object]:
    """Lista los usuarios bloqueados por el usuario autenticado."""
    items = await service.list_blocked_users(
        blocker_user_id=principal.user_id,
        correlation_id=getattr(request.state, "correlation_id", "none"),
    )
    return {"items": items, "count": len(items)}


@blocks_router.delete(
    "/{user_id}",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
)
async def unblock_user(
    user_id: str,
    request: Request,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: UserApplicationService = Depends(get_user_service),
) -> MessageResponse:
    """Elimina un bloqueo propio hacia otro usuario."""
    await service.unblock_user(
        UnblockUserCommand(
            blocker_user_id=principal.user_id,
            blocked_user_id=user_id,
            source_ip=getattr(request.state, "source_ip", "unknown"),
            correlation_id=getattr(request.state, "correlation_id", "none"),
        )
    )
    return MessageResponse(message="Usuario desbloqueado correctamente.")
