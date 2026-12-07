"""Verificacion asimetrica de JWT RS256 usando exclusivamente llave publica."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
from jwt import InvalidTokenError

from app.domain.exceptions.user_exceptions import TokenInvalidError
from app.domain.value_objects.role import Role


@dataclass(frozen=True, slots=True)
class AuthenticatedPrincipal:
    """Identidad autenticada extraida de un JWT RS256 validado."""

    user_id: str
    role: Role
    session_id: str
    jti: str


class RS256JwtVerifier:
    """Verifica firma y claims de access tokens emitidos por AUTHENTICATION_SERVICE_P1."""

    def __init__(
        self,
        *,
        public_key_path: str,
        issuer: str,
        audience: str,
    ) -> None:
        self._issuer = issuer
        self._audience = audience
        self._public_key = self._load_public_key(Path(public_key_path))

    @staticmethod
    def _load_public_key(path: Path) -> RSAPublicKey:
        """Carga la llave publica RSA desde PEM."""
        if not path.is_file():
            raise FileNotFoundError(f"No se encontro la llave publica JWT en: {path}")
        key = serialization.load_pem_public_key(path.read_bytes())
        if not isinstance(key, RSAPublicKey):
            raise TypeError("La llave publica JWT debe ser RSA.")
        return key

    def verify_token(self, token: str) -> AuthenticatedPrincipal:
        """Valida firma RS256, issuer, audience y expiracion del token."""
        try:
            decoded = jwt.decode(
                token,
                self._public_key,
                algorithms=["RS256"],
                issuer=self._issuer,
                audience=self._audience,
                options={"require": ["iss", "aud", "sub", "role", "jti", "sid", "exp", "iat"]},
            )
            return AuthenticatedPrincipal(
                user_id=str(decoded["sub"]),
                role=Role(str(decoded["role"])),
                session_id=str(decoded["sid"]),
                jti=str(decoded["jti"]),
            )
        except (InvalidTokenError, ValueError, KeyError) as exc:
            raise TokenInvalidError("Access token invalido o expirado.") from exc
