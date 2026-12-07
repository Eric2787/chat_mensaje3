"""Rutas HTTP del API Gateway hacia microservicios backend internos."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response

from app.routers.dependencies import (
    require_auditor_or_admin,
    require_authenticated_principal,
)
from app.security.jwt_validator import AuthenticatedPrincipal

router = APIRouter(prefix="/api/v1")

_HTTP_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
_PUBLIC_AUTH_SUBPATHS: frozenset[str] = frozenset({"register", "login", "refresh"})


@router.api_route("/auth/{subpath:path}", methods=_HTTP_METHODS)
async def proxy_auth_routes(request: Request, subpath: str) -> Response:
    """Enruta /api/v1/auth/* a AUTHENTICATION_SERVICE_P1 (publico solo register/login/refresh)."""
    normalized = subpath.strip("/").lower()
    if normalized in _PUBLIC_AUTH_SUBPATHS and request.method == "POST":
        actor_id = "anonymous"
        actor_role = "PUBLIC"
    else:
        principal = await require_authenticated_principal(request)
        actor_id = principal.actor_id
        actor_role = principal.role

    proxy = request.app.state.backend_proxy
    return await proxy.forward_request(
        request=request,
        target_service="AUTHENTICATION_SERVICE_P1",
        target_path=f"/api/v1/auth/{subpath}",
        actor_id=actor_id,
        actor_role=actor_role,
    )


@router.api_route("/users/{subpath:path}", methods=_HTTP_METHODS)
async def proxy_users_routes(
    request: Request,
    subpath: str,
    principal: AuthenticatedPrincipal = Depends(require_authenticated_principal),
) -> Response:
    """Enruta /api/v1/users/* a USER_SERVICE_P1 tras validar JWT."""
    proxy = request.app.state.backend_proxy
    return await proxy.forward_request(
        request=request,
        target_service="USER_SERVICE_P1",
        target_path=f"/api/v1/users/{subpath}",
        actor_id=principal.actor_id,
        actor_role=principal.role,
    )


@router.api_route("/contacts", methods=_HTTP_METHODS)
@router.api_route("/contacts/{subpath:path}", methods=_HTTP_METHODS)
async def proxy_contacts_routes(
    request: Request,
    subpath: str = "",
    principal: AuthenticatedPrincipal = Depends(require_authenticated_principal),
) -> Response:
    """Enruta /api/v1/contacts* a USER_SERVICE_P1 tras validar JWT."""
    target_path = f"/api/v1/contacts/{subpath}" if subpath else "/api/v1/contacts"
    proxy = request.app.state.backend_proxy
    return await proxy.forward_request(
        request=request,
        target_service="USER_SERVICE_P1",
        target_path=target_path,
        actor_id=principal.actor_id,
        actor_role=principal.role,
    )


@router.api_route("/blocked-users", methods=_HTTP_METHODS)
@router.api_route("/blocked-users/{subpath:path}", methods=_HTTP_METHODS)
async def proxy_blocked_users_routes(
    request: Request,
    subpath: str = "",
    principal: AuthenticatedPrincipal = Depends(require_authenticated_principal),
) -> Response:
    """Enruta /api/v1/blocked-users* a USER_SERVICE_P1 tras validar JWT."""
    target_path = (
        f"/api/v1/blocked-users/{subpath}" if subpath else "/api/v1/blocked-users"
    )
    proxy = request.app.state.backend_proxy
    return await proxy.forward_request(
        request=request,
        target_service="USER_SERVICE_P1",
        target_path=target_path,
        actor_id=principal.actor_id,
        actor_role=principal.role,
    )


@router.api_route("/conversations", methods=_HTTP_METHODS)
@router.api_route("/conversations/{subpath:path}", methods=_HTTP_METHODS)
async def proxy_conversations_routes(
    request: Request,
    subpath: str = "",
    principal: AuthenticatedPrincipal = Depends(require_authenticated_principal),
) -> Response:
    """Enruta /api/v1/conversations* a MESSAGE_SERVICE_P1 tras validar JWT."""
    target_path = (
        f"/api/v1/conversations/{subpath}" if subpath else "/api/v1/conversations"
    )
    proxy = request.app.state.backend_proxy
    return await proxy.forward_request(
        request=request,
        target_service="MESSAGE_SERVICE_P1",
        target_path=target_path,
        actor_id=principal.actor_id,
        actor_role=principal.role,
    )


@router.api_route("/messages", methods=_HTTP_METHODS)
@router.api_route("/messages/{subpath:path}", methods=_HTTP_METHODS)
async def proxy_messages_routes(
    request: Request,
    subpath: str = "",
    principal: AuthenticatedPrincipal = Depends(require_authenticated_principal),
) -> Response:
    """Enruta /api/v1/messages* a MESSAGE_SERVICE_P1 tras validar JWT."""
    target_path = f"/api/v1/messages/{subpath}" if subpath else "/api/v1/messages"
    proxy = request.app.state.backend_proxy
    return await proxy.forward_request(
        request=request,
        target_service="MESSAGE_SERVICE_P1",
        target_path=target_path,
        actor_id=principal.actor_id,
        actor_role=principal.role,
    )


@router.api_route("/history/{subpath:path}", methods=_HTTP_METHODS)
async def proxy_history_routes(
    request: Request,
    subpath: str,
    principal: AuthenticatedPrincipal = Depends(require_authenticated_principal),
) -> Response:
    """Enruta /api/v1/history/* a HISTORY_SERVICE_P1 tras validar JWT."""
    proxy = request.app.state.backend_proxy
    return await proxy.forward_request(
        request=request,
        target_service="HISTORY_SERVICE_P1",
        target_path=f"/api/v1/history/{subpath}",
        actor_id=principal.actor_id,
        actor_role=principal.role,
    )


@router.api_route("/audit/{subpath:path}", methods=_HTTP_METHODS)
async def proxy_audit_routes(
    request: Request,
    subpath: str,
    principal: AuthenticatedPrincipal = Depends(require_auditor_or_admin),
) -> Response:
    """Enruta /api/v1/audit/* a AUDIT_SERVICE_P1 exigiendo rol AUDITOR o ADMIN."""
    proxy = request.app.state.backend_proxy
    return await proxy.forward_request(
        request=request,
        target_service="AUDIT_SERVICE_P1",
        target_path=f"/api/v1/audit/{subpath}",
        actor_id=principal.actor_id,
        actor_role=principal.role,
    )


@router.api_route("/files", methods=_HTTP_METHODS)
@router.api_route("/files/{subpath:path}", methods=_HTTP_METHODS)
async def proxy_files_routes(
    request: Request,
    subpath: str = "",
    principal: AuthenticatedPrincipal = Depends(require_authenticated_principal),
) -> Response:
    """Enruta /api/v1/files* a FILES_SERVICE_P1 tras validar JWT."""
    target_path = f"/api/v1/files/{subpath}" if subpath else "/api/v1/files"
    proxy = request.app.state.backend_proxy
    return await proxy.forward_request(
        request=request,
        target_service="FILES_SERVICE_P1",
        target_path=target_path,
        actor_id=principal.actor_id,
        actor_role=principal.role,
    )
