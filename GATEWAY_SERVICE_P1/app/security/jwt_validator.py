"""Validador estricto de JWT RS256 para peticiones externas en GATEWAY_SERVICE_P1."""

from __future__ import annotations

import base64
import binascii
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from app.exceptions import GatewayError


def _b64url_decode(segment: str) -> bytes:
    """Decodifica Base64URL sin padding rellenando '=' de forma segura."""
    padded = segment + "=" * (-len(segment) % 4)
    try:
        return base64.urlsafe_b64decode(padded.encode("ascii"))
    except (binascii.Error, UnicodeEncodeError) as exc:
        raise GatewayError(
            status_code=401,
            code="INVALID_TOKEN",
            message="El token de autenticacion tiene codificacion invalida.",
        ) from exc


@dataclass(frozen=True, slots=True)
class AuthenticatedPrincipal:
    """Identidad autenticada extraida de un JWT RS256 valido."""

    actor_id: str
    role: str
    jti: str
    claims: dict[str, Any]


class RS256JwtValidator:
    """Valida firma RS256 y claims estandar de JWT usando solo clave publica."""

    def __init__(
        self,
        *,
        public_key_pem: str | None = None,
        public_key_path: Path | None = None,
        issuer: str,
        audience: str,
        leeway_seconds: int = 5,
    ) -> None:
        """Carga la clave publica RSA y configura issuer/audience esperados."""
        self._issuer = issuer
        self._audience = audience
        self._leeway = leeway_seconds
        self._public_key = self._load_public_key(
            public_key_pem=public_key_pem,
            public_key_path=public_key_path,
        )

    @staticmethod
    def _load_public_key(
        *,
        public_key_pem: str | None,
        public_key_path: Path | None,
    ) -> rsa.RSAPublicKey:
        """Carga una RSAPublicKey desde PEM en memoria o ruta en disco."""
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
            raise RuntimeError("No se configuro ninguna clave publica JWT RS256.")

        loaded = serialization.load_pem_public_key(pem_bytes)
        if not isinstance(loaded, rsa.RSAPublicKey):
            raise RuntimeError("La clave publica configurada para JWT no es RSA.")
        return loaded

    def validate_token(self, token: str) -> AuthenticatedPrincipal:
        """Verifica estructura, algoritmo RS256, firma y claims temporales del JWT."""
        parts = token.strip().split(".")
        if len(parts) != 3 or not all(parts):
            raise GatewayError(
                status_code=401,
                code="INVALID_TOKEN",
                message="Formato de token JWT invalido.",
            )

        header_b64, payload_b64, sig_b64 = parts
        try:
            header = json.loads(_b64url_decode(header_b64).decode("utf-8"))
            claims = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise GatewayError(
                status_code=401,
                code="INVALID_TOKEN",
                message="Contenido JSON del token JWT invalido.",
            ) from exc

        if not isinstance(header, dict) or not isinstance(claims, dict):
            raise GatewayError(
                status_code=401,
                code="INVALID_TOKEN",
                message="Estructura del token JWT invalida.",
            )

        if header.get("alg") != "RS256":
            raise GatewayError(
                status_code=401,
                code="INVALID_TOKEN_ALGORITHM",
                message="Algoritmo JWT no permitido; se requiere RS256.",
            )

        signature = _b64url_decode(sig_b64)
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        try:
            self._public_key.verify(
                signature,
                signing_input,
                padding.PKCS1v15(),
                hashes.SHA256(),
            )
        except InvalidSignature as exc:
            raise GatewayError(
                status_code=401,
                code="INVALID_TOKEN_SIGNATURE",
                message="Firma del token JWT invalida.",
            ) from exc

        now = int(time.time())
        exp = claims.get("exp")
        if not isinstance(exp, (int, float)) or now > int(exp) + self._leeway:
            raise GatewayError(
                status_code=401,
                code="TOKEN_EXPIRED",
                message="El token de acceso ha expirado.",
            )

        nbf = claims.get("nbf")
        if nbf is not None and (not isinstance(nbf, (int, float)) or now < int(nbf) - self._leeway):
            raise GatewayError(
                status_code=401,
                code="TOKEN_NOT_ACTIVE",
                message="El token aun no es valido.",
            )

        if claims.get("iss") != self._issuer:
            raise GatewayError(
                status_code=401,
                code="INVALID_TOKEN_ISSUER",
                message="Emisor del token no autorizado.",
            )

        aud_claim = claims.get("aud")
        aud_valid = (
            aud_claim == self._audience
            if isinstance(aud_claim, str)
            else isinstance(aud_claim, list) and self._audience in aud_claim
        )
        if not aud_valid:
            raise GatewayError(
                status_code=401,
                code="INVALID_TOKEN_AUDIENCE",
                message="Audiencia del token no valida.",
            )

        subject = claims.get("sub")
        if not isinstance(subject, str) or not subject.strip():
            raise GatewayError(
                status_code=401,
                code="INVALID_TOKEN_SUBJECT",
                message="El token no contiene un sujeto valido.",
            )

        token_type = claims.get("token_type", "access")
        if token_type != "access":
            raise GatewayError(
                status_code=401,
                code="INVALID_TOKEN_TYPE",
                message="Se requiere un access token valido.",
            )

        role = str(claims.get("role", "USER")).upper()
        jti = str(claims.get("jti", ""))
        return AuthenticatedPrincipal(
            actor_id=subject.strip(),
            role=role,
            jti=jti,
            claims=claims,
        )


def extract_bearer_token(authorization_header: str | None) -> str:
    """Extrae el token Bearer del encabezado Authorization o lanza 401."""
    if not authorization_header:
        raise GatewayError(
            status_code=401,
            code="AUTHENTICATION_REQUIRED",
            message="Se requiere encabezado Authorization Bearer.",
        )
    parts = authorization_header.strip().split(" ", maxsplit=1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise GatewayError(
            status_code=401,
            code="INVALID_AUTH_HEADER",
            message="Formato Authorization Bearer invalido.",
        )
    return parts[1].strip()
