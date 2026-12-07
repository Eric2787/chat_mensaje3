"""Autenticacion servicio-a-servicio mediante JWT RS256 (X-Service-Token) y anti-replay."""

from __future__ import annotations

import base64
import json
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from fastapi import Header, HTTPException, Request

from app.utils.correlation import set_actor_id
from app.utils.metrics import metrics_registry


def _b64url_encode(data: bytes) -> str:
    """Codifica bytes en Base64URL sin relleno."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    """Decodifica Base64URL restaurando el relleno."""
    padded = segment + "=" * ((4 - len(segment) % 4) % 4)
    return base64.urlsafe_b64decode(padded.encode("ascii"))


def sign_service_token(
    private_key_pem: bytes | str,
    issuer: str,
    audience: str,
    ttl_seconds: int = 120,
    jti: str | None = None,
    subject: str | None = None,
) -> str:
    """Firma un JWT RS256 para autenticacion entre microservicios."""
    pem_bytes = (
        private_key_pem.encode("utf-8") if isinstance(private_key_pem, str) else private_key_pem
    )
    private_key = serialization.load_pem_private_key(pem_bytes, password=None)
    if not isinstance(private_key, rsa.RSAPrivateKey):
        raise ValueError("La llave de firma debe ser RSA privada.")

    now = int(time.time())
    header = {"alg": "RS256", "typ": "JWT", "kid": issuer}
    payload: dict[str, Any] = {
        "iss": issuer,
        "aud": audience,
        "iat": now,
        "exp": now + ttl_seconds,
        "jti": jti or str(uuid.uuid4()),
        "sub": subject or issuer,
    }
    encoded_header = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    encoded_payload = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{encoded_header}.{encoded_payload}".encode("ascii")
    signature = private_key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
    return f"{encoded_header}.{encoded_payload}.{_b64url_encode(signature)}"


@dataclass(frozen=True)
class ServiceIdentity:
    """Identidad autenticada de un microservicio llamador."""

    issuer: str
    audience: str
    subject: str
    jti: str


class JtiReplayCache:
    """Cache en memoria thread-safe con expiracion TTL para prevencion de replay."""

    def __init__(self, ttl_seconds: int = 300, max_entries: int = 50_000) -> None:
        """Inicializa el cache anti-replay."""
        self._ttl_seconds = ttl_seconds
        self._max_entries = max_entries
        self._seen: dict[str, float] = {}
        self._lock = threading.Lock()

    def check_and_store(self, jti: str, exp_timestamp: float) -> bool:
        """Retorna True si el jti es nuevo; False si ya fue utilizado (replay)."""
        now = time.time()
        effective_expiry = max(exp_timestamp, now + self._ttl_seconds)
        with self._lock:
            expired_keys = [key for key, expiry in self._seen.items() if expiry <= now]
            for key in expired_keys:
                del self._seen[key]
            if jti in self._seen:
                return False
            if len(self._seen) >= self._max_entries:
                oldest_key = min(self._seen.items(), key=lambda item: item[1])[0]
                del self._seen[oldest_key]
            self._seen[jti] = effective_expiry
            return True


class ServiceAuthVerifier:
    """Verificador de tokens JWT RS256 entre microservicios."""

    def __init__(
        self,
        required: bool,
        expected_audience: str,
        allowed_issuers: set[str],
        public_keys_pem: dict[str, str],
        clock_skew_seconds: int = 30,
        jti_ttl_seconds: int = 300,
    ) -> None:
        """Inicializa llaves publicas RSA y politicas de verificacion."""
        self._required = required
        self._expected_audience = expected_audience
        self._allowed_issuers = allowed_issuers
        self._clock_skew_seconds = clock_skew_seconds
        self._replay_cache = JtiReplayCache(ttl_seconds=jti_ttl_seconds)
        self._public_keys: dict[str, rsa.RSAPublicKey] = {}
        for key_id, pem_str in public_keys_pem.items():
            loaded = serialization.load_pem_public_key(pem_str.encode("utf-8"))
            if not isinstance(loaded, rsa.RSAPublicKey):
                raise ValueError(f"La llave publica para {key_id} debe ser RSA.")
            self._public_keys[key_id] = loaded

    @classmethod
    def from_settings(
        cls,
        required: bool,
        expected_audience: str,
        allowed_issuers: set[str],
        public_keys_json: str | None,
        public_keys_dir: str | None,
        clock_skew_seconds: int,
        jti_ttl_seconds: int,
    ) -> ServiceAuthVerifier:
        """Construye el verificador cargando llaves publicas desde JSON o directorio PEM."""
        keys_map: dict[str, str] = {}
        if public_keys_json:
            parsed = json.loads(public_keys_json)
            for key_id, pem_value in parsed.items():
                keys_map[str(key_id)] = str(pem_value)
        if public_keys_dir:
            dir_path = Path(public_keys_dir)
            if dir_path.is_dir():
                for pem_file in dir_path.glob("*.pem"):
                    keys_map[pem_file.stem] = pem_file.read_text(encoding="utf-8")
        return cls(
            required=required,
            expected_audience=expected_audience,
            allowed_issuers=allowed_issuers,
            public_keys_pem=keys_map,
            clock_skew_seconds=clock_skew_seconds,
            jti_ttl_seconds=jti_ttl_seconds,
        )

    def verify(self, token: str | None) -> ServiceIdentity:
        """Valida firma RS256, claims obligatorios y proteccion anti-replay."""
        if not self._required:
            return ServiceIdentity(
                issuer="UNAUTHENTICATED_DEV",
                audience=self._expected_audience,
                subject="dev-bypass",
                jti="dev-bypass",
            )

        if not token or not token.strip():
            metrics_registry.inc("service_auth_failures_total", {"reason": "missing_token"})
            raise HTTPException(
                status_code=401,
                detail={
                    "code": "SERVICE_TOKEN_MISSING",
                    "message": "Header X-Service-Token requerido.",
                    "details": [],
                },
            )

        parts = token.strip().split(".")
        if len(parts) != 3:
            metrics_registry.inc("service_auth_failures_total", {"reason": "malformed_jwt"})
            raise HTTPException(
                status_code=401,
                detail={
                    "code": "SERVICE_TOKEN_INVALID",
                    "message": "Formato de X-Service-Token invalido.",
                    "details": [],
                },
            )

        try:
            header = json.loads(_b64url_decode(parts[0]).decode("utf-8"))
            payload = json.loads(_b64url_decode(parts[1]).decode("utf-8"))
            signature = _b64url_decode(parts[2])
        except Exception as exc:
            metrics_registry.inc("service_auth_failures_total", {"reason": "decode_error"})
            raise HTTPException(
                status_code=401,
                detail={
                    "code": "SERVICE_TOKEN_INVALID",
                    "message": "No fue posible decodificar X-Service-Token.",
                    "details": [],
                },
            ) from exc

        if not isinstance(header, dict) or header.get("alg") != "RS256":
            metrics_registry.inc("service_auth_failures_total", {"reason": "invalid_alg"})
            raise HTTPException(
                status_code=401,
                detail={
                    "code": "SERVICE_TOKEN_INVALID_ALG",
                    "message": "Solo se admite algoritmo RS256 para X-Service-Token.",
                    "details": [],
                },
            )

        if not isinstance(payload, dict):
            raise HTTPException(
                status_code=401,
                detail={
                    "code": "SERVICE_TOKEN_INVALID",
                    "message": "Payload de token invalido.",
                    "details": [],
                },
            )

        issuer = str(payload.get("iss", "")).strip()
        aud_raw = payload.get("aud")
        jti = str(payload.get("jti", "")).strip()
        exp = payload.get("exp")
        iat = payload.get("iat")
        subject = str(payload.get("sub", issuer)).strip() or issuer

        if not issuer or issuer not in self._allowed_issuers:
            metrics_registry.inc("service_auth_failures_total", {"reason": "untrusted_issuer"})
            raise HTTPException(
                status_code=403,
                detail={
                    "code": "SERVICE_ISSUER_FORBIDDEN",
                    "message": "Emisor de servicio no autorizado.",
                    "details": [],
                },
            )

        aud_valid = False
        if isinstance(aud_raw, str):
            aud_valid = aud_raw == self._expected_audience
        elif isinstance(aud_raw, list):
            aud_valid = self._expected_audience in [str(item) for item in aud_raw]
        if not aud_valid:
            metrics_registry.inc("service_auth_failures_total", {"reason": "invalid_audience"})
            raise HTTPException(
                status_code=403,
                detail={
                    "code": "SERVICE_AUDIENCE_MISMATCH",
                    "message": "Audiencia del token de servicio no coincide.",
                    "details": [],
                },
            )

        now = time.time()
        if not isinstance(exp, (int, float)) or not isinstance(iat, (int, float)):
            metrics_registry.inc("service_auth_failures_total", {"reason": "missing_timestamps"})
            raise HTTPException(
                status_code=401,
                detail={
                    "code": "SERVICE_TOKEN_INVALID",
                    "message": "Claims exp e iat son obligatorios.",
                    "details": [],
                },
            )

        if float(exp) < now - self._clock_skew_seconds:
            metrics_registry.inc("service_auth_failures_total", {"reason": "expired"})
            raise HTTPException(
                status_code=401,
                detail={
                    "code": "SERVICE_TOKEN_EXPIRED",
                    "message": "X-Service-Token expirado.",
                    "details": [],
                },
            )

        if float(iat) > now + self._clock_skew_seconds:
            metrics_registry.inc("service_auth_failures_total", {"reason": "future_iat"})
            raise HTTPException(
                status_code=401,
                detail={
                    "code": "SERVICE_TOKEN_NOT_YET_VALID",
                    "message": "Claim iat en el futuro.",
                    "details": [],
                },
            )

        if not jti:
            metrics_registry.inc("service_auth_failures_total", {"reason": "missing_jti"})
            raise HTTPException(
                status_code=401,
                detail={
                    "code": "SERVICE_TOKEN_MISSING_JTI",
                    "message": "Claim jti es obligatorio para prevencion de replay.",
                    "details": [],
                },
            )

        kid = str(header.get("kid", "")).strip()
        public_key = self._public_keys.get(kid) or self._public_keys.get(issuer)
        if public_key is None:
            metrics_registry.inc("service_auth_failures_total", {"reason": "unknown_key"})
            raise HTTPException(
                status_code=401,
                detail={
                    "code": "SERVICE_KEY_UNKNOWN",
                    "message": "No existe llave publica registrada para el emisor.",
                    "details": [],
                },
            )

        signing_input = f"{parts[0]}.{parts[1]}".encode("ascii")
        try:
            public_key.verify(signature, signing_input, padding.PKCS1v15(), hashes.SHA256())
        except InvalidSignature as exc:
            metrics_registry.inc("service_auth_failures_total", {"reason": "bad_signature"})
            raise HTTPException(
                status_code=401,
                detail={
                    "code": "SERVICE_TOKEN_BAD_SIGNATURE",
                    "message": "Firma RS256 invalida en X-Service-Token.",
                    "details": [],
                },
            ) from exc

        if not self._replay_cache.check_and_store(jti=jti, exp_timestamp=float(exp)):
            metrics_registry.inc("service_auth_failures_total", {"reason": "replay_detected"})
            raise HTTPException(
                status_code=401,
                detail={
                    "code": "SERVICE_TOKEN_REPLAY",
                    "message": "Reutilizacion de jti detectada (replay).",
                    "details": [],
                },
            )

        return ServiceIdentity(
            issuer=issuer,
            audience=self._expected_audience,
            subject=subject,
            jti=jti,
        )


async def require_service_auth(
    request: Request,
    x_service_token: str | None = Header(default=None, alias="X-Service-Token"),
) -> ServiceIdentity:
    """Dependencia FastAPI que resuelve identidad interna (sin token cuando esta desactivado)."""
    verifier: ServiceAuthVerifier = request.app.state.service_auth_verifier
    identity = verifier.verify(x_service_token)
    caller_hint = (
        request.headers.get("X-Source-Service")
        or request.headers.get("X-Actor-ID")
        or identity.issuer
    ).strip() or identity.issuer
    if not verifier._required:
        identity = ServiceIdentity(
            issuer=caller_hint,
            audience=identity.audience,
            subject=request.headers.get("X-Actor-ID") or caller_hint,
            jti="tokenless",
        )
    set_actor_id(identity.issuer)
    request.state.actor_id = identity.issuer
    return identity
