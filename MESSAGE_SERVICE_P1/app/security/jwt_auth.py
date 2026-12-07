"""Validacion estricta de JWT de usuario para REST y WebSocket."""

from __future__ import annotations

from dataclasses import dataclass

import jwt
from jwt import InvalidTokenError

from app.domain.exceptions import AuthenticationError
from settings import Settings


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    """Identidad verificada extraida del token JWT del usuario."""

    user_id: str
    roles: tuple[str, ...]
    permissions: tuple[str, ...]
    token_id: str | None = None


class JwtTokenVerifier:
    """Verificador criptografico de tokens JWT emitidos por AUTH_SERVICE_P1."""

    def __init__(self, settings: Settings) -> None:
        """Inicializa algoritmo, emisor, audiencia y material de clave."""
        self._algorithm = settings.jwt_algorithm
        self._issuer = settings.jwt_issuer
        self._audience = settings.jwt_audience
        if self._algorithm == "RS256":
            self._key: str = settings.jwt_public_key_pem or ""
        else:
            self._key = (
                settings.jwt_secret_key.get_secret_value()
                if settings.jwt_secret_key is not None
                else ""
            )

    def verify_bearer_header(self, authorization_header: str | None) -> AuthenticatedUser:
        """Extrae y valida el token de una cabecera Authorization: Bearer <jwt>."""
        if not authorization_header:
            raise AuthenticationError("Falta la cabecera Authorization Bearer.")
        parts = authorization_header.strip().split(" ", 1)
        if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
            raise AuthenticationError("Formato de cabecera Authorization invalido.")
        return self.verify_token(parts[1].strip())

    def verify_token(self, token: str) -> AuthenticatedUser:
        """Verifica firma, expiracion, emisor, audiencia y claims obligatorios del JWT."""
        if not token or len(token) > 8192:
            raise AuthenticationError("Token JWT ausente o con longitud invalida.")
        try:
            claims = jwt.decode(
                token,
                key=self._key,
                algorithms=[self._algorithm],
                issuer=self._issuer,
                audience=self._audience,
                options={"require": ["sub", "exp", "iat", "iss", "aud"]},
            )
        except InvalidTokenError as exc:
            raise AuthenticationError("Token JWT invalido o expirado.") from exc

        subject = str(claims.get("sub", "")).strip()
        if not subject or len(subject) > 36:
            raise AuthenticationError("Claim 'sub' invalido en token JWT.")

        raw_roles = claims.get("roles", [])
        raw_permissions = claims.get("permissions", [])
        roles = tuple(str(r) for r in raw_roles) if isinstance(raw_roles, list) else ()
        permissions = (
            tuple(str(p) for p in raw_permissions)
            if isinstance(raw_permissions, list)
            else ()
        )
        jti_raw = claims.get("jti")
        return AuthenticatedUser(
            user_id=subject,
            roles=roles,
            permissions=permissions,
            token_id=str(jti_raw) if jti_raw is not None else None,
        )
