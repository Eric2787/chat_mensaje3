"""Endpoints de perfiles de usuario con orden critico de rutas."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.dependencies import (
    CallerContext,
    get_current_principal,
    get_user_or_service_caller,
    get_user_service,
)
from app.application.commands.user_commands import (
    CreateUserCommand,
    UpdateMyProfileCommand,
    UpdateUserActivationCommand,
)
from app.application.queries.user_queries import (
    GetMyProfileQuery,
    GetUserProfileQuery,
    SearchUsersQuery,
)
from app.application.services.user_service import UserApplicationService
from app.schemas.user_schemas import (
    CreateUserRequest,
    UpdateActivationRequest,
    UpdateMyProfileRequest,
    UserProfileResponse,
    UserSearchResponse,
)
from app.security.jwt_verifier import AuthenticatedPrincipal

router = APIRouter(prefix="/api/v1/users", tags=["Users"])


@router.post("", response_model=UserProfileResponse, status_code=status.HTTP_201_CREATED)
async def create_user(
    payload: CreateUserRequest,
    request: Request,
    caller: CallerContext = Depends(get_user_or_service_caller),
    service: UserApplicationService = Depends(get_user_service),
) -> UserProfileResponse:
    """Crea un perfil de usuario sin almacenar credenciales ni emitir tokens."""
    return await service.create_user(
        CreateUserCommand(
            actor_id=caller.actor_id,
            actor_role=caller.role,
            is_internal_service=caller.is_internal_service,
            user_id=payload.user_id,
            username=payload.username,
            display_name=payload.display_name,
            email=str(payload.email),
            bio=payload.bio,
            privacy_searchable=payload.privacy_searchable,
            privacy_show_status=payload.privacy_show_status,
            source_ip=getattr(request.state, "source_ip", "unknown"),
            correlation_id=getattr(request.state, "correlation_id", "none"),
        )
    )


# ORDEN CRITICO: /me y /search DEBEN registrarse ANTES de /{user_id}
@router.get("/me", response_model=UserProfileResponse, status_code=status.HTTP_200_OK)
async def get_my_profile(
    request: Request,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: UserApplicationService = Depends(get_user_service),
) -> UserProfileResponse:
    """Obtiene el perfil del usuario autenticado."""
    return await service.get_my_profile(
        GetMyProfileQuery(
            user_id=principal.user_id,
            correlation_id=getattr(request.state, "correlation_id", "none"),
        )
    )


@router.patch("/me", response_model=UserProfileResponse, status_code=status.HTTP_200_OK)
async def update_my_profile(
    payload: UpdateMyProfileRequest,
    request: Request,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: UserApplicationService = Depends(get_user_service),
) -> UserProfileResponse:
    """Modifica exclusivamente el perfil propio y controles de privacidad."""
    return await service.update_my_profile(
        UpdateMyProfileCommand(
            user_id=principal.user_id,
            display_name=payload.display_name,
            bio=payload.bio,
            privacy_searchable=payload.privacy_searchable,
            privacy_show_status=payload.privacy_show_status,
            is_active=payload.is_active,
            source_ip=getattr(request.state, "source_ip", "unknown"),
            correlation_id=getattr(request.state, "correlation_id", "none"),
        )
    )


@router.get("/search", response_model=UserSearchResponse, status_code=status.HTTP_200_OK)
async def search_users(
    request: Request,
    q: str = Query(min_length=1, max_length=64),
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: UserApplicationService = Depends(get_user_service),
) -> UserSearchResponse:
    """Busca perfiles activos y buscables excluyendo relaciones bloqueadas."""
    items = await service.search_users(
        SearchUsersQuery(
            requester_id=principal.user_id,
            query=q,
            limit=limit,
            offset=offset,
            correlation_id=getattr(request.state, "correlation_id", "none"),
        )
    )
    return UserSearchResponse(items=items, count=len(items))


@router.get("/{user_id}", response_model=UserProfileResponse, status_code=status.HTTP_200_OK)
async def get_user_profile(
    user_id: str,
    request: Request,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: UserApplicationService = Depends(get_user_service),
) -> UserProfileResponse:
    """Obtiene perfil por ID aplicando privacidad, contactos y bloqueos."""
    return await service.get_user_profile(
        GetUserProfileQuery(
            requester_id=principal.user_id,
            requester_role=principal.role,
            target_user_id=user_id,
            source_ip=getattr(request.state, "source_ip", "unknown"),
            correlation_id=getattr(request.state, "correlation_id", "none"),
        )
    )


@router.patch(
    "/{user_id}/activation",
    response_model=UserProfileResponse,
    status_code=status.HTTP_200_OK,
)
async def update_user_activation(
    user_id: str,
    payload: UpdateActivationRequest,
    request: Request,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: UserApplicationService = Depends(get_user_service),
) -> UserProfileResponse:
    """Activa o desactiva una cuenta (ADMIN para terceros, self para propia)."""
    return await service.update_user_activation(
        UpdateUserActivationCommand(
            actor_id=principal.user_id,
            actor_role=principal.role,
            target_user_id=user_id,
            is_active=payload.is_active,
            source_ip=getattr(request.state, "source_ip", "unknown"),
            correlation_id=getattr(request.state, "correlation_id", "none"),
        )
    )
