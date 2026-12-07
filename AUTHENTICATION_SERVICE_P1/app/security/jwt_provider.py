"""Emision y validacion de JWT asimetricos RS256."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey, RSAPublicKey
from jwt import InvalidTokenError

from app.domain.exceptions.auth_exceptions import TokenExpiredOrInvalidError
from app.domain.value_objects.role import Role
from app.utils.datetime_utils import utc_now


@dataclass(frozen=True, slots=True)
class AccessTokenClaims:
    """Claims validados de un access token RS256."""

    sub: str
    role: Role
    sid: str
    jti: str
    iss: str
    aud: str
    iat: int
    exp: int


class RS256JwtProvider:
    """Proveedor JWT RS256 que carga llaves RSA desde archivos PEM."""

    def __init__(
        self,
        *,
        private_key_path: str,
        public_key_path: str,
        issuer: str,
        audience: str,
        access_token_expire_minutes: int = 15,
    ) -> None:
        self._issuer = issuer
        self._audience = audience
        self._access_ttl = timedelta(minutes=access_token_expire_minutes)
        self._private_key = self._load_private_key(Path(private_key_path))
        self._public_key = self._load_public_key(Path(public_key_path))

    @staticmethod
    def _load_private_key(path: Path) -> RSAPrivateKey:
        """Carga y valida la llave privada RSA en formato PEM."""
        if not path.is_file():
            raise FileNotFoundError(f"No se encontro la llave privada JWT en: {path}")
        key = serialization.load_pem_private_key(path.read_bytes(), password=None)
        if not isinstance(key, RSAPrivateKey):
            raise TypeError("La llave privada JWT debe ser de tipo RSA.")
        return key

    @staticmethod
    def _load_public_key(path: Path) -> RSAPublicKey:
        """Carga y valida la llave publica RSA en formato PEM."""
        if not path.is_file():
            raise FileNotFoundError(f"No se encontro la llave publica JWT en: {path}")
        key = serialization.load_pem_public_key(path.read_bytes())
        if not isinstance(key, RSAPublicKey):
            raise TypeError("La llave publica JWT debe ser de tipo RSA.")
        return key

    def create_access_token(
        self,
        *,
        user_id: str,
        role: Role,
        session_id: str,
    ) -> tuple[str, int, str]:
        """Emite un JWT RS256 de vida corta y retorna (token, expires_in_sec, jti)."""
        now = utc_now()
        exp = now + self._access_ttl
        jti = str(uuid4())
        payload = {
            "iss": self._issuer,
            "aud": self._audience,
            "sub": user_id,
            "role": role.value,
            "jti": jti,
            "sid": session_id,
            "iat": int(now.timestamp()),
            "exp": int(exp.timestamp()),
        }
        token = jwt.encode(payload, self._private_key, algorithm="RS256")
        return token, int(self._access_ttl.total_seconds()), jti

    def verify_access_token(self, token: str) -> AccessTokenClaims:
        """Verifica firma RS256, vigencia, issuer y audience del access token."""
        try:
            decoded = jwt.decode(
                token,
                self._public_key,
                algorithms=["RS256"],
                issuer=self._issuer,
                audience=self._audience,
                options={"require": ["iss", "aud", "sub", "role", "jti", "sid", "exp", "iat"]},
            )
            role = Role(str(decoded["role"]))
            return AccessTokenClaims(
                sub=str(decoded["sub"]),
                role=role,
                sid=str(decoded["sid"]),
                jti=str(decoded["jti"]),
                iss=str(decoded["iss"]),
                aud=str(decoded["aud"]),
                iat=int(decoded["iat"]),
                exp=int(decoded["exp"]),
            )
        except (InvalidTokenError, ValueError, KeyError) as exc:
            raise TokenExpiredOrInvalidError("Access token invalido o expirado.") from exc
