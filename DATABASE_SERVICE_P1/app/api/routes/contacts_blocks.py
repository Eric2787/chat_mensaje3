"""Rutas de dominio para contactos y bloqueos (/internal/v1/db/contacts, /blocks)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.dependencies import get_database_service
from app.application.services.database_service import DatabaseApplicationService
from app.schemas.db_schemas import (
    BlockCheckResponse,
    BlockCreateRequest,
    BlockResponse,
    ContactCreateRequest,
    ContactResponse,
    OperationCountResponse,
)
from app.security.service_auth import ServiceIdentity, require_service_auth

router = APIRouter(prefix="/internal/v1/db", tags=["contacts_blocks"])


@router.post("/contacts", response_model=ContactResponse, status_code=201)
async def add_contact(
    payload: ContactCreateRequest,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> ContactResponse:
    """Agrega un contacto para un usuario."""
    entity = service.add_contact(
        payload.owner_user_id, payload.contact_user_id, payload.alias_name
    )
    return ContactResponse.model_validate(entity)


@router.delete(
    "/contacts/{owner_user_id}/{contact_user_id}",
    response_model=OperationCountResponse,
)
async def remove_contact(
    owner_user_id: str,
    contact_user_id: str,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> OperationCountResponse:
    """Elimina un contacto."""
    service.remove_contact(owner_user_id, contact_user_id)
    return OperationCountResponse(affected_count=1)


@router.get("/contacts/{owner_user_id}", response_model=list[ContactResponse])
async def list_contacts(
    owner_user_id: str,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> list[ContactResponse]:
    """Lista contactos de un usuario."""
    items = service.list_contacts(owner_user_id)
    return [ContactResponse.model_validate(item) for item in items]


@router.post("/blocks", response_model=BlockResponse, status_code=201)
async def add_block(
    payload: BlockCreateRequest,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> BlockResponse:
    """Registra bloqueo de usuario."""
    entity = service.add_block(
        payload.blocker_user_id, payload.blocked_user_id, payload.reason
    )
    return BlockResponse.model_validate(entity)


@router.delete(
    "/blocks/{blocker_user_id}/{blocked_user_id}",
    response_model=OperationCountResponse,
)
async def remove_block(
    blocker_user_id: str,
    blocked_user_id: str,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> OperationCountResponse:
    """Elimina bloqueo entre usuarios."""
    service.remove_block(blocker_user_id, blocked_user_id)
    return OperationCountResponse(affected_count=1)


@router.get("/blocks/check/{user_a}/{user_b}", response_model=BlockCheckResponse)
async def check_block(
    user_a: str,
    user_b: str,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> BlockCheckResponse:
    """Verifica bloqueo bidireccional entre dos usuarios."""
    result = service.check_block(user_a, user_b)
    return BlockCheckResponse(**result)


@router.get("/blocks/{blocker_user_id}", response_model=list[BlockResponse])
async def list_blocks(
    blocker_user_id: str,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> list[BlockResponse]:
    """Lista usuarios bloqueados por blocker_user_id."""
    items = service.list_blocks(blocker_user_id)
    return [BlockResponse.model_validate(item) for item in items]
