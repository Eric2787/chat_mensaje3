"""Validacion estricta de JWT de usuario (RS256/HS256) con cryptography."""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from app.domain.exceptions import AuthenticationError
from settings import Settings


def _b64url_decode(segment: str) -> bytes:
    """Decodifica Base64URL sin padding rellenando '=' de forma segura."""
    padded = segment + "=" * (-len(segment) % 4)
    try:
        return base64.urlsafe_b64decode(padded.encode("ascii"))
    except (binascii.Error, UnicodeEncodeError) as exc:
        raise AuthenticationError("Formato de segmento JWT invalido.") from exc


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    """Identidad verificada extraida del token JWT del usuario."""

    user_id: str
    roles: tuple[str, ...]
    permissions: tuple[str, ...]
    token_id: str | None = None


class JwtTokenVerifier:
    """Verificador criptografico de tokens JWT emitidos por AUTHENTICATION_SERVICE_P1."""

    def __init__(self, settings: Settings, leeway_seconds: int = 5) -> None:
        """Inicializa algoritmo, emisor, audiencia y material de clave."""
        self._algorithm = settings.jwt_algorithm
        self._issuer = settings.jwt_issuer
        self._audience = settings.jwt_audience
        self._leeway = leeway_seconds
        self._public_key: rsa.RSAPublicKey | None = None
        self._hmac_key: bytes = b""

        if self._algorithm == "RS256":
            self._public_key = self._load_rsa_public_key(
                public_key_pem=settings.jwt_public_key_pem,
                public_key_path=settings.jwt_public_key_path,
            )
        else:
            raw_secret = (
                settings.jwt_secret_key.get_secret_value()
                if settings.jwt_secret_key is not None
                else ""
            )
            self._hmac_key = raw_secret.encode("utf-8")

    @staticmethod
    def _load_rsa_public_key(
        *,
        public_key_pem: str | None,
        public_key_path: Path | None,
    ) -> rsa.RSAPublicKey:
        """Carga una clave publica RSA desde PEM en memoria o archivo en disco."""
        pem_bytes: bytes | None = None
        if public_key_pem and public_key_pem.strip():
            pem_bytes = public_key_pem.strip().encode("utf-8")
        elif public_key_path is not None:
            if not public_key_path.exists():
                raise RuntimeError(
                    f"No existe el archivo de clave publica JWT: {public_key_path}"
                )
            pem_bytes = public_key_path.read_bytes()

        if pem_bytes is None:
            raise RuntimeError("No se configuro clave publica JWT RS256.")

        loaded = serialization.load_pem_public_key(pem_bytes)
        if not isinstance(loaded, rsa.RSAPublicKey):
            raise RuntimeError("La clave publica configurada para JWT no es RSA.")
        return loaded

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

        segments = token.strip().split(".")
        if len(segments) != 3 or not all(segments):
            raise AuthenticationError("Token JWT invalido o malformado.")

        header_b64, payload_b64, signature_b64 = segments
        try:
            header = json.loads(_b64url_decode(header_b64).decode("utf-8"))
            claims: dict[str, Any] = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise AuthenticationError("Contenido JSON del token JWT invalido.") from exc

        if not isinstance(header, dict) or not isinstance(claims, dict):
            raise AuthenticationError("Estructura del token JWT invalida.")

        if header.get("alg") != self._algorithm:
            raise AuthenticationError("Algoritmo JWT no permitido.")

        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        signature = _b64url_decode(signature_b64)

        if self._algorithm == "RS256":
            assert self._public_key is not None
            try:
                self._public_key.verify(
                    signature,
                    signing_input,
                    padding.PKCS1v15(),
                    hashes.SHA256(),
                )
            except InvalidSignature as exc:
                raise AuthenticationError("Firma del token JWT invalida.") from exc
        else:
            expected_sig = hmac.new(self._hmac_key, signing_input, hashlib.sha256).digest()
            if not hmac.compare_digest(signature, expected_sig):
                raise AuthenticationError("Firma del token JWT invalida.")

        now = int(time.time())
        for required_claim in ("sub", "exp", "iat", "iss", "aud"):
            if required_claim not in claims:
                raise AuthenticationError(f"Falta el claim obligatorio '{required_claim}' en el JWT.")

        exp = claims.get("exp")
        if not isinstance(exp, (int, float)) or now > int(exp) + self._leeway:
            raise AuthenticationError("Token JWT expirado.")

        nbf = claims.get("nbf")
        if nbf is not None and (not isinstance(nbf, (int, float)) or now < int(nbf) - self._leeway):
            raise AuthenticationError("Token JWT aun no es valido.")

        if claims.get("iss") != self._issuer:
            raise AuthenticationError("Emisor del token JWT no autorizado.")

        aud_claim = claims.get("aud")
        aud_valid = (
            aud_claim == self._audience
            if isinstance(aud_claim, str)
            else isinstance(aud_claim, list) and self._audience in aud_claim
        )
        if not aud_valid:
            raise AuthenticationError("Audiencia del token JWT invalida.")

        token_type = claims.get("token_type", "access")
        if token_type != "access":
            raise AuthenticationError("Se requiere un token de acceso valido.")

        subject = str(claims.get("sub", "")).strip()
        if not subject or len(subject) > 36:
            raise AuthenticationError("Claim 'sub' invalido en token JWT.")

        roles_list: list[str] = []
        raw_roles = claims.get("roles")
        if isinstance(raw_roles, list):
            roles_list.extend(str(r).upper() for r in raw_roles if str(r).strip())
        single_role = claims.get("role")
        if isinstance(single_role, str) and single_role.strip():
            normalized_role = single_role.strip().upper()
            if normalized_role not in roles_list:
                roles_list.append(normalized_role)

        raw_permissions = claims.get("permissions", [])
        permissions = (
            tuple(str(p) for p in raw_permissions)
            if isinstance(raw_permissions, list)
            else ()
        )
        jti_raw = claims.get("jti")
        return AuthenticatedUser(
            user_id=subject,
            roles=tuple(roles_list or ["USER"]),
            permissions=permissions,
            token_id=str(jti_raw) if jti_raw is not None else None,
        )
