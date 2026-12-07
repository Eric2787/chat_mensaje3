"""Dependencias de autenticacion, autorizacion RBAC y rate limit por actor."""

from __future__ import annotations

from fastapi import Depends, Request

from app.exceptions import GatewayError
from app.logging_config import ACTOR_ID_CTX
from app.middleware.rate_limit import enforce_actor_rate_limit
from app.security.jwt_validator import AuthenticatedPrincipal, extract_bearer_token


async def require_authenticated_principal(request: Request) -> AuthenticatedPrincipal:
    """Valida JWT RS256, actualiza contexto de actor y aplica rate limit por actor."""
    token = extract_bearer_token(request.headers.get("Authorization"))
    validator = request.app.state.jwt_validator
    principal: AuthenticatedPrincipal = validator.validate_token(token)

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
