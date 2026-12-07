"""Endpoints REST de autenticacion y gestion de sesiones."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status

from app.api.dependencies import (
    get_auth_service,
    get_current_claims,
    verify_internal_service_caller,
)
from app.application.commands.auth_commands import (
    ChangePasswordCommand,
    LoginCommand,
    LogoutAllCommand,
    LogoutCommand,
    RefreshTokenCommand,
    RegisterCommand,
)
from app.application.queries.introspect_query import IntrospectTokenQuery
from app.application.services.auth_service import AuthenticationService
from app.schemas.auth_schemas import (
    ChangePasswordRequest,
    IntrospectRequest,
    IntrospectResponse,
    LoginRequest,
    LogoutAllResponse,
    LogoutRequest,
    MessageResponse,
    RefreshRequest,
    RegisterRequest,
    RegisterResponse,
    TokenResponse,
)
from app.security.jwt_provider import AccessTokenClaims

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    payload: RegisterRequest,
    request: Request,
    service: AuthenticationService = Depends(get_auth_service),
) -> RegisterResponse:
    """Registra una cuenta nueva en el sistema."""
    user_id, username, role = await service.register(
        RegisterCommand(
            username=payload.username,
            display_name=payload.display_name,
            email=str(payload.email),
            password=payload.password,
            source_ip=getattr(request.state, "source_ip", "unknown"),
            correlation_id=getattr(request.state, "correlation_id", "none"),
        )
    )
    request.state.actor_id = user_id
    return RegisterResponse(user_id=user_id, username=username, role=role.value)


@router.post("/login", response_model=TokenResponse, status_code=status.HTTP_200_OK)
async def login(
    payload: LoginRequest,
    request: Request,
    service: AuthenticationService = Depends(get_auth_service),
) -> TokenResponse:
    """Autentica al usuario y emite access token RS256 + refresh token rotativo."""
    user_agent = request.headers.get("User-Agent", "unknown")
    pair = await service.login(
        LoginCommand(
            username=payload.username,
            password=payload.password,
            source_ip=getattr(request.state, "source_ip", "unknown"),
            user_agent=user_agent,
            correlation_id=getattr(request.state, "correlation_id", "none"),
        )
    )
    request.state.actor_id = pair.user_id
    return TokenResponse(
        access_token=pair.access_token,
        refresh_token=pair.refresh_token,
        token_type=pair.token_type,
        expires_in=pair.expires_in,
        session_id=pair.session_id,
        user_id=pair.user_id,
        role=pair.role.value,
    )


@router.post("/refresh", response_model=TokenResponse, status_code=status.HTTP_200_OK)
async def refresh_tokens(
    payload: RefreshRequest,
    request: Request,
    service: AuthenticationService = Depends(get_auth_service),
) -> TokenResponse:
    """Rota el refresh token actual y emite un nuevo par de tokens."""
    pair = await service.refresh(
        RefreshTokenCommand(
            refresh_token=payload.refresh_token,
            source_ip=getattr(request.state, "source_ip", "unknown"),
            correlation_id=getattr(request.state, "correlation_id", "none"),
        )
    )
    request.state.actor_id = pair.user_id
    return TokenResponse(
        access_token=pair.access_token,
        refresh_token=pair.refresh_token,
        token_type=pair.token_type,
        expires_in=pair.expires_in,
        session_id=pair.session_id,
        user_id=pair.user_id,
        role=pair.role.value,
    )


@router.post("/logout", response_model=MessageResponse, status_code=status.HTTP_200_OK)
async def logout(
    request: Request,
    payload: LogoutRequest | None = None,
    claims: AccessTokenClaims = Depends(get_current_claims),
    service: AuthenticationService = Depends(get_auth_service),
) -> MessageResponse:
    """Revoca la sesion actual del usuario autenticado."""
    await service.logout(
        LogoutCommand(
            user_id=claims.sub,
            session_id=claims.sid,
            refresh_token=payload.refresh_token if payload else None,
            source_ip=getattr(request.state, "source_ip", "unknown"),
            correlation_id=getattr(request.state, "correlation_id", "none"),
        )
    )
    return MessageResponse(message="Sesion cerrada correctamente.")


@router.post("/logout-all", response_model=LogoutAllResponse, status_code=status.HTTP_200_OK)
async def logout_all(
    request: Request,
    claims: AccessTokenClaims = Depends(get_current_claims),
    service: AuthenticationService = Depends(get_auth_service),
) -> LogoutAllResponse:
    """Revoca todas las sesiones activas del usuario autenticado."""
    revoked_count = await service.logout_all(
        LogoutAllCommand(
            user_id=claims.sub,
            source_ip=getattr(request.state, "source_ip", "unknown"),
            correlation_id=getattr(request.state, "correlation_id", "none"),
        )
    )
    return LogoutAllResponse(
        revoked_sessions=revoked_count,
        message="Todas las sesiones han sido revocadas.",
    )


@router.post("/change-password", response_model=MessageResponse, status_code=status.HTTP_200_OK)
async def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    claims: AccessTokenClaims = Depends(get_current_claims),
    service: AuthenticationService = Depends(get_auth_service),
) -> MessageResponse:
    """Actualiza la contrasena del usuario autenticado y revoca sesiones previas."""
    await service.change_password(
        ChangePasswordCommand(
            user_id=claims.sub,
            current_password=payload.current_password,
            new_password=payload.new_password,
            source_ip=getattr(request.state, "source_ip", "unknown"),
            correlation_id=getattr(request.state, "correlation_id", "none"),
        )
    )
    return MessageResponse(message="Contrasena actualizada correctamente.")


@router.post("/introspect", response_model=IntrospectResponse, status_code=status.HTTP_200_OK)
async def introspect(
    payload: IntrospectRequest,
    request: Request,
    _: None = Depends(verify_internal_service_caller),
    service: AuthenticationService = Depends(get_auth_service),
) -> IntrospectResponse:
    """Verifica firma RS256 y vigencia de sesion para microservicios autorizados."""
    return await service.introspect(
        IntrospectTokenQuery(
            token=payload.token,
            source_ip=getattr(request.state, "source_ip", "unknown"),
            correlation_id=getattr(request.state, "correlation_id", "none"),
        )
    )
