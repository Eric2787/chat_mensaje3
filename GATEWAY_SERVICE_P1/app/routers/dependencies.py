"""Dependencias de identificacion de actor, autorizacion RBAC y rate limit en Gateway."""

from __future__ import annotations

from fastapi import Depends, Request

from app.exceptions import GatewayError
from app.logging_config import ACTOR_ID_CTX
from app.middleware.rate_limit import enforce_actor_rate_limit
from app.security.jwt_validator import AuthenticatedPrincipal


async def require_authenticated_principal(request: Request) -> AuthenticatedPrincipal:
    """Extrae identidad de actor y rol mediante cabeceras del Gateway sin tokens."""
    actor_id = (request.headers.get("X-Actor-ID") or "").strip()
    if not actor_id or len(actor_id) > 64:
        raise GatewayError(
            status_code=401,
            code="AUTHENTICATION_REQUIRED",
            message="Se requiere cabecera X-Actor-ID con el identificador del usuario.",
        )

    role = (request.headers.get("X-Actor-Role") or "USER").strip().upper() or "USER"
    session_id = (request.headers.get("X-Session-ID") or "direct-session").strip()
    principal = AuthenticatedPrincipal(
        actor_id=actor_id,
        role=role,
        jti=session_id,
        claims={"sub": actor_id, "role": role, "sid": session_id},
    )

    request.state.actor_id = principal.actor_id
    request.state.actor_role = principal.role
    ACTOR_ID_CTX.set(principal.actor_id)

    await enforce_actor_rate_limit(
        actor_id=principal.actor_id,
        limiter=request.app.state.actor_rate_limiter,
        metrics=request.app.state.metrics,
    )
    return principal


async def require_auditor_or_admin(
    principal: AuthenticatedPrincipal = Depends(require_authenticated_principal),
) -> AuthenticatedPrincipal:
    """Exige rol AUDITOR o ADMIN para consultar rutas de auditoria."""
    if principal.role not in {"AUDITOR", "ADMIN"}:
        raise GatewayError(
            status_code=403,
            code="FORBIDDEN_INSUFFICIENT_ROLE",
            message="No tiene permisos suficientes para acceder a auditoria.",
        )
    return principal
