"""Rutas de dominio para usuarios (/internal/v1/db/users)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import get_database_service
from app.application.commands.db_commands import CreateUserCommand
from app.application.queries.db_queries import SearchUsersQuery
from app.application.services.database_service import DatabaseApplicationService
from app.schemas.db_schemas import UserCreateRequest, UserResponse, UserUpdateRequest
from app.security.service_auth import ServiceIdentity, require_service_auth

router = APIRouter(prefix="/internal/v1/db/users", tags=["users"])


@router.post("", response_model=UserResponse, status_code=201)
async def create_user(
    payload: UserCreateRequest,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> UserResponse:
    """Crea un perfil de usuario en CHAT_USERS."""
    entity = service.create_user(
        CreateUserCommand(
            user_id=payload.user_id or str(uuid.uuid4()),
            username=payload.username,
            display_name=payload.display_name,
            email=payload.email,
            bio=payload.bio,
            privacy_searchable=payload.privacy_searchable,
            privacy_show_status=payload.privacy_show_status,
        )
    )
    return UserResponse.model_validate(entity)


@router.get("/search", response_model=list[UserResponse])
async def search_users(
    q: str = Query(default="", max_length=64),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> list[UserResponse]:
    """Busca usuarios buscables y activos por username o display_name."""
    users = service.search_users(SearchUsersQuery(query=q, limit=limit, offset=offset))
    return [UserResponse.model_validate(item) for item in users]


@router.get("/by-username/{username}", response_model=UserResponse)
async def get_user_by_username(
    username: str,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> UserResponse:
    """Obtiene un usuario por su username exacto."""
    entity = service.get_user_by_username(username)
    return UserResponse.model_validate(entity)


@router.get("/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: str,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> UserResponse:
    """Obtiene un usuario por USER_ID."""
    entity = service.get_user(user_id)
    return UserResponse.model_validate(entity)


@router.patch("/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: str,
    payload: UserUpdateRequest,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> UserResponse:
    """Actualiza campos editables de perfil y privacidad."""
    entity = service.update_user(
        user_id,
        display_name=payload.display_name,
        bio=payload.bio,
        is_active=payload.is_active,
        privacy_searchable=payload.privacy_searchable,
        privacy_show_status=payload.privacy_show_status,
    )
    return UserResponse.model_validate(entity)
